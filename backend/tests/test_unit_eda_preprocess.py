"""Unit tests for EDA, chart builder, preprocessing, and data_loader helpers.

All tests are purely in-memory DataFrame operations with zero DB/network/disk side effects.
"""

import math
import numpy as np
import pandas as pd
import pytest

from app.services.data_loader import (
    extract_columns_meta,
    infer_column_type,
    safe_json_value,
)
from app.services.eda_service import build_chart_data, compute_eda
from app.services.preprocess_service import run_preprocessing


# ---------------------------------------------------------------------------
# Data loader helpers
# ---------------------------------------------------------------------------


class TestDataLoaderHelpers:
    def test_infer_column_type_all_variants(self):
        assert infer_column_type(pd.Series([True, False, True])) == "boolean"
        assert infer_column_type(pd.Series([0, 1, 0, 1])) == "binary"
        assert infer_column_type(pd.Series([1.5, 2.5, 3.5, 4.5, 5.5])) == "numeric"
        assert infer_column_type(pd.Series(pd.date_range("2025-01-01", periods=5))) == "datetime"
        assert infer_column_type(
            pd.Series(["2025-01-01", "2025-01-02", "2025-01-03", "2025-01-04", "2025-01-05"])
        ) == "datetime"
        assert infer_column_type(pd.Series(["North", "South", "East", "North", "South"])) == "categorical"
        # High-cardinality distinct strings should be inferred as text
        assert infer_column_type(pd.Series([f"unique_comment_{i}" for i in range(40)])) == "text"

    def test_safe_json_value_handles_special_types(self):
        assert safe_json_value(None) is None
        assert safe_json_value(float("nan")) is None
        assert safe_json_value(float("inf")) is None
        assert safe_json_value(float("-inf")) is None
        assert safe_json_value(np.nan) is None
        assert safe_json_value(np.inf) is None
        assert safe_json_value(-np.inf) is None
        assert safe_json_value(pd.NA) is None
        assert safe_json_value(np.float64(3.14159265)) == 3.141593
        assert safe_json_value(np.int64(42)) == 42
        assert isinstance(safe_json_value(np.int64(42)), int)
        assert safe_json_value(np.bool_(True)) is True
        assert isinstance(safe_json_value(np.bool_(True)), bool)
        assert safe_json_value("hello") == "hello"

    def test_extract_columns_meta(self):
        df = pd.DataFrame(
            {
                "amount": [10.0, 20.0, None, 40.0],
                "region": ["North", "South", "North", "East"],
                "flag": [True, False, True, False],
            }
        )
        meta = extract_columns_meta(df)
        assert len(meta) == 3

        by_name = {m["name"]: m for m in meta}
        assert by_name["amount"]["inferred_type"] == "numeric"
        assert by_name["amount"]["missing_count"] == 1
        assert by_name["amount"]["missing_pct"] == 25.0
        assert by_name["amount"]["unique_count"] == 3

        assert by_name["region"]["inferred_type"] == "categorical"
        assert by_name["region"]["missing_count"] == 0
        assert by_name["region"]["unique_count"] == 3

        assert by_name["flag"]["inferred_type"] == "boolean"
        assert by_name["flag"]["unique_count"] == 2


# ---------------------------------------------------------------------------
# EDA (compute_eda)
# ---------------------------------------------------------------------------


