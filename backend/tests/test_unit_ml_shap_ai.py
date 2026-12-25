"""Unit tests for ML feature engineering, training/comparison, SHAP, and AI analyst.

All model artifacts are saved into isolated pytest tmp_path directories via monkeypatch.
External LLM HTTP calls are mocked — zero network calls, zero Neon/insightiq.db access.
"""

import asyncio
import math
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pandas as pd
import pytest

from app.config import settings
from app.services.ai_service import _builtin_analyst_answer, answer_question
from app.services.ml_service import (
    detect_date_columns,
    detect_id_columns,
    engineer_features,
    train_and_compare,
)
from app.services.shap_service import compute_global_shap, predict_and_explain_row


def _make_sales_df(n: int = 80, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2025-01-01", periods=n, freq="D").strftime("%Y-%m-%d")
    qty = rng.integers(1, 10, size=n)
    price = rng.choice([250.0, 500.0, 1000.0, 1500.0], size=n)
    revenue = qty * price
    region = rng.choice(["North", "South", "West"], size=n)
    return pd.DataFrame(
        {
            "order_id": [f"ORD-{i:05d}" for i in range(n)],
            "order_date": dates,
            "quantity": qty,
            "unit_price_inr": price,
            "region": region,
            "total_amount": revenue,
        }
    )


def _make_binary_df(n: int = 100, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    age = rng.integers(20, 65, size=n)
    spend = rng.normal(500, 120, size=n)
    tenure = rng.integers(1, 36, size=n)
    logit = -1.5 + 0.04 * (age - 40) + 0.008 * (spend - 500) - 0.05 * tenure
    prob = 1.0 / (1.0 + np.exp(-logit))
    churn = (rng.random(n) < prob).astype(int)
    return pd.DataFrame(
        {
            "customer_id": [f"CUST-{i:04d}" for i in range(n)],
            "order_date": pd.date_range("2025-01-01", periods=n, freq="D").strftime("%Y-%m-%d"),
            "age": age,
            "monthly_spend": np.round(spend, 2),
            "tenure_months": tenure,
            "plan": rng.choice(["Basic", "Pro", "Enterprise"], size=n),
            "churned": np.where(churn == 1, "Yes", "No"),
        }
    )


def _assert_no_nan_inf(obj: Any) -> None:
    if isinstance(obj, float):
        assert math.isfinite(obj), f"Found non-finite float: {obj}"
    elif isinstance(obj, dict):
        for v in obj.values():
            _assert_no_nan_inf(v)
    elif isinstance(obj, list):
        for v in obj:
            _assert_no_nan_inf(v)


# ---------------------------------------------------------------------------
# Feature engineering
# ---------------------------------------------------------------------------


class TestFeatureEngineering:
    def test_detect_date_and_id_columns_and_engineer_features(self):
        df = _make_sales_df(n=40)
        cols = ["order_id", "order_date", "quantity", "unit_price_inr", "region"]

        date_cols = detect_date_columns(df, cols)
        assert "order_date" in date_cols
        assert "order_id" not in date_cols
        assert "quantity" not in date_cols

        excluded = detect_id_columns(df, cols, date_cols)
        excluded_names = {e["column"] for e in excluded}
        assert "order_id" in excluded_names
        assert "order_date" not in excluded_names
        assert "quantity" not in excluded_names

        selected = [c for c in cols if c not in excluded_names]
        eng = engineer_features(df, selected, date_cols)

        assert "order_id" not in eng.columns
        assert "order_date" not in eng.columns
        for suffix in ("year", "month", "day", "weekday", "is_weekend"):
            assert f"order_date_{suffix}" in eng.columns
        assert eng["order_date_year"].iloc[0] == 2025
        assert eng["order_date_month"].iloc[0] == 1
        assert eng["order_date_day"].iloc[0] == 1
        assert set(eng["order_date_is_weekend"].unique()).issubset({0.0, 1.0})


# ---------------------------------------------------------------------------
# train_and_compare
# ---------------------------------------------------------------------------


class TestTrainAndCompare:
    def test_regression_uses_only_regressors_excludes_id_and_computes_formula_baseline(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path))
        df = _make_sales_df(n=80, seed=42)

        res = train_and_compare(
            df=df,
            run_id="reg_sales_001",
            task_type="regression",
            target_column="total_amount",
            feature_columns=["order_id", "order_date", "quantity", "unit_price_inr", "region"],
            random_state=42,
        )

        assert res["task_type"] == "regression"
        assert "order_id" not in res["feature_columns"]
        excluded_names = {e["column"] for e in res["meta"]["excluded_columns"]}
        assert "order_id" in excluded_names
        assert "order_date" in res["meta"]["date_columns_engineered"]
        assert Path(res["model_path"]).exists()

        # Verify ONLY regressor models (plus formula baseline) appear
        allowed_models = {
            "Linear Regression",
            "Ridge Regression",
            "Decision Tree",
            "Random Forest",
            "Gradient Boosting",
            "Formula (quantity × unit_price_inr)",
        }
        returned_models = {r["model"] for r in res["metrics_comparison"]}
        assert returned_models.issubset(allowed_models)
        assert "Logistic Regression" not in returned_models

        # Formula baseline should match exact quantity * unit_price_inr
        fb = res["meta"]["formula_baseline"]
        assert fb is not None
        assert fb["dataset_match_pct"] == 100.0
        assert fb["test_metrics"]["r2_score"] == pytest.approx(1.0, abs=1e-4)
        assert fb["test_metrics"]["mae"] == pytest.approx(0.0, abs=1e-4)
        assert res["residuals"] is not None and len(res["residuals"]) > 0
        assert res["confusion_matrix"] is None
        assert res["roc_curve"] is None

    def test_classification_rejects_continuous_numeric_target(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path))
        df = pd.DataFrame(
            {
                "f1": np.linspace(0, 10, 50),
                "target": np.linspace(1.0, 100.0, 50),  # 50 unique numeric values > 25
            }
        )
        with pytest.raises(ValueError, match="Regression"):
            train_and_compare(
                df=df,
                run_id="cls_reject_001",
                task_type="classification",
                target_column="target",
                feature_columns=["f1"],
            )

    def test_binary_classification_returns_confusion_matrix_and_roc(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path))
        df = _make_binary_df(n=100, seed=7)

        res = train_and_compare(
            df=df,
            run_id="cls_bin_001",
            task_type="classification",
            target_column="churned",
            feature_columns=["customer_id", "order_date", "age", "monthly_spend", "tenure_months", "plan"],
            random_state=42,
        )

        assert res["task_type"] == "classification"
        assert "customer_id" not in res["feature_columns"]
        assert res["confusion_matrix"] is not None
        assert len(res["confusion_matrix"]["labels"]) == 2
        assert len(res["confusion_matrix"]["matrix"]) == 2
        assert res["roc_curve"] is not None and len(res["roc_curve"]) >= 2
        assert res["residuals"] is None
        assert Path(res["model_path"]).exists()

    def test_clustering_returns_pca_points_and_cluster_summaries(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path))
        rng = np.random.default_rng(42)
        c1 = rng.normal([0, 0], 0.5, size=(20, 2))
        c2 = rng.normal([8, 8], 0.5, size=(20, 2))
        c3 = rng.normal([0, 8], 0.5, size=(20, 2))
        pts = np.vstack([c1, c2, c3])
        df = pd.DataFrame({"x": pts[:, 0], "y": pts[:, 1]})

        res = train_and_compare(
            df=df,
            run_id="clust_001",
            task_type="clustering",
            feature_columns=["x", "y"],
            n_clusters=3,
            random_state=42,
        )

        assert res["task_type"] == "clustering"
        summary = res["cluster_summary"]
        assert summary is not None
        assert len(summary["points"]) == 60
        assert len(summary["clusters"]) == 3
        assert sum(c["count"] for c in summary["clusters"]) == 60
        assert len(summary["explained_variance"]) == 2
        assert res["best_metrics"]["silhouette_score"] > 0.5

    def test_reproducibility_with_same_random_state(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path))
        df = _make_binary_df(n=80, seed=12)

        r1 = train_and_compare(
            df=df,
            run_id="repro_1",
            task_type="classification",
            target_column="churned",
            feature_columns=["age", "monthly_spend", "tenure_months", "plan"],
            random_state=123,
        )
        r2 = train_and_compare(
            df=df,
            run_id="repro_2",
            task_type="classification",
            target_column="churned",
            feature_columns=["age", "monthly_spend", "tenure_months", "plan"],
            random_state=123,
        )
        assert r1["best_model_name"] == r2["best_model_name"]
        assert r1["metrics_comparison"] == r2["metrics_comparison"]


