from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth import get_optional_user
from app.authz import get_authorized_dataset
from app.database import get_db
from app.models import ChatMessage, MLModelRun, User
from app.schemas import AnalystQueryRequest
from app.services.ai_service import answer_question
from app.services.data_loader import load_dataframe

router = APIRouter(prefix="/api/assistant", tags=["assistant"])


@router.post("/query")
async def ask_assistant(
    payload: AnalystQueryRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    ds = get_authorized_dataset(payload.dataset_id, db, current_user)

    if current_user is None and payload.provider != "builtin" and not (payload.api_key or "").strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication is required to use hosted AI providers.",
        )

    latest_run = (
        db.query(MLModelRun)
        .filter(MLModelRun.dataset_id == ds.id)
        .order_by(MLModelRun.created_at.desc())
        .first()
    )
    ml_summary = None
    if latest_run:
        ml_summary = {
            "task_type": latest_run.task_type,
            "target_column": latest_run.target_column,
            "best_model_name": latest_run.best_model_name,
            "best_metrics": latest_run.best_metrics,
            "feature_importance": latest_run.feature_importance,
        }

    df = load_dataframe(ds.file_path)

    user_msg = ChatMessage(dataset_id=ds.id, role="user", content=payload.question, provider_used="user")
    db.add(user_msg)
    db.commit()

    res = await answer_question(
        df=df,
        dataset_name=ds.name,
        question=payload.question,
        provider=payload.provider,
        api_key=payload.api_key,
        cloudflare_account_id=payload.cloudflare_account_id,
        model=payload.model,
        latest_ml_summary=ml_summary,
    )

    ai_msg = ChatMessage(
        dataset_id=ds.id,
        role="assistant",
        content=res["answer"],
        provider_used=res["provider_used"],
    )
    db.add(ai_msg)
    db.commit()
    db.refresh(ai_msg)

    return {
        "id": ai_msg.id,
        "dataset_id": ds.id,
        "role": "assistant",
        "content": ai_msg.content,
        "provider_used": ai_msg.provider_used,
        "created_at": ai_msg.created_at,
    }


@router.get("/{dataset_id}/history")
def get_chat_history(
    dataset_id: str,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    ds = get_authorized_dataset(dataset_id, db, current_user)
    msgs = (
        db.query(ChatMessage)
        .filter(ChatMessage.dataset_id == ds.id)
        .order_by(ChatMessage.created_at.asc())
        .all()
    )
    return [
        {
            "id": m.id,
            "role": m.role,
            "content": m.content,
            "provider_used": m.provider_used,
            "created_at": m.created_at,
        }
        for m in msgs
    ]


@router.delete("/{dataset_id}/history")
def clear_chat_history(
    dataset_id: str,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    ds = get_authorized_dataset(dataset_id, db, current_user, require_write=True)
    db.query(ChatMessage).filter(ChatMessage.dataset_id == ds.id).delete()
    db.commit()
    return {"cleared": True}
