import uuid
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.auth import get_optional_user
from app.authz import get_authorized_dataset
from app.config import settings
from app.database import get_db
from app.models import Dataset, User
from app.schemas import DatasetOut
from app.services.data_loader import (
    UploadTooLargeError,
    dataframe_preview,
    extract_columns_meta,
    load_dataframe,
    save_upload_safely,
    validate_dataframe_limits,
)
from app.services.sample_generator import ensure_sample_datasets

router = APIRouter(prefix="/api/datasets", tags=["datasets"])

ALLOWED_EXTS = {".csv", ".xlsx", ".xls", ".json", ".tsv"}
UPLOAD_CHUNK_SIZE = 1024 * 1024  # 1 MiB


@router.get("", response_model=List[DatasetOut])
def list_datasets(
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    query = db.query(Dataset)
    if current_user:
        query = query.filter((Dataset.owner_id == current_user.id) | (Dataset.is_sample == True))  # noqa: E712
    elif settings.is_production:
        query = query.filter(Dataset.is_sample == True)  # noqa: E712
    else:
        query = query.filter((Dataset.owner_id == None) | (Dataset.is_sample == True))  # noqa: E711, E712
    return query.order_by(Dataset.created_at.desc()).all()


@router.get("/samples")
def list_samples():
    return ensure_sample_datasets()


@router.post("/samples/{sample_key}", response_model=DatasetOut)
def load_sample_dataset(
    sample_key: str,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    catalog = {s["key"]: s for s in ensure_sample_datasets()}
    if sample_key not in catalog:
        raise HTTPException(status_code=404, detail="Sample dataset not found.")
    item = catalog[sample_key]
    existing = (
        db.query(Dataset)
        .filter(Dataset.is_sample == True, Dataset.original_filename == item["filename"])  # noqa: E712
        .first()
    )
    if existing:
        return existing

    df = load_dataframe(item["path"])
    ds = Dataset(
        owner_id=current_user.id if current_user else None,
        name=item["name"],
        original_filename=item["filename"],
        file_path=item["path"],
        file_format="csv",
        row_count=int(len(df)),
        column_count=int(len(df.columns)),
        file_size_bytes=Path(item["path"]).stat().st_size,
        is_sample=True,
        is_cleaned=False,
        columns_meta=extract_columns_meta(df),
    )
    db.add(ds)
    db.commit()
    db.refresh(ds)
    return ds


@router.post("/upload", response_model=DatasetOut)
async def upload_dataset(
    file: UploadFile = File(...),
    name: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    if settings.is_production and current_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required to upload datasets.",
        )

    orig_name = file.filename or "dataset.csv"
    ext = Path(orig_name).suffix.lower()
    if ext not in ALLOWED_EXTS:
        raise HTTPException(status_code=400, detail=f"Unsupported file format '{ext}'. Allowed: CSV, XLSX, XLS, JSON, TSV.")

    max_upload_mb = int(getattr(settings, "MAX_UPLOAD_MB", 25))
    max_upload_bytes = max_upload_mb * 1024 * 1024
    max_rows = int(getattr(settings, "MAX_DATASET_ROWS", 250_000))
    max_cols = int(getattr(settings, "MAX_DATASET_COLS", 500))

    ds_id = str(uuid.uuid4())
    dest_path = settings.storage_path / "datasets" / f"{ds_id}{ext}"
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        save_upload_safely(file.file, dest_path, max_upload_bytes)
    except UploadTooLargeError:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {max_upload_mb} MB.",
        )
    except Exception as exc:
        dest_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"Failed to save uploaded file: {exc}")

    try:
        df = load_dataframe(str(dest_path))
    except Exception as exc:
        dest_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"Could not parse dataset file: {exc}")

    if df.empty or len(df.columns) == 0:
        dest_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Uploaded dataset is empty.")

    try:
        validate_dataframe_limits(df, max_rows=max_rows, max_cols=max_cols)
    except ValueError as exc:
        dest_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=str(exc))

    display_name = (name or Path(orig_name).stem).replace("_", " ").replace("-", " ").strip().title()
    ds = Dataset(
        id=ds_id,
        owner_id=current_user.id if current_user else None,
        name=display_name or orig_name,
        original_filename=orig_name,
        file_path=str(dest_path),
        file_format=ext.lstrip("."),
        row_count=int(len(df)),
        column_count=int(len(df.columns)),
        file_size_bytes=dest_path.stat().st_size,
        is_sample=False,
        is_cleaned=False,
        columns_meta=extract_columns_meta(df),
    )
    db.add(ds)
    db.commit()
    db.refresh(ds)
    return ds


@router.get("/{dataset_id}", response_model=DatasetOut)
def get_dataset(
    dataset_id: str,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    return get_authorized_dataset(dataset_id, db, current_user)


@router.get("/{dataset_id}/preview")
def preview_dataset(
    dataset_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    ds = get_authorized_dataset(dataset_id, db, current_user)
    df = load_dataframe(ds.file_path)
    return {
        "dataset_id": ds.id,
        "name": ds.name,
        "total_rows": int(len(df)),
        "columns": [str(c) for c in df.columns],
        "rows": dataframe_preview(df, limit=limit, offset=offset),
    }


@router.get("/{dataset_id}/download")
def download_dataset(
    dataset_id: str,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    ds = get_authorized_dataset(dataset_id, db, current_user)
    path = Path(ds.file_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Dataset file missing on disk.")
    return FileResponse(path=str(path), filename=ds.original_filename)


@router.delete("/{dataset_id}")
def delete_dataset(
    dataset_id: str,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    ds = get_authorized_dataset(dataset_id, db, current_user, require_write=True)
    if not ds.is_sample:
        Path(ds.file_path).unlink(missing_ok=True)
    db.delete(ds)
    db.commit()
    return {"deleted": True, "id": dataset_id}
