from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Dataset, MLModelRun, User


def get_authorized_dataset(
    dataset_id: str,
    db: Session,
    current_user: Optional[User],
    require_write: bool = False,
) -> Dataset:
    """Fetch a dataset and enforce tenant/ownership authorization.

    - Missing dataset -> 404
    - Sample dataset -> public read; write/delete denied with 403
    - Owned dataset -> only the owning user may access; others get 404 to prevent ID enumeration
    - Legacy unowned non-sample dataset -> allowed in dev; blocked in production
      (401 when unauthenticated on write, 404 otherwise)
    """
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dataset not found.",
        )

    if ds.is_sample:
        if require_write:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Sample datasets cannot be modified or deleted.",
            )
        return ds

    if ds.owner_id is not None:
        if current_user is None or current_user.id != ds.owner_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Dataset not found.",
            )
        return ds

    # Legacy unowned non-sample dataset (owner_id is None)
    if settings.is_production:
        if require_write and current_user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required.",
            )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dataset not found.",
        )

    return ds


def get_authorized_ml_run(
    run_id: str,
    db: Session,
    current_user: Optional[User],
    require_write: bool = False,
) -> MLModelRun:
    """Fetch an MLModelRun and authorize access via its parent Dataset."""
    run = db.query(MLModelRun).filter(MLModelRun.id == run_id).first()
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ML run not found.",
        )

    get_authorized_dataset(
        run.dataset_id,
        db,
        current_user,
        require_write=require_write,
    )
    return run
