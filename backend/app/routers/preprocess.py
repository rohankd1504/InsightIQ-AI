import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth import get_optional_user
from app.authz import get_authorized_dataset
from app.config import settings
from app.database import get_db
from app.models import Dataset, PreprocessingRun, User
from app.schemas import PreprocessRequest
from app.services.data_loader import extract_columns_meta, load_dataframe, save_dataframe
from app.services.preprocess_service import run_preprocessing

router = APIRouter(prefix="/api/preprocess", tags=["preprocess"])


@router.post("/{dataset_id}")
def preprocess_dataset(
    dataset_id: str,
    payload: PreprocessRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    ds = get_authorized_dataset(dataset_id, db, current_user, require_write=False)
    if not (payload.save_as_new or ds.is_sample):
        ds = get_authorized_dataset(dataset_id, db, current_user, require_write=True)

    try:
        df = load_dataframe(ds.file_path)
        cleaned_df, summary = run_preprocessing(df, payload.model_dump())
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Preprocessing failed: {exc}")

    if payload.save_as_new or ds.is_sample:
        new_id = str(uuid.uuid4())
        new_path = settings.storage_path / "datasets" / f"{new_id}.csv"
        save_dataframe(cleaned_df, str(new_path))
        base_name = ds.name.replace(" (Cleaned)", "").strip()
        new_name = (payload.new_name or f"{base_name} (Cleaned)").strip()
        out_ds = Dataset(
            id=new_id,
            owner_id=current_user.id if current_user else ds.owner_id,
            name=new_name,
            original_filename=f"{Path(ds.original_filename).stem}_cleaned.csv",
            file_path=str(new_path),
            file_format="csv",
            row_count=int(len(cleaned_df)),
            column_count=int(len(cleaned_df.columns)),
            file_size_bytes=new_path.stat().st_size,
            is_sample=False,
            is_cleaned=True,
            parent_dataset_id=ds.id,
            columns_meta=extract_columns_meta(cleaned_df),
        )
        db.add(out_ds)
        db.commit()
        db.refresh(out_ds)
        output_dataset_id = out_ds.id
        output_dataset_name = out_ds.name
    else:
        save_dataframe(cleaned_df, ds.file_path)
        ds.row_count = int(len(cleaned_df))
        ds.column_count = int(len(cleaned_df.columns))
        ds.file_size_bytes = Path(ds.file_path).stat().st_size
        ds.is_cleaned = True
        ds.columns_meta = extract_columns_meta(cleaned_df)
        db.commit()
        output_dataset_id = ds.id
        output_dataset_name = ds.name

    run = PreprocessingRun(
        dataset_id=ds.id,
        output_dataset_id=output_dataset_id,
        config=payload.model_dump(),
        summary=summary,
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    return {
        "run_id": run.id,
        "output_dataset_id": output_dataset_id,
        "output_dataset_name": output_dataset_name,
        "summary": summary,
    }


@router.get("/{dataset_id}/history")
def preprocessing_history(
    dataset_id: str,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    ds = get_authorized_dataset(dataset_id, db, current_user)
    runs = (
        db.query(PreprocessingRun)
        .filter(PreprocessingRun.dataset_id == ds.id)
        .order_by(PreprocessingRun.created_at.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "output_dataset_id": r.output_dataset_id,
            "config": r.config,
            "summary": r.summary,
            "created_at": r.created_at,
        }
        for r in runs
    ]