class TestComputeEda:
    def test_standard_dataframe_stats_and_correlation(self):
        rng = np.random.default_rng(42)
        x = np.linspace(1, 50, 50)
        y = 2.0 * x + rng.normal(0, 1.0, 50)
        z = -1.5 * x + rng.normal(0, 1.0, 50)
        df = pd.DataFrame(
            {
                "x": x,
                "y": y,
                "z": z,
                "cat": ["A", "B", "C", "A", "B"] * 10,
            }
        )
        # Inject missing values and a duplicate row
        df.loc[0, "y"] = np.nan
        df.loc[1, "cat"] = np.nan
        df = pd.concat([df, df.iloc[[5, 6]]], ignore_index=True)

        result = compute_eda(df)
        ov = result["overview"]

        assert ov["row_count"] == 52
        assert ov["column_count"] == 4
        assert ov["numeric_count"] == 3
        assert ov["categorical_count"] == 1
        assert ov["duplicate_rows"] == 2
        assert ov["total_missing"] == 2
        expected_miss_pct = round(2 / (52 * 4) * 100, 2)
        assert ov["missing_pct"] == expected_miss_pct
        assert 0.0 <= ov["quality_score"] <= 100.0
        assert ov["quality_score"] < 100.0

        # Column profiles
        cols = {c["name"]: c for c in result["columns"]}
        assert cols["x"]["mean"] == pytest.approx(float(df["x"].mean()), abs=1e-4)
        assert cols["x"]["median"] == pytest.approx(float(df["x"].median()), abs=1e-4)
        assert "histogram" in cols["x"] and len(cols["x"]["histogram"]) >= 4
        assert "top_values" in cols["cat"] and len(cols["cat"]["top_values"]) >= 1

        # Correlation matrix & top pairs
        corr = result["correlation"]
        assert corr["columns"] == ["x", "y", "z"]
        assert len(corr["matrix"]) == 3
        assert len(corr["matrix"][0]) == 3
        assert corr["matrix"][0][0] == pytest.approx(1.0, abs=1e-3)
        assert len(corr["top_pairs"]) == 3
        # Top pair should be strong linear correlation
        assert abs(corr["top_pairs"][0]["correlation"]) > 0.9
        assert corr["top_pairs"][0]["strength"] == "Strong"
        assert isinstance(result["insights"], list) and len(result["insights"]) >= 3

    def test_all_null_numeric_column_edge_case(self):
        df = pd.DataFrame(
            {
                "all_null": pd.Series([np.nan, np.nan, np.nan, np.nan], dtype=float),
                "valid_num": [1.0, 2.0, 3.0, 4.0],
                "label": ["a", "b", "c", "d"],
            }
        )
        result = compute_eda(df)
        ov = result["overview"]
        assert 0.0 <= ov["quality_score"] <= 100.0
        assert ov["total_missing"] == 4
        cols = {c["name"]: c for c in result["columns"]}
        assert cols["all_null"]["missing_count"] == 4
        assert cols["all_null"]["missing_pct"] == 100.0
        assert "mean" not in cols["all_null"]
        # Correlation matrix should have no NaN/Inf
        for row in result["correlation"]["matrix"]:
            for val in row:
                assert math.isfinite(val)

    def test_zero_numeric_columns_edge_case(self):
        df = pd.DataFrame(
            {
                "city": ["Pune", "Mumbai", "Delhi", "Pune"],
                "segment": ["Retail", "SMB", "Enterprise", "Retail"],
            }
        )
        result = compute_eda(df)
        ov = result["overview"]
        assert ov["numeric_count"] == 0
        assert ov["categorical_count"] == 2
        assert ov["quality_score"] == pytest.approx(100.0 - min(20, (1 / 4) * 100), abs=0.2)
        assert result["correlation"] == {"columns": [], "matrix": [], "top_pairs": []}

    def test_single_row_edge_case(self):
        df = pd.DataFrame({"val": [42.5], "name": ["solo"]})
        result = compute_eda(df)
        ov = result["overview"]
        assert ov["row_count"] == 1
        assert ov["column_count"] == 2
        assert ov["duplicate_rows"] == 0
        assert ov["quality_score"] == 100.0
        cols = {c["name"]: c for c in result["columns"]}
        assert cols["val"]["mean"] == 42.5
        assert cols["val"]["median"] == 42.5
        assert cols["val"]["std"] is None  # NaN for single row -> safe_json_value None
        assert cols["val"]["skewness"] == 0
        assert result["correlation"]["top_pairs"] == []


# ---------------------------------------------------------------------------
# Chart builder (build_chart_data)
# ---------------------------------------------------------------------------