# ---------------------------------------------------------------------------
# SHAP (compute_global_shap, predict_and_explain_row)
# ---------------------------------------------------------------------------


class TestShapService:
    def test_shap_regression_and_no_id_leakage(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path))
        df = _make_sales_df(n=80, seed=42)
        ml_res = train_and_compare(
            df=df,
            run_id="shap_reg_001",
            task_type="regression",
            target_column="total_amount",
            feature_columns=["order_id", "order_date", "quantity", "unit_price_inr", "region"],
            random_state=42,
        )
        model_path = ml_res["model_path"]

        global_shap = compute_global_shap(model_path)
        assert global_shap["task_type"] == "regression"
        assert "order_id" not in global_shap["feature_columns"]
        assert all("order_id" not in item["feature"] for item in global_shap["global_summary"])
        assert len(global_shap["global_summary"]) > 0
        _assert_no_nan_inf(global_shap)

        local = predict_and_explain_row(
            model_path,
            {"order_date": "2025-02-15", "quantity": 4, "unit_price_inr": 1000.0, "region": "North"},
        )
        assert isinstance(local["prediction"], (int, float))
        assert isinstance(local["explanation_text"], str) and len(local["explanation_text"]) > 20
        assert isinstance(local["model_predictions"], list) and len(local["model_predictions"]) >= 3
        assert local["baseline_prediction"] is not None
        assert local["baseline_prediction"]["prediction"] == pytest.approx(4000.0, abs=1e-2)
        assert all("order_id" not in c["feature"] for c in local["contributions"])
        _assert_no_nan_inf(local)

    def test_shap_binary_classification_and_no_id_leakage(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path))
        df = _make_binary_df(n=90, seed=42)
        ml_res = train_and_compare(
            df=df,
            run_id="shap_cls_001",
            task_type="classification",
            target_column="churned",
            feature_columns=["customer_id", "order_date", "age", "monthly_spend", "tenure_months", "plan"],
            random_state=42,
        )
        model_path = ml_res["model_path"]

        global_shap = compute_global_shap(model_path)
        assert global_shap["task_type"] == "classification"
        assert "customer_id" not in global_shap["feature_columns"]
        assert all("customer_id" not in item["feature"] for item in global_shap["global_summary"])
        _assert_no_nan_inf(global_shap)

        local = predict_and_explain_row(
            model_path,
            {"order_date": "2025-03-01", "age": 45, "monthly_spend": 650.0, "tenure_months": 6, "plan": "Pro"},
        )
        assert local["prediction"] in ("Yes", "No")
        assert local["confidence_level"] in ("High", "Moderate", "Low")
        assert isinstance(local["explanation_text"], str) and len(local["explanation_text"]) > 20
        assert isinstance(local["model_predictions"], list) and len(local["model_predictions"]) >= 2
        assert local["baseline_prediction"] is None
        assert local["probabilities"] is not None
        assert sum(local["probabilities"].values()) == pytest.approx(1.0, abs=1e-2)
        assert all("customer_id" not in c["feature"] for c in local["contributions"])
        _assert_no_nan_inf(local)


