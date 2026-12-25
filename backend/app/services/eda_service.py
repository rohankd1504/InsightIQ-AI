from collections import OrderedDict
import os
import threading
from typing import Any, Callable, Dict, List, Tuple
import numpy as np
import pandas as pd
from app.services.data_loader import infer_column_type, safe_json_value

_EDA_CACHE_MAX_SIZE = 64
_EDA_CACHE: OrderedDict[Tuple[str, int, int], Dict[str, Any]] = OrderedDict()
_EDA_CACHE_LOCK = threading.Lock()


def invalidate_eda_cache(dataset_id: str) -> None:
    """Remove all cached EDA entries for the given dataset ID."""
    with _EDA_CACHE_LOCK:
        stale_keys = [key for key in _EDA_CACHE if key[0] == dataset_id]
        for key in stale_keys:
            del _EDA_CACHE[key]


def get_cached_eda(
    dataset_id: str,
    file_path: str,
    loader_fn: Callable[[str], pd.DataFrame],
) -> Dict[str, Any]:
    """Return cached EDA for an unchanged dataset file, or compute and cache it.

    Cache key is ``(dataset_id, st_mtime_ns, st_size)`` with a bounded LRU cap.
    """
    st = os.stat(file_path)
    cache_key = (dataset_id, st.st_mtime_ns, st.st_size)

    with _EDA_CACHE_LOCK:
        cached = _EDA_CACHE.get(cache_key)
        if cached is not None:
            _EDA_CACHE.move_to_end(cache_key)
            return cached

    df = loader_fn(file_path)
    result = compute_eda(df)

    with _EDA_CACHE_LOCK:
        _EDA_CACHE[cache_key] = result
        _EDA_CACHE.move_to_end(cache_key)
        while len(_EDA_CACHE) > _EDA_CACHE_MAX_SIZE:
            _EDA_CACHE.popitem(last=False)

    return result


def compute_eda(df: pd.DataFrame) -> Dict[str, Any]:
    rows, cols = df.shape
    duplicate_rows = int(df.duplicated().sum())
    total_cells = max(rows * cols, 1)
    total_missing = int(df.isna().sum().sum())
    missing_pct = round(total_missing / total_cells * 100, 2)
    memory_mb = round(df.memory_usage(deep=True).sum() / (1024 * 1024), 3)

    # Data quality score (0 - 100)
    dup_penalty = min(20, (duplicate_rows / max(rows, 1)) * 100)
    miss_penalty = min(50, missing_pct * 2.5)
    quality_score = round(max(0.0, 100.0 - dup_penalty - miss_penalty), 1)

    numeric_cols: List[str] = []
    categorical_cols: List[str] = []
    column_profiles: List[Dict[str, Any]] = []

    for col in df.columns:
        s = df[col]
        inferred = infer_column_type(s)
        missing = int(s.isna().sum())
        miss_pct = round(missing / max(rows, 1) * 100, 2)
        nunique = int(s.nunique(dropna=True))

        profile: Dict[str, Any] = {
            "name": str(col),
            "dtype": str(s.dtype),
            "inferred_type": inferred,
            "missing_count": missing,
            "missing_pct": miss_pct,
            "unique_count": nunique,
        }

        if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
            numeric_cols.append(str(col))
            clean = s.dropna()
            if len(clean) > 0:
                q1 = float(clean.quantile(0.25))
                q3 = float(clean.quantile(0.75))
                iqr = q3 - q1
                outliers = int(((clean < q1 - 1.5 * iqr) | (clean > q3 + 1.5 * iqr)).sum())
                profile.update({
                    "mean": safe_json_value(clean.mean()),
                    "median": safe_json_value(clean.median()),
                    "std": safe_json_value(clean.std()),
                    "min": safe_json_value(clean.min()),
                    "max": safe_json_value(clean.max()),
                    "q25": safe_json_value(q1),
                    "q75": safe_json_value(q3),
                    "skewness": safe_json_value(clean.skew()) if len(clean) > 2 else 0,
                    "outlier_count": outliers,
                })
                # Histogram (12 bins)
                counts, edges = np.histogram(clean, bins=min(12, max(4, nunique)))
                profile["histogram"] = [
                    {
                        "bin": f"{round(float(edges[i]), 1)}–{round(float(edges[i + 1]), 1)}",
                        "count": int(counts[i]),
                        "start": round(float(edges[i]), 4),
                        "end": round(float(edges[i + 1]), 4),
                    }
                    for i in range(len(counts))
                ]
        else:
            categorical_cols.append(str(col))
            vc = s.astype(str).replace("nan", "(Missing)").value_counts().head(10)
            profile["top_values"] = [
                {"label": str(k), "count": int(v), "pct": round(int(v) / max(rows, 1) * 100, 1)}
                for k, v in vc.items()
            ]

        column_profiles.append(profile)

    # Correlation matrix for numeric columns (limit to top 12)
    corr_cols = numeric_cols[:12]
    correlation = {"columns": [], "matrix": [], "top_pairs": []}
    if len(corr_cols) >= 2:
        corr_df = df[corr_cols].corr().fillna(0)
        correlation["columns"] = corr_cols
        correlation["matrix"] = [
            [round(float(corr_df.iloc[i, j]), 3) for j in range(len(corr_cols))]
            for i in range(len(corr_cols))
        ]
        pairs = []
        for i in range(len(corr_cols)):
            for j in range(i + 1, len(corr_cols)):
                val = float(corr_df.iloc[i, j])
                pairs.append({
                    "col_a": corr_cols[i],
                    "col_b": corr_cols[j],
                    "correlation": round(val, 3),
                    "strength": "Strong" if abs(val) >= 0.7 else "Moderate" if abs(val) >= 0.4 else "Weak",
                })
        pairs.sort(key=lambda x: abs(x["correlation"]), reverse=True)
        correlation["top_pairs"] = pairs[:8]

    # Automated plain-English insights
    insights: List[str] = []
    insights.append(f"Dataset contains {rows:,} rows and {cols} columns ({len(numeric_cols)} numeric, {len(categorical_cols)} categorical/text).")
    if total_missing == 0:
        insights.append("No missing values detected — your dataset is complete.")
    else:
        worst_miss = max(column_profiles, key=lambda c: c["missing_pct"])
        insights.append(
            f"{total_missing:,} missing cells ({missing_pct}% overall). Highest missingness is in '{worst_miss['name']}' ({worst_miss['missing_pct']}%)."
        )
    if duplicate_rows > 0:
        insights.append(f"Detected {duplicate_rows:,} duplicate rows that can be removed in the Preprocessing Studio.")
    if correlation["top_pairs"]:
        top = correlation["top_pairs"][0]
        direction = "positive" if top["correlation"] >= 0 else "negative"
        insights.append(
            f"Strongest linear relationship: '{top['col_a']}' and '{top['col_b']}' show a {top['strength'].lower()} {direction} correlation (r = {top['correlation']})."
        )
    high_outlier_cols = [c for c in column_profiles if c.get("outlier_count", 0) > max(5, rows * 0.03)]
    if high_outlier_cols:
        names = ", ".join(f"'{c['name']}'" for c in high_outlier_cols[:3])
        insights.append(f"Notable IQR outliers detected in {names}. Consider IQR clipping or removal before training linear models.")

    return {
        "overview": {
            "row_count": rows,
            "column_count": cols,
            "numeric_count": len(numeric_cols),
            "categorical_count": len(categorical_cols),
            "duplicate_rows": duplicate_rows,
            "total_missing": total_missing,
            "missing_pct": missing_pct,
            "memory_mb": memory_mb,
            "quality_score": quality_score,
        },
        "columns": column_profiles,
        "correlation": correlation,
        "insights": insights,
    }


