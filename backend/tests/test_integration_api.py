"""Phase 2 API integration test suite for InsightIQ AI.

Uses the isolated temporary SQLite database and temp STORAGE_DIR configured
by `conftest.py` — never touches backend/insightiq.db, backend/uploads, or Neon.

Covers:
1. Full auth lifecycle (register, duplicate 409, login, /me, forgot/reset with mocked SMTP)
2. End-to-end authenticated dataset lifecycle for User A:
   - Upload validation (valid CSV, malformed, empty, unsupported extension)
   - Preview pagination & CSV download
   - EDA overview & all chart types (histogram, bar, scatter, line, area, pie)
   - Preprocessing with save_as_new without stacking `(Cleaned) (Cleaned)`
   - Regression training with ID exclusion, date engineering, formula baseline, residuals_by_model
   - Classification guardrail blocking continuous numeric targets (400)
   - Global SHAP /explain excluding order_id & What-If /predict payload shape
   - Clustering training & /explain returning 400 cleanly
   - AI Analyst /query (greeting, quality, correlations, executive summary), history GET & DELETE
   - Dataset deletion & subsequent 404
3. Multi-user isolation for ML run endpoints (/explain, /predict -> 404 for User B)
4. SQLite compatibility check via /api/health
"""

import csv
import io
import uuid
from datetime import date, timedelta
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.routers import auth as auth_router