# ---------------------------------------------------------------------------
# AI Analyst (_builtin_analyst_answer & answer_question)
# ---------------------------------------------------------------------------


class TestAiAnalyst:
    @pytest.fixture()
    def analyst_df(self) -> pd.DataFrame:
        df = pd.DataFrame(
            {
                "sales": [100.0, 200.0, 300.0, 400.0, 500.0, np.nan],
                "profit": [10.0, 20.0, 30.0, 40.0, 50.0, 60.0],
                "region": ["North", "South", "North", "East", "West", "North"],
            }
        )
        return df

    def test_greetings_help_and_thanks_conversational(self, analyst_df):
        greeting = _builtin_analyst_answer(analyst_df, "Demo Sales", "hello")
        assert "Demo Sales" in greeting
        assert "6" in greeting

        help_resp = _builtin_analyst_answer(analyst_df, "Demo Sales", "what can you do?")
        assert "Executive Summary" in help_resp
        assert "Correlations" in help_resp

        thanks = _builtin_analyst_answer(analyst_df, "Demo Sales", "thanks!")
        assert "welcome" in thanks.lower()

    def test_quality_correlation_ml_and_column_answers_cite_real_numbers(self, analyst_df):
        qual = _builtin_analyst_answer(analyst_df, "Demo Sales", "Are there any missing values or quality issues?")
        assert "Data Quality Report" in qual
        assert "sales" in qual
        assert "1 missing" in qual

        corr = _builtin_analyst_answer(analyst_df, "Demo Sales", "What are the strongest correlations?")
        assert "sales" in corr and "profit" in corr
        assert "1.0" in corr

        col_resp = _builtin_analyst_answer(analyst_df, "Demo Sales", "Tell me about sales")
        assert "300.0" in col_resp  # exact mean & median of [100..500]
        assert "100.0" in col_resp and "500.0" in col_resp

        ml_summary = {
            "task_type": "regression",
            "target_column": "profit",
            "best_model_name": "Random Forest",
            "best_metrics": {"model": "Random Forest", "r2_score": 0.985, "mae": 1.2},
            "feature_importance": [{"feature": "sales", "importance": 0.92}],
        }
        ml_resp = _builtin_analyst_answer(
            analyst_df, "Demo Sales", "How did the ML model perform?", latest_ml_summary=ml_summary
        )
        assert "Random Forest" in ml_resp
        assert "0.985" in ml_resp
        assert "sales" in ml_resp

    def test_external_provider_failure_falls_back_without_leaking_api_key(
        self, analyst_df, monkeypatch: pytest.MonkeyPatch
    ):
        secret_key = "sk-super-secret-never-leak-12345"

        class FailingAsyncClient:
            def __init__(self, *args, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return False

            async def post(self, *args, **kwargs):
                raise httpx.ConnectError(f"Connection failed with key {secret_key}")

        monkeypatch.setattr(httpx, "AsyncClient", FailingAsyncClient)

        result = asyncio.run(
            answer_question(
                df=analyst_df,
                dataset_name="Demo Sales",
                question="Give me a quality report",
                provider="openai",
                api_key=secret_key,
            )
        )
        assert result["provider_used"] == "built-in (fallback)"
        assert secret_key not in result["answer"]
        assert "Data Quality Report" in result["answer"]
