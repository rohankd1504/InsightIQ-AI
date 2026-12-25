"""Phase 1 security test suite for InsightIQ AI.

Covers:
1. Two-user dataset isolation (IDOR protection) across all dataset-scoped endpoints
2. Public sample dataset read access & delete protection (403)
3. Production JWT secret guardrails
4. Auth rate limiting (login, register, forgot-password) & password reset hardening
5. Trusted proxy IP extraction (_get_client_ip)
6. Safe streaming upload & DataFrame size limit enforcement
7. Model artifact path traversal protection (validate_model_path / safe_load_model)
8. HTTP security headers & conditional HSTS
"""

import io
import uuid
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest
from fastapi import UploadFile
from fastapi.testclient import TestClient

from app import config as config_module
from app.config import Settings, settings
from app.database import SessionLocal
from app.models import PasswordResetToken
from app.routers import auth as auth_router
from app.services import data_loader, model_security


SAMPLE_CSV = (
    "age,income,segment,churn\n"
    "25,50000,A,0\n"
    "32,64000,B,1\n"
    "45,82000,A,0\n"
    "29,58000,C,1\n"
    "51,95000,B,0\n"
    "37,71000,A,0\n"
    "41,79000,C,1\n"
    "23,45000,B,1\n"
    "38,73000,A,0\n"
    "48,88000,C,0\n"
)


def _upload_private_csv(client: TestClient, headers: dict, filename: str = "private_alice.csv") -> str:
    resp = client.post(
        "/api/datasets/upload",
        headers=headers,
        files={"file": (filename, SAMPLE_CSV.encode("utf-8"), "text/csv")},
    )
    assert resp.status_code == 200, f"Upload failed: {resp.status_code} {resp.text}"
    return resp.json()["id"]


# ---------------------------------------------------------------------------
# 1. Two-user isolation (IDOR)
# ---------------------------------------------------------------------------
class TestTwoUserIsolation:
    def test_private_dataset_idor_returns_404(self, client: TestClient, user_a: dict, user_b: dict):
        dataset_id = _upload_private_csv(client, user_a["headers"])

        # Owner CAN read their own dataset and see it in listings
        assert client.get(f"/api/datasets/{dataset_id}", headers=user_a["headers"]).status_code == 200
        owner_ids = {d["id"] for d in client.get("/api/datasets", headers=user_a["headers"]).json()}
        assert dataset_id in owner_ids

        # User B and unauthenticated client MUST NOT see it in list
        b_ids = {d["id"] for d in client.get("/api/datasets", headers=user_b["headers"]).json()}
        anon_ids = {d["id"] for d in client.get("/api/datasets").json()}
        assert dataset_id not in b_ids
        assert dataset_id not in anon_ids

        endpoints = [
            ("GET", f"/api/datasets/{dataset_id}", None),
            ("GET", f"/api/datasets/{dataset_id}/preview", None),
            ("GET", f"/api/datasets/{dataset_id}/download", None),
            ("DELETE", f"/api/datasets/{dataset_id}", None),
            ("GET", f"/api/analytics/{dataset_id}/eda", None),
            ("GET", f"/api/analytics/{dataset_id}/chart?chart_type=bar&x_col=segment&y_col=income", None),
            ("POST", f"/api/preprocess/{dataset_id}", {"save_as_new": False}),
            (
                "POST",
                f"/api/ml/{dataset_id}/train",
                {"task_type": "classification", "target_column": "churn"},
            ),
            ("GET", f"/api/ml/{dataset_id}/runs", None),
            ("GET", f"/api/assistant/{dataset_id}/history", None),
            ("DELETE", f"/api/assistant/{dataset_id}/history", None),
        ]

        for actor_name, actor_headers in [("user_b", user_b["headers"]), ("anon", {})]:
            for method, url, json_body in endpoints:
                resp = client.request(method, url, headers=actor_headers, json=json_body)
                assert resp.status_code == 404, (
                    f"IDOR failure for {actor_name} on {method} {url}: "
                    f"expected 404, got {resp.status_code} ({resp.text})"
                )

        # Clean up Alice's private dataset as Alice
        del_resp = client.delete(f"/api/datasets/{dataset_id}", headers=user_a["headers"])
        assert del_resp.status_code == 200