def build_chart_data(
    df: pd.DataFrame,
    chart_type: str,
    x_col: str,
    y_col: str | None = None,
    agg: str = "mean",
    limit: int = 200,
) -> Dict[str, Any]:
    if x_col not in df.columns:
        raise ValueError(f"Column '{x_col}' not found")
    if y_col and y_col not in df.columns:
        raise ValueError(f"Column '{y_col}' not found")

    if chart_type == "histogram":
        s = pd.to_numeric(df[x_col], errors="coerce").dropna()
        if s.empty:
            return {"chart_type": "histogram", "data": [], "stats": None}
        counts, edges = np.histogram(s, bins=min(16, max(5, int(s.nunique()))))
        return {
            "chart_type": "histogram",
            "stats": {
                "mean": safe_json_value(s.mean()),
                "median": safe_json_value(s.median()),
                "std": safe_json_value(s.std()),
                "min": safe_json_value(s.min()),
                "max": safe_json_value(s.max()),
            },
            "data": [
                {
                    "label": f"{round(float(edges[i]), 1)}–{round(float(edges[i + 1]), 1)}",
                    "mid": round(float((edges[i] + edges[i + 1]) / 2), 2),
                    "value": int(counts[i]),
                }
                for i in range(len(counts))
            ],
        }

    if chart_type == "pie":
        vc = df[x_col].astype(str).replace("nan", "(Missing)").value_counts().head(8)
        total = int(vc.sum()) or 1
        return {
            "chart_type": "pie",
            "data": [
                {"label": str(k), "value": int(v), "pct": round(int(v) / total * 100, 1)}
                for k, v in vc.items()
            ],
        }

    if chart_type == "bar":
        if y_col and pd.api.types.is_numeric_dtype(df[y_col]):
            grouped = df.groupby(df[x_col].astype(str))[y_col]
            if agg == "sum":
                res = grouped.sum()
            elif agg == "median":
                res = grouped.median()
            elif agg == "count":
                res = grouped.count()
            else:
                res = grouped.mean()
            res = res.sort_values(ascending=False).head(15)
            return {
                "chart_type": "bar",
                "data": [{"label": str(k), "value": safe_json_value(v)} for k, v in res.items()],
            }
        vc = df[x_col].astype(str).value_counts().head(15)
        return {
            "chart_type": "bar",
            "data": [{"label": str(k), "value": int(v)} for k, v in vc.items()],
        }

    if chart_type == "scatter":
        if not y_col:
            raise ValueError("Scatter plot requires both X and Y columns")
        xs = pd.to_numeric(df[x_col], errors="coerce")
        ys = pd.to_numeric(df[y_col], errors="coerce")
        valid = pd.DataFrame({"x": xs, "y": ys}).dropna()
        if valid.empty:
            return {"chart_type": "scatter", "data": [], "trend": None}
        sample = valid.head(min(limit, 350))
        trend = None
        if len(valid) >= 3 and valid["x"].std() > 1e-9:
            slope, intercept = np.polyfit(valid["x"], valid["y"], 1)
            r = float(valid["x"].corr(valid["y"]))
            x_min = float(valid["x"].min())
            x_max = float(valid["x"].max())
            trend = {
                "slope": round(float(slope), 4),
                "intercept": round(float(intercept), 4),
                "r": round(r, 3),
                "r2": round(r * r, 3),
                "line": [
                    {"x": round(x_min, 3), "y": round(float(slope * x_min + intercept), 3)},
                    {"x": round(x_max, 3), "y": round(float(slope * x_max + intercept), 3)},
                ],
            }
        return {
            "chart_type": "scatter",
            "trend": trend,
            "data": [
                {"x": safe_json_value(row["x"]), "y": safe_json_value(row["y"])}
                for _, row in sample.iterrows()
            ],
        }

    if chart_type in ("line", "area"):
        if not y_col:
            raise ValueError(f"{chart_type.title()} chart requires both X and Y columns")
        ys = pd.to_numeric(df[y_col], errors="coerce")
        work = pd.DataFrame({"x_raw": df[x_col], "y": ys}).dropna()
        if work.empty:
            return {"chart_type": chart_type, "data": [], "trend": None}

        # Sort & bin/aggregate by X so trends are smooth and readable
        x_num = pd.to_numeric(work["x_raw"], errors="coerce")
        if x_num.notna().mean() > 0.9:
            work["x"] = x_num
            work = work.dropna(subset=["x"]).sort_values("x")
            if work["x"].nunique() > 24:
                work["bin"] = pd.qcut(work["x"], q=16, duplicates="drop")
                grp = work.groupby("bin", observed=True)["y"]
                vals = grp.sum() if agg == "sum" else grp.median() if agg == "median" else grp.count() if agg == "count" else grp.mean()
                data_points = [
                    {"label": f"{round(float(iv.left), 1)}–{round(float(iv.right), 1)}", "value": safe_json_value(v)}
                    for iv, v in vals.items()
                ]
            else:
                grp = work.groupby("x")["y"]
                vals = grp.sum() if agg == "sum" else grp.median() if agg == "median" else grp.count() if agg == "count" else grp.mean()
                data_points = [{"label": safe_json_value(k), "value": safe_json_value(v)} for k, v in vals.items()]
        else:
            grp = work.groupby(work["x_raw"].astype(str))["y"]
            vals = grp.sum() if agg == "sum" else grp.median() if agg == "median" else grp.count() if agg == "count" else grp.mean()
            vals = vals.sort_index().head(25)
            data_points = [{"label": str(k), "value": safe_json_value(v)} for k, v in vals.items()]

        # Compute simple moving direction (% change from first to last bucket)
        trend_info = None
        numeric_vals = [float(p["value"]) for p in data_points if p["value"] is not None]
        if len(numeric_vals) >= 2 and abs(numeric_vals[0]) > 1e-9:
            pct_chg = (numeric_vals[-1] - numeric_vals[0]) / abs(numeric_vals[0]) * 100
            trend_info = {
                "start": round(numeric_vals[0], 2),
                "end": round(numeric_vals[-1], 2),
                "pct_change": round(pct_chg, 1),
                "direction": "up" if pct_chg > 1 else "down" if pct_chg < -1 else "flat",
            }
        # Attach simple 3-point moving average for smooth overlay
        for i in range(len(data_points)):
            win = [float(data_points[j]["value"]) for j in range(max(0, i - 1), min(len(data_points), i + 2)) if data_points[j]["value"] is not None]
            data_points[i]["ma"] = round(sum(win) / len(win), 2) if win else None

        return {
            "chart_type": chart_type,
            "trend": trend_info,
            "data": data_points,
        }

    raise ValueError(f"Unsupported chart type: {chart_type}")
