import re
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd
from sklearn.preprocessing import LabelEncoder, MinMaxScaler, StandardScaler

_EXACT_ID_NAMES = frozenset({"id", "uuid", "guid", "rowid", "index", "unnamed: 0"})
_CAMEL_ID_RE = re.compile(r"(Id|ID|Uuid|UUID|Guid|GUID)$")


def _is_id_column(col_name: str) -> bool:
    """Detect probable identifier columns by naming convention so scaling/clipping skip them."""
    raw = str(col_name).strip()
    norm = raw.lower()
    if norm in _EXACT_ID_NAMES:
        return True
    if norm.endswith(("_id", "-id", " id", "_uuid", "-uuid", " uuid", "_guid", "-guid", " guid")):
        return True
    if norm.startswith(("id_", "uuid_", "guid_")):
        return True
    if len(raw) > 2 and _CAMEL_ID_RE.search(raw):
        return True
    return False


def run_preprocessing(df: pd.DataFrame, config: Dict[str, Any]) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    result = df.copy()
    before_rows, before_cols = result.shape
    before_missing = int(result.isna().sum().sum())
    before_duplicates = int(result.duplicated().sum())
    actions: List[str] = []

    # 1. Drop high-missing columns
    threshold = float(config.get("drop_high_missing_threshold", 0.7))
    miss_frac = result.isna().mean()
    dropped_cols = miss_frac[miss_frac >= threshold].index.tolist()
    if dropped_cols:
        result = result.drop(columns=dropped_cols)
        actions.append(f"Dropped {len(dropped_cols)} column(s) with ≥{int(threshold*100)}% missing values: {', '.join(dropped_cols)}")

    # 2. Drop duplicate rows
    removed_dupes = 0
    if config.get("drop_duplicates", True):
        removed_dupes = int(result.duplicated().sum())
        if removed_dupes > 0:
            result = result.drop_duplicates().reset_index(drop=True)
            actions.append(f"Removed {removed_dupes} duplicate row(s)")

    # 3. Handle missing values
    num_strategy = config.get("missing_numeric_strategy", "median")
    cat_strategy = config.get("missing_categorical_strategy", "mode")

    numeric_cols = result.select_dtypes(include=[np.number]).columns.tolist()
    cat_cols = [c for c in result.columns if c not in numeric_cols]

    imputed_count = 0
    rows_dropped_na = 0
    global_ml_ops: List[str] = []
    skipped_id_cols: List[str] = []
    for col in numeric_cols:
        na_n = int(result[col].isna().sum())
        if na_n == 0:
            continue
        if num_strategy == "median":
            result[col] = result[col].fillna(result[col].median())
            imputed_count += na_n
        elif num_strategy == "mean":
            result[col] = result[col].fillna(result[col].mean())
            imputed_count += na_n
        elif num_strategy == "zero":
            result[col] = result[col].fillna(0)
            imputed_count += na_n
        elif num_strategy == "drop_rows":
            before = len(result)
            result = result.dropna(subset=[col])
            rows_dropped_na += before - len(result)

    for col in cat_cols:
        na_n = int(result[col].isna().sum())
        if na_n == 0:
            continue
        if cat_strategy == "mode":
            mode_vals = result[col].mode(dropna=True)
            fill_val = mode_vals.iloc[0] if len(mode_vals) > 0 else "Unknown"
            result[col] = result[col].fillna(fill_val)
            imputed_count += na_n
        elif cat_strategy == "unknown":
            result[col] = result[col].fillna("Unknown")
            imputed_count += na_n
        elif cat_strategy == "drop_rows":
            before = len(result)
            result = result.dropna(subset=[col])
            rows_dropped_na += before - len(result)

    if imputed_count > 0:
        actions.append(f"Imputed {imputed_count} missing cell(s) (numeric={num_strategy}, categorical={cat_strategy})")
        global_ml_ops.append("imputation")
    if rows_dropped_na > 0:
        actions.append(f"Dropped {rows_dropped_na} row(s) containing missing values")

    # 4. Outlier handling (IQR)
    outlier_mode = config.get("handle_outliers", "clip_iqr")
    outliers_affected = 0
    if outlier_mode in ("clip_iqr", "remove_iqr"):
        numeric_cols = result.select_dtypes(include=[np.number]).columns.tolist()
        for col in numeric_cols:
            if _is_id_column(col):
                if col not in skipped_id_cols:
                    skipped_id_cols.append(col)
                continue
            if result[col].nunique() <= 2:
                continue
            q1 = result[col].quantile(0.25)
            q3 = result[col].quantile(0.75)
            iqr = q3 - q1
            if iqr == 0:
                continue
            low = q1 - 1.5 * iqr
            high = q3 + 1.5 * iqr
            mask = (result[col] < low) | (result[col] > high)
            cnt = int(mask.sum())
            if cnt == 0:
                continue
            if outlier_mode == "clip_iqr":
                result[col] = result[col].clip(lower=low, upper=high)
                outliers_affected += cnt
            elif outlier_mode == "remove_iqr":
                result = result[~mask]
                outliers_affected += cnt
        if outliers_affected > 0:
            verb = "Clipped" if outlier_mode == "clip_iqr" else "Removed"
            actions.append(f"{verb} {outliers_affected} outlier value(s)/row(s) using 1.5×IQR rule")
            global_ml_ops.append("IQR outlier handling")

    # 5. Optional categorical encoding
    encode_mode = config.get("encode_categoricals", "none")
    cat_cols = [c for c in result.columns if not pd.api.types.is_numeric_dtype(result[c])]
    if encode_mode == "label" and cat_cols:
        for col in cat_cols:
            le = LabelEncoder()
            result[col] = le.fit_transform(result[col].astype(str))
        actions.append(f"Label-encoded {len(cat_cols)} categorical column(s)")
        global_ml_ops.append("encoding")
    elif encode_mode == "onehot" and cat_cols:
        low_card = [c for c in cat_cols if result[c].nunique() <= 15]
        if low_card:
            result = pd.get_dummies(result, columns=low_card, drop_first=False, dtype=int)
            actions.append(f"One-hot encoded {len(low_card)} categorical column(s)")
            global_ml_ops.append("encoding")

    # 6. Optional numeric scaling
    scale_mode = config.get("scale_numerics", "none")
    if scale_mode in ("standard", "minmax"):
        num_cols = []
        for c in result.select_dtypes(include=[np.number]).columns:
            if _is_id_column(c):
                if c not in skipped_id_cols:
                    skipped_id_cols.append(c)
                continue
            if result[c].nunique() > 2:
                num_cols.append(c)
        if num_cols:
            scaler = StandardScaler() if scale_mode == "standard" else MinMaxScaler()
            result[num_cols] = np.round(scaler.fit_transform(result[num_cols]), 4)
            actions.append(f"Applied {scale_mode} scaling to {len(num_cols)} numeric column(s)")
            global_ml_ops.append("scaling")

    if skipped_id_cols:
        actions.append(
            f"Skipped probable ID column(s) during outlier/scaling steps to preserve identifiers: {', '.join(skipped_id_cols)}"
        )

    result = result.reset_index(drop=True)
    after_rows, after_cols = result.shape
    after_missing = int(result.isna().sum().sum())
    after_duplicates = int(result.duplicated().sum())

    if not actions:
        actions.append("No modifications were necessary — dataset already satisfied the selected rules.")

    leakage_warning: Optional[str] = None
    if global_ml_ops:
        ops_label = ", ".join(global_ml_ops)
        leakage_warning = (
            f"Global {ops_label} was applied to the entire dataset before train/test splitting, "
            "which can leak test-set statistics into ML evaluation. "
            "For leakage-free modeling, train directly on the raw dataset in ML Studio, "
            "which fits preprocessing post-split."
        )

    summary = {
        "before": {
            "rows": before_rows,
            "columns": before_cols,
            "missing_cells": before_missing,
            "duplicate_rows": before_duplicates,
        },
        "after": {
            "rows": after_rows,
            "columns": after_cols,
            "missing_cells": after_missing,
            "duplicate_rows": after_duplicates,
        },
        "actions": actions,
        "leakage_warning": leakage_warning,
    }
    return result, summary