# ---------------------------------------------------------------------------
# 2. Public sample datasets
# ---------------------------------------------------------------------------
class TestSampleDatasets:
    def test_sample_dataset_readable_by_all(self, client: TestClient, user_a: dict, sample_dataset_id: str):
        for headers in ({}, user_a["headers"]):
            assert client.get(f"/api/datasets/{sample_dataset_id}", headers=headers).status_code == 200
            assert client.get(f"/api/datasets/{sample_dataset_id}/preview", headers=headers).status_code == 200
            assert client.get(f"/api/datasets/{sample_dataset_id}/download", headers=headers).status_code == 200

    def test_sample_dataset_delete_forbidden(self, client: TestClient, user_a: dict, sample_dataset_id: str):
        for headers in ({}, user_a["headers"]):
            resp = client.delete(f"/api/datasets/{sample_dataset_id}", headers=headers)
            assert resp.status_code == 403, f"Expected 403 deleting sample dataset, got {resp.status_code}"


# ---------------------------------------------------------------------------
# 3. JWT production guardrails
# ---------------------------------------------------------------------------
class TestJWTGuardrails:
    def test_default_dev_secret_rejected_in_production(self):
        default_secret = config_module.DEFAULT_DEV_JWT_SECRET
        cfg = Settings(APP_ENV="production", JWT_SECRET=default_secret, ALLOW_SQLITE_FALLBACK=True)
        with pytest.raises(RuntimeError):
            cfg.validate_production_security()

    def test_short_secret_rejected_in_production(self):
        cfg = Settings(APP_ENV="production", JWT_SECRET="too-short-secret", ALLOW_SQLITE_FALLBACK=True)
        with pytest.raises(RuntimeError):
            cfg.validate_production_security()

    def test_strong_secret_passes_in_production(self):
        strong_secret = "x" * 40
        cfg = Settings(APP_ENV="production", JWT_SECRET=strong_secret, ALLOW_SQLITE_FALLBACK=True)
        cfg.validate_production_security()  # should not raise