class TestBuildChartData:
    @pytest.fixture()
    def sample_df(self) -> pd.DataFrame:
        return pd.DataFrame(
            {
                "x": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
                "y": [10, 20, 30, 40, 50, 60, 70, 80, 90, 100],
                "cat": ["A", "A", "B", "B", "B", "C", "C", "A", "C", "B"],
            }
        )

    def test_histogram(self, sample_df):
        out = build_chart_data(sample_df, "histogram", "x")
        assert out["chart_type"] == "histogram"
        assert out["stats"]["mean"] == pytest.approx(5.5, abs=1e-4)
        assert out["stats"]["median"] == pytest.approx(5.5, abs=1e-4)
        assert out["stats"]["std"] > 0
        assert sum(b["value"] for b in out["data"]) == len(sample_df)

    def test_bar_count_and_aggregations(self, sample_df):
        # Count (no y_col)
        out_count_only = build_chart_data(sample_df, "bar", "cat")
        assert out_count_only["chart_type"] == "bar"
        by_lbl = {d["label"]: d["value"] for d in out_count_only["data"]}
        assert by_lbl == {"B": 4, "A": 3, "C": 3}

        # Explicit agg=count, mean, sum, median
        out_count = build_chart_data(sample_df, "bar", "cat", "y", agg="count")
        assert {d["label"]: d["value"] for d in out_count["data"]} == {"B": 4, "A": 3, "C": 3}

        out_mean = build_chart_data(sample_df, "bar", "cat", "y", agg="mean")
        mean_map = {d["label"]: d["value"] for d in out_mean["data"]}
        assert mean_map["A"] == pytest.approx((10 + 20 + 80) / 3, abs=1e-4)

        out_sum = build_chart_data(sample_df, "bar", "cat", "y", agg="sum")
        sum_map = {d["label"]: d["value"] for d in out_sum["data"]}
        assert sum_map["A"] == 110.0

        out_median = build_chart_data(sample_df, "bar", "cat", "y", agg="median")
        med_map = {d["label"]: d["value"] for d in out_median["data"]}
        assert med_map["A"] == 20.0

    def test_scatter_with_ols_trendline(self, sample_df):
        out = build_chart_data(sample_df, "scatter", "x", "y")
        assert out["chart_type"] == "scatter"
        assert len(out["data"]) == 10
        trend = out["trend"]
        assert trend is not None
        assert trend["slope"] == pytest.approx(10.0, abs=1e-3)
        assert trend["intercept"] == pytest.approx(0.0, abs=1e-3)
        assert trend["r"] == pytest.approx(1.0, abs=1e-3)
        assert trend["r2"] == pytest.approx(1.0, abs=1e-3)
        assert len(trend["line"]) == 2

    @pytest.mark.parametrize("chart_type", ["line", "area"])
    def test_line_and_area_trend_and_moving_average(self, sample_df, chart_type):
        out = build_chart_data(sample_df, chart_type, "x", "y", agg="mean")
        assert out["chart_type"] == chart_type
        assert len(out["data"]) == 10
        assert all("ma" in pt and pt["ma"] is not None for pt in out["data"])
        # First point 3-pt MA over [10, 20] -> 15.0
        assert out["data"][0]["ma"] == pytest.approx(15.0, abs=1e-2)
        # Middle point 3-pt MA over [40, 50, 60] -> 50.0
        assert out["data"][4]["ma"] == pytest.approx(50.0, abs=1e-2)
        assert out["trend"] is not None
        assert out["trend"]["direction"] == "up"
        assert out["trend"]["pct_change"] == pytest.approx(900.0, abs=0.5)

    def test_line_bins_large_cardinality_x(self):
        df = pd.DataFrame({"x": np.arange(1, 61, dtype=float), "y": np.arange(60, 0, -1, dtype=float)})
        out = build_chart_data(df, "line", "x", "y", agg="mean")
        assert len(out["data"]) <= 16
        assert out["trend"]["direction"] == "down"

    def test_pie_percentages_sum_approx_100(self, sample_df):
        out = build_chart_data(sample_df, "pie", "cat")
        assert out["chart_type"] == "pie"
        total_pct = sum(item["pct"] for item in out["data"])
        assert total_pct == pytest.approx(100.0, abs=0.5)

    def test_invalid_chart_type_and_missing_column_raise_value_error(self, sample_df):
        with pytest.raises(ValueError, match="not found"):
            build_chart_data(sample_df, "histogram", "does_not_exist")
        with pytest.raises(ValueError, match="not found"):
            build_chart_data(sample_df, "bar", "cat", "missing_y")
        with pytest.raises(ValueError, match="requires both X and Y"):
            build_chart_data(sample_df, "scatter", "x")
        with pytest.raises(ValueError, match="Unsupported chart type"):
            build_chart_data(sample_df, "radar", "x")


# ---------------------------------------------------------------------------
# Preprocessing (run_preprocessing)
# ---------------------------------------------------------------------------


