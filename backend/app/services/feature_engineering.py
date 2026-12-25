from typing import Dict, List
import pandas as pd


def detect_date_columns(df: pd.DataFrame, columns: List[str]) -> List[str]:
    """Identify date/datetime columns so calendar features are extracted instead of one-hot encoding."""
    date_cols: List[str] = []
    for col in columns:
        s = df[col]
        if pd.api.types.is_datetime64_any_dtype(s):
            date_cols.append(col)
            continue
        if pd.api.types.is_numeric_dtype(s) or pd.api.types.is_bool_dtype(s):
            continue
        non_null = s.dropna()
        if non_null.empty:
            continue
        name_lower = str(col).lower()
        sample = non_null.head(30)
        looks_named_date = any(tok in name_lower for tok in ("date", "timestamp", "datetime", "_at"))
        try:
            parsed = pd.to_datetime(sample, errors="coerce", format="mixed")
            parse_ratio = float(parsed.notna().mean())
            if parse_ratio >= 0.8 and (looks_named_date or parse_ratio >= 0.95):
                date_cols.append(col)
        except Exception:
            continue
    return date_cols


def detect_id_columns(df: pd.DataFrame, columns: List[str], date_cols: List[str]) -> List[Dict[str, str]]:
    """Detect unique identifiers (e.g., order_id, uuid) so they are excluded from ML & SHAP."""
    excluded: List[Dict[str, str]] = []
    n_rows = max(len(df), 1)
    for col in columns:
        if col in date_cols:
            continue
        name_lower = str(col).strip().lower()
        nunique = int(df[col].nunique(dropna=True))
        unique_ratio = nunique / n_rows

        is_id_name = (
            name_lower == "id"
            or name_lower.endswith("_id")
            or name_lower.startswith("id_")
            or "uuid" in name_lower
            or "guid" in name_lower
        )
        is_high_card_string = (
            not pd.api.types.is_numeric_dtype(df[col])
            and n_rows >= 20
            and unique_ratio >= 0.95
        )
        if is_id_name or is_high_card_string:
            reason = "Unique identifier column" if is_id_name else f"High-cardinality text ({nunique}/{len(df)} unique)"
            excluded.append({"column": str(col), "reason": reason})
    return excluded


def engineer_features(df: pd.DataFrame, feature_columns: List[str], date_cols: List[str]) -> pd.DataFrame:
    """Apply identical deterministic feature engineering for both training and What-If inference."""
    out = df[feature_columns].copy()
    for col in date_cols:
        if col not in out.columns:
            continue
        parsed = pd.to_datetime(out[col], errors="coerce", format="mixed")
        out[f"{col}_year"] = parsed.dt.year
        out[f"{col}_month"] = parsed.dt.month
        out[f"{col}_day"] = parsed.dt.day
        out[f"{col}_weekday"] = parsed.dt.weekday
        out[f"{col}_is_weekend"] = (parsed.dt.weekday >= 5).astype(float)
        out = out.drop(columns=[col])
    return out