# ---------------------------------------------------------------------------
# 4. Auth rate limiting & password reset hardening
# ---------------------------------------------------------------------------
class TestAuthRateLimitingAndReset:
    def test_login_rate_limit_returns_429(self, client: TestClient, monkeypatch):
        monkeypatch.setattr(settings, "LOGIN_RATE_LIMIT_PER_IP", 3)
        monkeypatch.setattr(settings, "LOGIN_RATE_LIMIT_PER_EMAIL", 10)
        auth_router.reset_rate_limiter()

        statuses = []
        for i in range(4):
            resp = client.post(
                "/api/auth/login",
                json={"email": f"ratelimit{i}@example.com", "password": "WrongPassword!123"},
            )
            statuses.append(resp.status_code)

        assert statuses[:3] == [401, 401, 401]
        assert statuses[3] == 429

    def test_register_rate_limit_returns_429(self, client: TestClient, monkeypatch):
        monkeypatch.setattr(settings, "REGISTER_RATE_LIMIT_PER_IP", 2)
        auth_router.reset_rate_limiter()

        statuses = []
        for _ in range(3):
            unique_email = f"rlreg-{uuid.uuid4().hex[:8]}@example.com"
            resp = client.post(
                "/api/auth/register",
                json={
                    "email": unique_email,
                    "password": "ValidStrongPassword!123",
                    "full_name": "Rate Test",
                },
            )
            statuses.append(resp.status_code)

        assert statuses[:2] == [201, 201]
        assert statuses[2] == 429

    def test_forgot_password_rate_limit_returns_429(self, client: TestClient, monkeypatch):
        monkeypatch.setattr(settings, "RESET_RATE_LIMIT_PER_IP", 2)
        monkeypatch.setattr(settings, "RESET_RATE_LIMIT_PER_EMAIL", 10)
        auth_router.reset_rate_limiter()

        statuses = []
        for i in range(3):
            resp = client.post(
                "/api/auth/forgot-password",
                json={"email": f"forgot{i}@example.com"},
            )
            statuses.append(resp.status_code)

        assert statuses[:2] == [200, 200]
        assert statuses[2] == 429

    def test_forgot_password_never_leaks_token_in_production(
        self, client: TestClient, user_a: dict, monkeypatch
    ):
        monkeypatch.setattr(settings, "APP_ENV", "production")
        monkeypatch.setattr(settings, "ALLOW_DEV_RESET_TOKEN_DISPLAY", True)
        monkeypatch.setattr(settings, "SMTP_HOST", "")
        monkeypatch.setattr(settings, "SMTP_FROM_EMAIL", "")
        auth_router.reset_rate_limiter()

        resp = client.post(
            "/api/auth/forgot-password",
            json={"email": user_a["user"]["email"]},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert "reset_token" not in body
        assert "dev_mode" not in body

    def test_reset_password_min_length_and_single_use_hashed_token(
        self, client: TestClient, user_a: dict, monkeypatch
    ):
        # Enable explicit local dev reset token return for this test only
        monkeypatch.setattr(settings, "APP_ENV", "development")
        monkeypatch.setattr(settings, "ALLOW_DEV_RESET_TOKEN_DISPLAY", True)
        monkeypatch.setattr(settings, "SMTP_HOST", "")
        monkeypatch.setattr(settings, "SMTP_FROM_EMAIL", "")
        auth_router.reset_rate_limiter()

        forgot_resp = client.post(
            "/api/auth/forgot-password",
            json={"email": user_a["user"]["email"]},
        )
        assert forgot_resp.status_code == 200
        raw_token = forgot_resp.json().get("reset_token")
        assert raw_token, "Expected dev reset token when explicitly enabled in development."

        # Token stored in DB must be hashed (never raw)
        db = SessionLocal()
        try:
            records = db.query(PasswordResetToken).all()
            assert records, "Expected PasswordResetToken row in DB."
            assert all(r.token_hash != raw_token for r in records)
        finally:
            db.close()

        # Short password (< 12 chars) rejected by Pydantic validation
        short_resp = client.post(
            "/api/auth/reset-password",
            json={"token": raw_token, "new_password": "short"},
        )
        assert short_resp.status_code == 422

        # Valid reset succeeds once
        new_pw = "NewAliceStrongPassword!789"
        ok_resp = client.post(
            "/api/auth/reset-password",
            json={"token": raw_token, "new_password": new_pw},
        )
        assert ok_resp.status_code == 200
        assert ok_resp.json().get("reset") is True

        # Second use of the same token MUST fail (single-use)
        reuse_resp = client.post(
            "/api/auth/reset-password",
            json={"token": raw_token, "new_password": "AnotherStrongPassword!999"},
        )
        assert reuse_resp.status_code == 400


# ---------------------------------------------------------------------------
# 5. Trusted proxy IP extraction
# ---------------------------------------------------------------------------
class TestTrustedProxyIP:
    def test_ignores_xff_from_untrusted_host(self, monkeypatch):
        monkeypatch.setattr(settings, "TRUSTED_PROXY_HOSTS", "10.0.0.1")
        fake_req = SimpleNamespace(
            client=SimpleNamespace(host="203.0.113.5"),
            headers={"x-forwarded-for": "1.2.3.4, 10.0.0.1"},
        )
        assert auth_router._get_client_ip(fake_req) == "203.0.113.5"

    def test_trusts_xff_from_trusted_proxy_host(self, monkeypatch):
        monkeypatch.setattr(settings, "TRUSTED_PROXY_HOSTS", "10.0.0.1,10.0.0.2")
        fake_req = SimpleNamespace(
            client=SimpleNamespace(host="10.0.0.1"),
            headers={"x-forwarded-for": "198.51.100.7, 10.0.0.1"},
        )
        assert auth_router._get_client_ip(fake_req) == "198.51.100.7"


# ---------------------------------------------------------------------------
# 6. Upload security & DataFrame limits
# ---------------------------------------------------------------------------
class TestUploadSecurity:
    def test_save_upload_safely_rejects_oversized_and_cleans_up(self, tmp_path: Path):
        dest = tmp_path / "oversized.csv"
        payload = b"a" * (2 * 1024)  # 2 KB
        upload = UploadFile(filename="big.csv", file=io.BytesIO(payload))

        with pytest.raises(data_loader.UploadTooLargeError):
            data_loader.save_upload_safely(upload, dest, max_bytes=1024)

        assert not dest.exists(), "Partial file must be deleted when upload exceeds max_bytes."

    def test_save_upload_safely_accepts_valid_size(self, tmp_path: Path):
        dest = tmp_path / "valid.csv"
        payload = b"col1,col2\n1,2\n3,4\n"
        upload = UploadFile(filename="valid.csv", file=io.BytesIO(payload))

        written = data_loader.save_upload_safely(upload, dest, max_bytes=1024)
        assert written == len(payload)
        assert dest.exists()
        assert dest.read_bytes() == payload

    def test_validate_dataframe_limits_rejects_rows_and_cols(self):
        df_rows = pd.DataFrame({"a": range(11)})
        with pytest.raises(ValueError):
            data_loader.validate_dataframe_limits(df_rows, max_rows=10, max_cols=50)

        df_cols = pd.DataFrame({f"c{i}": [1] for i in range(6)})
        with pytest.raises(ValueError):
            data_loader.validate_dataframe_limits(df_cols, max_rows=100, max_cols=5)

        df_ok = pd.DataFrame({"a": [1, 2], "b": [3, 4]})
        data_loader.validate_dataframe_limits(df_ok, max_rows=10, max_cols=5)


# ---------------------------------------------------------------------------
# 7. Model path traversal protection
# ---------------------------------------------------------------------------
class TestModelPathSecurity:
    def test_rejects_traversal_and_outside_paths_and_bad_ext(self, tmp_storage_dir: Path):
        bad_paths = [
            "../../etc/passwd",
            "/etc/passwd",
            str(tmp_storage_dir / "datasets" / "not_a_model.joblib"),
            str(tmp_storage_dir / "models" / "evil.pkl"),
            str(tmp_storage_dir / "models" / "script.py"),
        ]
        for bad in bad_paths:
            with pytest.raises(ValueError):
                model_security.validate_model_path(bad)
            with pytest.raises(ValueError):
                model_security.safe_load_model(bad)

    def test_accepts_valid_joblib_path_inside_models_dir(self, tmp_storage_dir: Path):
        valid_path = tmp_storage_dir / "models" / "sample_model.joblib"
        resolved = model_security.validate_model_path(str(valid_path))
        assert resolved == valid_path.resolve()


# ---------------------------------------------------------------------------
# 8. HTTP security headers & conditional HSTS
# ---------------------------------------------------------------------------
class TestSecurityHeaders:
    def test_health_includes_required_security_headers_without_hsts_on_http(
        self, client: TestClient, monkeypatch
    ):
        monkeypatch.setattr(settings, "ENABLE_HSTS", False)
        resp = client.get("/api/health")
        assert resp.status_code == 200
        h = {k.lower(): v for k, v in resp.headers.items()}
        assert h.get("x-content-type-options") == "nosniff"
        assert h.get("x-frame-options") == "DENY"
        assert "referrer-policy" in h
        assert "permissions-policy" in h
        assert "content-security-policy" in h
        assert "strict-transport-security" not in h

    def test_hsts_not_sent_over_plain_http_even_when_enabled(
        self, client: TestClient, monkeypatch
    ):
        monkeypatch.setattr(settings, "ENABLE_HSTS", True)
        resp = client.get("/api/health")
        assert resp.status_code == 200
        h = {k.lower(): v for k, v in resp.headers.items()}
        assert "strict-transport-security" not in h

    def test_hsts_sent_when_enabled_and_forwarded_proto_https(
        self, client: TestClient, monkeypatch
    ):
        monkeypatch.setattr(settings, "ENABLE_HSTS", True)
        monkeypatch.setattr(settings, "TRUSTED_PROXY_HOSTS", "testclient")
        resp = client.get("/api/health", headers={"x-forwarded-proto": "https"})
        assert resp.status_code == 200
        h = {k.lower(): v for k, v in resp.headers.items()}
        assert "strict-transport-security" in h
        assert "max-age=" in h["strict-transport-security"]
