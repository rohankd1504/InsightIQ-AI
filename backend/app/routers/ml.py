import uuid
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth import get_optional_user
from app.authz import get_authorized_dataset, get_authorized_ml_run
from app.database import get_db
from app.models import MLModelRun, User
from app.schemas import MLTrainRequest, PredictRequest
from app.services.data_loader import load_dataframe
from app.services.ml_service import train_and_compare
from app.services.model_security import validate_model_path
from app.services.shap_service import compute_global_shap, predict_and_explain_row

router = APIRouter(prefix="/api/ml", tags=["ml"])


def _serialize_run(r: MLModelRun) -> dict:
    return {
        "id": r.id,
        "dataset_id": r.dataset_id,
        "task_type": r.task_type,
        "target_column": r.target_column,
        "feature_columns": r.feature_columns,
        "best_model_name": r.best_model_name,
        "metrics_comparison": r.metrics_comparison,
        "best_metrics": r.best_metrics,
        "confusion_matrix": r.confusion_matrix,
        "roc_curve": r.roc_curve,
        "residuals": r.residuals,
        "cluster_summary": r.cluster_summary,
        "feature_importance": r.feature_importance,
        "meta": r.meta or {},
        "created_at": r.created_at,
    }


@router.post("/{dataset_id}/train")
def train_models(
    dataset_id: str,
    payload: MLTrainRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    ds = get_authorized_dataset(dataset_id, db, current_user)

    run_id = str(uuid.uuid4())
    try:
        df = load_dataframe(ds.file_path)
        result = train_and_compare(
            df=df,
            run_id=run_id,
            task_type=payload.task_type,
            target_column=payload.target_column,
            feature_columns=payload.feature_columns,
            test_size=payload.test_size,
            n_clusters=payload.n_clusters,
            random_state=payload.random_state,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Training error: {exc}")

    run = MLModelRun(
        id=run_id,
        dataset_id=ds.id,
        **result,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return _serialize_run(run)


@router.get("/{dataset_id}/runs")
def list_ml_runs(
    dataset_id: str,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    ds = get_authorized_dataset(dataset_id, db, current_user)
    runs = (
        db.query(MLModelRun)
        .filter(MLModelRun.dataset_id == ds.id)
        .order_by(MLModelRun.created_at.desc())
        .all()
    )
    return [_serialize_run(r) for r in runs]


@router.get("/runs/{run_id}/explain")
def explain_model(
    run_id: str,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    run = get_authorized_ml_run(run_id, db, current_user)
    if run.task_type == "clustering" or not run.model_path:
        raise HTTPException(status_code=400, detail="SHAP explanations are available for classification and regression models.")
    try:
        return compute_global_shap(run.model_path)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Explainability error: {exc}")


@router.post("/runs/{run_id}/predict")
def predict_single(
    run_id: str,
    payload: PredictRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    run = get_authorized_ml_run(run_id, db, current_user)
    if run.task_type == "clustering" or not run.model_path:
        raise HTTPException(status_code=400, detail="Predictions are available for classification and regression models.")
    try:
        return predict_and_explain_row(run.model_path, payload.input_data)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Prediction error: {exc}")


@router.delete("/runs/{run_id}")
def delete_ml_run(
    run_id: str,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    run = get_authorized_ml_run(run_id, db, current_user, require_write=True)
    if run.model_path:
        try:
            artifact_path = validate_model_path(run.model_path)
            if artifact_path.exists() and artifact_path.is_file():
                artifact_path.unlink()
        except (ValueError, OSError):
            pass

    db.delete(run)
    db.commit()
    return {"deleted": True, "id": run_id}