class TestRunPreprocessing:
    def _assert_summary_matches(self, before_df: pd.DataFrame, after_df: pd.DataFrame, summary: dict):
        assert summary["before"]["rows"] == len(before_df)
        assert summary["before"]["columns"] == len(before_df.columns)
        assert summary["before"]["missing_cells"] == int(before_df.isna().sum().sum())
        assert summary["before"]["duplicate_rows"] == int(before_df.duplicated().sum())
        assert summary["after"]["rows"] == len(after_df)
        assert summary["after"]["columns"] == len(after_df.columns)
        assert summary["after"]["missing_cells"] == int(after_df.isna().sum().sum())
        assert summary["after"]["duplicate_rows"] == int(after_df.duplicated().sum())
        assert isinstance(summary["actions"], list) and len(summary["actions"]) >= 1

    def test_drop_high_missing_columns_and_duplicates(self):
        df = pd.DataFrame(
            {
                "keep_num": [1.0, 2.0, 3.0, 4.0, 1.0],
                "drop_me": [np.nan, np.nan, np.nan, np.nan, 5.0],  # 80% missing
                "cat": ["A", "B", "C", "D", "A"],
            }
        )
        out, summary = run_preprocessing(
            df,
            {"drop_high_missing_threshold": 0.7, "drop_duplicates": True, "handle_outliers": "none"},
        )
        assert "drop_me" not in out.columns
        assert len(out) == 4
        assert int(out.duplicated().sum()) == 0
        self._assert_summary_matches(df, out, summary)

    @pytest.mark.parametrize(
        "strategy,expected_val",
        [("median", 20.0), ("mean", 20.0), ("zero", 0.0)],
    )
    def test_numeric_missing_imputation_strategies(self, strategy, expected_val):
        df = pd.DataFrame({"num": [10.0, 20.0, 30.0, np.nan]})
        out, summary = run_preprocessing(
            df,
            {
                "drop_duplicates": False,
                "missing_numeric_strategy": strategy,
                "handle_outliers": "none",
            },
        )
        assert int(out["num"].isna().sum()) == 0
        assert out.loc[3, "num"] == pytest.approx(expected_val, abs=1e-4)
        self._assert_summary_matches(df, out, summary)

    def test_numeric_missing_drop_rows(self):
        df = pd.DataFrame({"num": [10.0, np.nan, 30.0, 40.0]})
        out, summary = run_preprocessing(
            df,
            {
                "drop_duplicates": False,
                "missing_numeric_strategy": "drop_rows",
                "handle_outliers": "none",
            },
        )
        assert len(out) == 3
        assert int(out.isna().sum().sum()) == 0
        self._assert_summary_matches(df, out, summary)

    @pytest.mark.parametrize("strategy,expected_val", [("mode", "North"), ("unknown", "Unknown")])
    def test_categorical_missing_imputation_strategies(self, strategy, expected_val):
        df = pd.DataFrame({"region": ["North", "North", "South", np.nan]})
        out, summary = run_preprocessing(
            df,
            {
                "drop_duplicates": False,
                "missing_categorical_strategy": strategy,
                "handle_outliers": "none",
            },
        )
        assert int(out["region"].isna().sum()) == 0
        assert out.loc[3, "region"] == expected_val
        self._assert_summary_matches(df, out, summary)

    def test_categorical_missing_drop_rows(self):
        df = pd.DataFrame({"region": ["North", np.nan, "South", "East"]})
        out, summary = run_preprocessing(
            df,
            {
                "drop_duplicates": False,
                "missing_categorical_strategy": "drop_rows",
                "handle_outliers": "none",
            },
        )
        assert len(out) == 3
        assert int(out.isna().sum().sum()) == 0
        self._assert_summary_matches(df, out, summary)

    def test_outlier_clip_iqr_and_remove_iqr(self):
        df = pd.DataFrame({"v": [10.0, 11.0, 12.0, 12.5, 13.0, 13.5, 14.0, 100.0]})

        clipped, clip_summary = run_preprocessing(
            df,
            {"drop_duplicates": False, "handle_outliers": "clip_iqr"},
        )
        assert len(clipped) == len(df)
        assert clipped["v"].max() < 100.0
        self._assert_summary_matches(df, clipped, clip_summary)

        removed, rem_summary = run_preprocessing(
            df,
            {"drop_duplicates": False, "handle_outliers": "remove_iqr"},
        )
        assert len(removed) == len(df) - 1
        assert removed["v"].max() < 100.0
        self._assert_summary_matches(df, removed, rem_summary)

    def test_encoding_label_and_onehot(self):
        df = pd.DataFrame({"num": [1, 2, 3, 4], "color": ["red", "blue", "green", "red"]})

        labeled, lbl_summary = run_preprocessing(
            df,
            {"drop_duplicates": False, "handle_outliers": "none", "encode_categoricals": "label"},
        )
        assert pd.api.types.is_numeric_dtype(labeled["color"])
        assert set(labeled["color"].unique()) == {0, 1, 2}
        self._assert_summary_matches(df, labeled, lbl_summary)

        onehot, ohe_summary = run_preprocessing(
            df,
            {"drop_duplicates": False, "handle_outliers": "none", "encode_categoricals": "onehot"},
        )
        assert "color" not in onehot.columns
        assert {"color_blue", "color_green", "color_red"}.issubset(onehot.columns)
        self._assert_summary_matches(df, onehot, ohe_summary)

    def test_scaling_standard_and_minmax(self):
        df = pd.DataFrame({"score": [10.0, 20.0, 30.0, 40.0, 50.0]})

        std_df, std_summary = run_preprocessing(
            df,
            {"drop_duplicates": False, "handle_outliers": "none", "scale_numerics": "standard"},
        )
        assert std_df["score"].mean() == pytest.approx(0.0, abs=1e-3)
        self._assert_summary_matches(df, std_df, std_summary)

        mm_df, mm_summary = run_preprocessing(
            df,
            {"drop_duplicates": False, "handle_outliers": "none", "scale_numerics": "minmax"},
        )
        assert mm_df["score"].min() == pytest.approx(0.0, abs=1e-4)
        assert mm_df["score"].max() == pytest.approx(1.0, abs=1e-4)
        self._assert_summary_matches(df, mm_df, mm_summary)
