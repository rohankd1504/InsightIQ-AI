from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth import get_optional_user
from app.authz import get_authorized_dataset
from app.database import get_db
from app.models import User
from app.services.data_loader import load_dataframe
from app.services.eda_service import build_chart_data, get_cached_eda

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/{dataset_id}/eda")
def get_eda(
    dataset_id: str,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    ds = get_authorized_dataset(dataset_id, db, current_user)
    try:
        return get_cached_eda(ds.id, ds.file_path, load_dataframe)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to compute EDA: {exc}")


@router.get("/{dataset_id}/chart")
def get_chart(
    dataset_id: str,
    chart_type: str = Query(..., pattern="^(histogram|bar|scatter|line|area|pie)$"),
    x_col: str = Query(...),
    y_col: Optional[str] = Query(default=None),
    agg: str = Query(default="mean", pattern="^(mean|sum|median|count)$"),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    ds = get_authorized_dataset(dataset_id, db, current_user)
    try:
        df = load_dataframe(ds.file_path)
        return build_chart_data(df, chart_type=chart_type, x_col=x_col, y_col=y_col, agg=agg)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
