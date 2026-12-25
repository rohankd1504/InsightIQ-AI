from pathlib import Path
from typing import Any, Dict, List
import numpy as np
import pandas as pd

from app.config import settings

UPLOAD_CHUNK_SIZE = 1024 * 1024  # 1 MiB


class UploadTooLargeError(Exception):
    """Raised when an uploaded file exceeds the configured maximum byte size."""


def safe_dataset_path(file_path: str) -> Path:
    """Resolve file_path and ensure it stays strictly within settings.storage_path."""
    if not file_path or not isinstance(file_path, str):
        raise ValueError("Invalid dataset file path.")
    base = settings.storage_path.resolve()
    candidate = Path(file_path).resolve()
    try:
        candidate.relative_to(base)
    except ValueError as exc:
        raise ValueError("Invalid dataset file path.") from exc
    if candidate == base:
        raise ValueError("Invalid dataset file path.")
    return candidate


def save_upload_safely(upload_file, dest_path: Path, max_bytes: int) -> int:
    """Stream an upload to dest_path in 1MB chunks, enforcing max_bytes and cleaning up on failure."""
    dest = Path(dest_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    stream = upload_file.file if hasattr(upload_file, "file") else upload_file
    total = 0
    try:
        with open(dest, "wb") as out:
            while True:
                chunk = stream.read(UPLOAD_CHUNK_SIZE)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    out.close()
                    dest.unlink(missing_ok=True)
                    raise UploadTooLargeError(
                        f"Uploaded file exceeds maximum allowed size of {max_bytes} bytes."
                    )
                out.write(chunk)
    except Exception:
        dest.unlink(missing_ok=True)
        raise
    return total


def validate_dataframe_limits(
    df: pd.DataFrame,
    max_rows: int = 200_000,
    max_cols: int = 500,
) -> None:
    """Raise ValueError with a clear message if the DataFrame exceeds row or column limits."""
    if len(df) > max_rows:
        raise ValueError(
            f"Dataset has {len(df):,} rows, which exceeds the maximum allowed limit of {max_rows:,} rows."
        )
    if len(df.columns) > max_cols:
        raise ValueError(
            f"Dataset has {len(df.columns):,} columns, which exceeds the maximum allowed limit of {max_cols:,} columns."
        )


def load_dataframe(file_path: str) -> pd.DataFrame:
    path = safe_dataset_path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Dataset file not found: {file_path}")
    ext = path.suffix.lower()
    if ext == ".csv":
        try:
            return pd.read_csv(path)
        except UnicodeDecodeError:
            return pd.read_csv(path, encoding="latin-1")
    elif ext in (".xlsx", ".xls"):
        return pd.read_excel(path)
    elif ext == ".json":
        return pd.read_json(path)
    elif ext == ".tsv":
        return pd.read_csv(path, sep="\t")
    raise ValueError(f"Unsupported file format: {ext}")


def save_dataframe(df: pd.DataFrame, file_path: str) -> None:
    path = Path(file_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    ext = path.suffix.lower()
    if ext == ".csv":
        df.to_csv(path, index=False)
    elif ext in (".xlsx", ".xls"):
        df.to_excel(path, index=False)
    elif ext == ".json":
        df.to_json(path, orient="records", indent=2)
    else:
        df.to_csv(path, index=False)


def infer_column_type(series: pd.Series) -> str:
    if pd.api.types.is_bool_dtype(series):
        return "boolean"
    if pd.api.types.is_numeric_dtype(series):
        nunique = series.nunique(dropna=True)
        if nunique <= 2 and len(series.dropna()) > 0:
            return "binary"
        return "numeric"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "datetime"
    # Check if string looks like datetime
    non_null = series.dropna()
    if len(non_null) > 0 and non_null.dtype == "object":
        sample = non_null.head(20)
        try:
            parsed = pd.to_datetime(sample, errors="coerce", format="mixed")
            if parsed.notna().mean() > 0.8:
                return "datetime"
        except Exception:
            pass
    nunique = series.nunique(dropna=True)
    if nunique <= 25 or (len(series) > 0 and nunique / max(len(series), 1) < 0.15):
        return "categorical"
    return "text"


def extract_columns_meta(df: pd.DataFrame) -> List[Dict[str, Any]]:
    meta = []
    total = max(len(df), 1)
    for col in df.columns:
        s = df[col]
        missing = int(s.isna().sum())
        meta.append(
            {
                "name": str(col),
                "dtype": str(s.dtype),
                "inferred_type": infer_column_type(s),
                "missing_count": missing,
                "missing_pct": round(missing / total * 100, 2),
                "unique_count": int(s.nunique(dropna=True)),
            }
        )
    return meta


def safe_json_value(val: Any) -> Any:
    if val is None:
        return None
    if isinstance(val, (float, np.floating)):
        if np.isnan(val) or np.isinf(val):
            return None
        return round(float(val), 6)
    if isinstance(val, (int, np.integer)):
        return int(val)
    if isinstance(val, (bool, np.bool_)):
        return bool(val)
    if pd.isna(val):
        return None
    return str(val)


def dataframe_preview(df: pd.DataFrame, limit: int = 50, offset: int = 0) -> List[Dict[str, Any]]:
    sliced = df.iloc[offset : offset + limit]
    rows = []
    for _, row in sliced.iterrows():
        rows.append({str(k): safe_json_value(v) for k, v in row.items()})
    return rows