def _build_synthetic_sales_csv(n_rows: int = 60, include_missing: bool = False) -> bytes:
    """Generate a deterministic synthetic sales CSV with formula-exact revenue."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["order_id", "order_date", "region", "quantity", "unit_price_inr", "sales_amount_inr"]
    )
    regions = ["North", "South", "East", "West"]
    start = date(2025, 1, 1)
    for i in range(n_rows):
        order_id = f"ORD-{1000 + i}"
        order_date = (start + timedelta(days=i)).isoformat()
        region = regions[i % len(regions)]
        quantity = (i % 9) + 1
        unit_price = 100 + (i % 13) * 25 + (i // 10) * 5
        sales_amount = round(quantity * unit_price, 2)
        if include_missing and i % 15 == 0:
            region = ""
        writer.writerow([order_id, order_date, region, quantity, unit_price, sales_amount])
    return buf.getvalue().encode("utf-8")


# ---------------------------------------------------------------------------
# 1. Full Auth Lifecycle
# ---------------------------------------------------------------------------
class TestAuthLifecycle:
    def test_register_duplicate_login_and_me(self, client: TestClient):
        email = f"lifecycle-{uuid.uuid4().hex[:8]}@example.com"
        password = "StrongIntegrationPassword!2026"

        # Short password (< 12 chars) rejected
        short_resp = client.post(
            "/api/auth/register",
            json={"email": email, "password": "TooShort!1", "full_name": "Short Pw"},
        )
        assert short_resp.status_code == 422

        # Register succeeds (201)
        reg_resp = client.post(
            "/api/auth/register",
            json={"email": email, "password": password, "full_name": "Lifecycle User"},
        )
        assert reg_resp.status_code == 201, reg_resp.text
        reg_data = reg_resp.json()
        assert reg_data["access_token"]
        assert reg_data["token_type"] == "bearer"
        assert reg_data["user"]["email"] == email

        # Duplicate email rejected (409)
        dup_resp = client.post(
            "/api/auth/register",
            json={"email": email.upper(), "password": password, "full_name": "Duplicate User"},
        )
        assert dup_resp.status_code == 409

        # Login failure (wrong password -> 401)
        bad_pw_resp = client.post(
            "/api/auth/login",
            json={"email": email, "password": "WrongPassword!999"},
        )
        assert bad_pw_resp.status_code == 401

        # Login failure (unknown email -> 401)
        unknown_resp = client.post(
            "/api/auth/login",
            json={"email": f"nobody-{uuid.uuid4().hex[:8]}@example.com", "password": password},
        )
        assert unknown_resp.status_code == 401

        # Login success (200)
        login_resp = client.post(
            "/api/auth/login",
            json={"email": email, "password": password},
        )
        assert login_resp.status_code == 200, login_resp.text
        token = login_resp.json()["access_token"]

        # /me with valid JWT
        me_ok = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me_ok.status_code == 200
        assert me_ok.json()["email"] == email

        # /me with missing JWT
        me_missing = client.get("/api/auth/me")
        assert me_missing.status_code in (401, 403)

        # /me with invalid JWT
        me_invalid = client.get("/api/auth/me", headers={"Authorization": "Bearer not.a.valid.jwt"})
        assert me_invalid.status_code == 401

    def test_forgot_and_reset_password_with_mocked_smtp(self, client: TestClient, monkeypatch):
        email = f"resetflow-{uuid.uuid4().hex[:8]}@example.com"
        initial_pw = "InitialStrongPass!2026"
        new_pw = "UpdatedStrongPass!2027"

        reg = client.post(
            "/api/auth/register",
            json={"email": email, "password": initial_pw, "full_name": "Reset Tester"},
        )
        assert reg.status_code == 201

        # Configure SMTP flags and mock send_password_reset_email
        sent_emails = []

        def _fake_send(to_email: str, reset_url: str, expire_minutes: int) -> None:
            parsed = urlparse(reset_url)
            token = parse_qs(parsed.query).get("reset_token", [""])[0]
            sent_emails.append({"to": to_email, "url": reset_url, "token": token, "expire": expire_minutes})

        monkeypatch.setattr(settings, "SMTP_HOST", "smtp.mock.local")
        monkeypatch.setattr(settings, "SMTP_FROM_EMAIL", "noreply@mock.local")
        monkeypatch.setattr(auth_router, "send_password_reset_email", _fake_send)
        auth_router.reset_rate_limiter()

        # Unknown email returns identical generic message without dispatching email
        anon_forgot = client.post(
            "/api/auth/forgot-password",
            json={"email": f"missing-{uuid.uuid4().hex[:6]}@example.com"},
        )
        assert anon_forgot.status_code == 200
        assert len(sent_emails) == 0

        # First forgot-password request for real user
        fp1 = client.post("/api/auth/forgot-password", json={"email": email})
        assert fp1.status_code == 200
        assert "reset_token" not in fp1.json()
        assert fp1.json()["message"] == anon_forgot.json()["message"]
        assert len(sent_emails) == 1
        token_1 = sent_emails[0]["token"]
        assert token_1 and sent_emails[0]["to"] == email

        # Second forgot-password request invalidates token_1
        fp2 = client.post("/api/auth/forgot-password", json={"email": email})
        assert fp2.status_code == 200
        assert len(sent_emails) == 2
        token_2 = sent_emails[1]["token"]
        assert token_2 and token_2 != token_1

        # Older token MUST be rejected
        old_token_resp = client.post(
            "/api/auth/reset-password",
            json={"token": token_1, "new_password": new_pw},
        )
        assert old_token_resp.status_code == 400

        # Password shorter than 12 chars MUST fail validation
        short_pw_resp = client.post(
            "/api/auth/reset-password",
            json={"token": token_2, "new_password": "short"},
        )
        assert short_pw_resp.status_code == 422

        # Valid reset with latest token succeeds
        ok_resp = client.post(
            "/api/auth/reset-password",
            json={"token": token_2, "new_password": new_pw},
        )
        assert ok_resp.status_code == 200
        assert ok_resp.json()["reset"] is True

        # Single-use check: reusing token_2 MUST fail
        reuse_resp = client.post(
            "/api/auth/reset-password",
            json={"token": token_2, "new_password": "YetAnotherStrongPass!2028"},
        )
        assert reuse_resp.status_code == 400

        # Old password no longer works; new password succeeds
        assert (
            client.post("/api/auth/login", json={"email": email, "password": initial_pw}).status_code
            == 401
        )
        assert (
            client.post("/api/auth/login", json={"email": email, "password": new_pw}).status_code
            == 200
        )


# ---------------------------------------------------------------------------
# 2. Full End-to-End Dataset Lifecycle + 3. ML Multi-User Isolation
# ---------------------------------------------------------------------------
class TestDatasetAndMLLifecycle:
    def test_upload_validation_rejects_bad_files(self, client: TestClient, user_a: dict):
        headers = user_a["headers"]

        # Unsupported extension
        bad_ext = client.post(
            "/api/datasets/upload",
            headers=headers,
            files={"file": ("malware.exe", b"MZ\x90\x00", "application/octet-stream")},
        )
        assert bad_ext.status_code == 400

        # Empty CSV file
        empty_csv = client.post(
            "/api/datasets/upload",
            headers=headers,
            files={"file": ("empty.csv", b"", "text/csv")},
        )
        assert empty_csv.status_code == 400

        # Header-only CSV (0 rows)
        header_only = client.post(
            "/api/datasets/upload",
            headers=headers,
            files={"file": ("headers_only.csv", b"col_a,col_b\n", "text/csv")},
        )
        assert header_only.status_code == 400

        # Malformed JSON file
        malformed_json = client.post(
            "/api/datasets/upload",
            headers=headers,
            files={"file": ("broken.json", b"{not valid json", "application/json")},
        )
        assert malformed_json.status_code == 400

    def test_end_to_end_lifecycle_and_ml_isolation(
        self, client: TestClient, user_a: dict, user_b: dict
    ):
        headers_a = user_a["headers"]
        headers_b = user_b["headers"]
        created_dataset_ids = []

        try:
            # 1) Upload valid synthetic sales CSV
            csv_bytes = _build_synthetic_sales_csv(n_rows=60, include_missing=True)
            upload_resp = client.post(
                "/api/datasets/upload",
                headers=headers_a,
                files={"file": ("sales_integration.csv", csv_bytes, "text/csv")},
            )
            assert upload_resp.status_code == 200, upload_resp.text
            ds = upload_resp.json()
            ds_id = ds["id"]
            created_dataset_ids.append(ds_id)
            assert ds["row_count"] == 60
            assert ds["column_count"] == 6

            # 2) Preview with pagination (limit/offset)
            prev_resp = client.get(
                f"/api/datasets/{ds_id}/preview?limit=10&offset=5", headers=headers_a
            )
            assert prev_resp.status_code == 200
            prev = prev_resp.json()
            assert prev["total_rows"] == 60
            assert len(prev["rows"]) == 10
            assert prev["rows"][0]["order_id"] == "ORD-1005"

            # 3) Download CSV
            dl_resp = client.get(f"/api/datasets/{ds_id}/download", headers=headers_a)
            assert dl_resp.status_code == 200
            assert "order_id,order_date,region,quantity,unit_price_inr,sales_amount_inr" in dl_resp.text
            assert "ORD-1000" in dl_resp.text

            # 4) EDA overview
            eda_resp = client.get(f"/api/analytics/{ds_id}/eda", headers=headers_a)
            assert eda_resp.status_code == 200
            eda = eda_resp.json()
            assert "overview" in eda or "numeric_summary" in eda or "summary" in eda

            # All 6 chart types
            chart_queries = [
                ("histogram", "sales_amount_inr", None),
                ("bar", "region", "sales_amount_inr"),
                ("scatter", "quantity", "sales_amount_inr"),
                ("line", "order_date", "sales_amount_inr"),
                ("area", "order_date", "sales_amount_inr"),
                ("pie", "region", "sales_amount_inr"),
            ]
            for chart_type, x_col, y_col in chart_queries:
                params = {"chart_type": chart_type, "x_col": x_col}
                if y_col:
                    params["y_col"] = y_col
                c_resp = client.get(
                    f"/api/analytics/{ds_id}/chart", headers=headers_a, params=params
                )
                assert c_resp.status_code == 200, f"Chart {chart_type} failed: {c_resp.text}"
                c_data = c_resp.json()
                assert c_data["chart_type"] == chart_type
                assert isinstance(c_data["data"], list) and len(c_data["data"]) > 0

            # 5) Preprocess saving as new cleaned version; verify no `(Cleaned) (Cleaned)` stacking
            prep1 = client.post(
                f"/api/preprocess/{ds_id}",
                headers=headers_a,
                json={"save_as_new": True, "missing_categorical_strategy": "mode"},
            )
            assert prep1.status_code == 200, prep1.text
            cleaned_id_1 = prep1.json()["output_dataset_id"]
            cleaned_name_1 = prep1.json()["output_dataset_name"]
            created_dataset_ids.append(cleaned_id_1)
            assert cleaned_id_1 != ds_id
            assert cleaned_name_1.endswith("(Cleaned)")
            assert "(Cleaned) (Cleaned)" not in cleaned_name_1

            prep2 = client.post(
                f"/api/preprocess/{cleaned_id_1}",
                headers=headers_a,
                json={"save_as_new": True},
            )
            assert prep2.status_code == 200, prep2.text
            cleaned_id_2 = prep2.json()["output_dataset_id"]
            cleaned_name_2 = prep2.json()["output_dataset_name"]
            created_dataset_ids.append(cleaned_id_2)
            assert cleaned_name_2.endswith("(Cleaned)")
            assert "(Cleaned) (Cleaned)" not in cleaned_name_2

            # 6) Train Regression model on synthetic sales CSV
            reg_resp = client.post(
                f"/api/ml/{cleaned_id_1}/train",
                headers=headers_a,
                json={
                    "task_type": "regression",
                    "target_column": "sales_amount_inr",
                    "test_size": 0.2,
                    "random_state": 42,
                },
            )
            assert reg_resp.status_code == 200, reg_resp.text
            reg_run = reg_resp.json()
            reg_run_id = reg_run["id"]
            meta = reg_run["meta"]

            excluded_cols = {e["column"] for e in meta.get("excluded_columns", [])}
            assert "order_id" in excluded_cols, f"order_id not excluded: {meta}"
            assert "order_date" in meta.get("date_columns_engineered", [])
            assert meta.get("formula_baseline") is not None
            assert isinstance(meta.get("residuals_by_model"), dict) and len(meta["residuals_by_model"]) > 0
            assert "order_id" not in reg_run["feature_columns"]

            # 7) Classification guardrail blocks continuous numeric sales_amount_inr (400)
            cls_block = client.post(
                f"/api/ml/{cleaned_id_1}/train",
                headers=headers_a,
                json={
                    "task_type": "classification",
                    "target_column": "sales_amount_inr",
                },
            )
            assert cls_block.status_code == 400

            # 8) Global SHAP /explain excludes order_id
            explain_resp = client.get(f"/api/ml/runs/{reg_run_id}/explain", headers=headers_a)
            assert explain_resp.status_code == 200, explain_resp.text
            explain_data = explain_resp.json()
            assert "order_id" not in explain_data.get("feature_columns", [])
            assert all(
                "order_id" not in item["feature"] for item in explain_data.get("global_summary", [])
            )
            assert any(
                e["column"] == "order_id" for e in explain_data.get("excluded_columns", [])
            )

            # 9) What-If /predict returns explanation_text, model_predictions, baseline_prediction
            predict_resp = client.post(
                f"/api/ml/runs/{reg_run_id}/predict",
                headers=headers_a,
                json={
                    "input_data": {
                        "order_date": "2025-02-10",
                        "region": "North",
                        "quantity": 4,
                        "unit_price_inr": 250,
                    }
                },
            )
            assert predict_resp.status_code == 200, predict_resp.text
            pred_data = predict_resp.json()
            assert isinstance(pred_data.get("explanation_text"), str) and pred_data["explanation_text"]
            assert isinstance(pred_data.get("model_predictions"), list) and len(pred_data["model_predictions"]) > 0
            assert pred_data.get("baseline_prediction") is not None
            assert pred_data["baseline_prediction"]["prediction"] == pytest.approx(1000.0)

            # 10) Multi-user isolation: User B gets 404 on User A's ML run /explain & /predict
            b_explain = client.get(f"/api/ml/runs/{reg_run_id}/explain", headers=headers_b)
            assert b_explain.status_code == 404
            b_predict = client.post(
                f"/api/ml/runs/{reg_run_id}/predict",
                headers=headers_b,
                json={"input_data": {"quantity": 4, "unit_price_inr": 250}},
            )
            assert b_predict.status_code == 404

            # 11) Train Clustering model; verify /explain returns 400 cleanly
            cluster_resp = client.post(
                f"/api/ml/{cleaned_id_1}/train",
                headers=headers_a,
                json={"task_type": "clustering", "n_clusters": 3, "random_state": 42},
            )
            assert cluster_resp.status_code == 200, cluster_resp.text
            cluster_run_id = cluster_resp.json()["id"]
            cluster_explain = client.get(f"/api/ml/runs/{cluster_run_id}/explain", headers=headers_a)
            assert cluster_explain.status_code == 400

            # 12) AI Analyst /api/assistant/query (builtin), history GET & DELETE
            questions = [
                "Hello!",
                "Check data quality and missing values",
                "What are the top correlations?",
                "Give me an executive summary of this dataset",
            ]
            for q in questions:
                a_resp = client.post(
                    "/api/assistant/query",
                    headers=headers_a,
                    json={"dataset_id": cleaned_id_1, "question": q, "provider": "builtin"},
                )
                assert a_resp.status_code == 200, f"Assistant query failed for '{q}': {a_resp.text}"
                a_data = a_resp.json()
                assert a_data["role"] == "assistant"
                assert a_data["provider_used"] == "built-in"
                assert isinstance(a_data["content"], str) and len(a_data["content"]) > 0

            hist_resp = client.get(f"/api/assistant/{cleaned_id_1}/history", headers=headers_a)
            assert hist_resp.status_code == 200
            hist = hist_resp.json()
            assert len(hist) == len(questions) * 2  # user + assistant pairs

            del_hist_resp = client.delete(f"/api/assistant/{cleaned_id_1}/history", headers=headers_a)
            assert del_hist_resp.status_code == 200
            assert del_hist_resp.json()["cleared"] is True

            hist_after = client.get(f"/api/assistant/{cleaned_id_1}/history", headers=headers_a)
            assert hist_after.status_code == 200
            assert hist_after.json() == []

        finally:
            # 13) Clean up & verify deletion returns 404 afterward
            for cid in created_dataset_ids:
                del_resp = client.delete(f"/api/datasets/{cid}", headers=headers_a)
                assert del_resp.status_code == 200
                assert client.get(f"/api/datasets/{cid}", headers=headers_a).status_code == 404


# ---------------------------------------------------------------------------
# 4. SQLite Compatibility Check
# ---------------------------------------------------------------------------
class TestSQLiteCompatibility:
    def test_health_reports_sqlite_connected(self, client: TestClient):
        resp = client.get("/api/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert body["database_backend"] == "sqlite"
        assert body["database"]["connected"] is True
