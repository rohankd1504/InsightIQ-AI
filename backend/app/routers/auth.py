import hashlib
import logging
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Deque, Dict
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.auth import create_access_token, get_current_user, hash_password, verify_password
from app.config import settings
from app.database import get_db
from app.models import PasswordResetToken, User
from app.schemas import (
    ForgotPasswordRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserLogin,
    UserOut,
    UserRegister,
)
from app.services.email_service import send_password_reset_email

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["auth"])

# Sliding-window rate limiter state (per-IP and per-email)
_rate_lock = threading.Lock()
_ip_hits: Dict[str, Deque[float]] = defaultdict(deque)
_email_hits: Dict[str, Deque[float]] = defaultdict(deque)
_login_ip_hits: Dict[str, Deque[float]] = defaultdict(deque)
_login_email_hits: Dict[str, Deque[float]] = defaultdict(deque)
_register_ip_hits: Dict[str, Deque[float]] = defaultdict(deque)

GENERIC_FORGOT_MESSAGE = (
    "If an account exists for that email address, a password reset link has been sent. "
    "The link is single-use and expires in 15 minutes."
)


def _hash_reset_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _get_client_ip(request: Request) -> str:
    """Resolve client IP, trusting X-Forwarded-For only from configured proxy hosts."""
    client_host = request.client.host if request.client and request.client.host else ""
    trusted = {h.strip() for h in (settings.TRUSTED_PROXY_HOSTS or "").split(",") if h.strip()}
    if client_host and (client_host in trusted or "*" in trusted):
        forwarded_for = request.headers.get("x-forwarded-for", "")
        if forwarded_for:
            first_ip = forwarded_for.split(",")[0].strip()
            if first_ip:
                return first_ip
    return client_host or "unknown"


def _enforce_rate_limit(
    bucket: Dict[str, Deque[float]],
    key: str,
    max_hits: int,
    window_seconds: int,
    detail: str = "Too many password reset requests. Please try again later.",
) -> None:
    now = time.monotonic()
    cutoff = now - window_seconds
    with _rate_lock:
        q = bucket[key]
        while q and q[0] <= cutoff:
            q.popleft()
        if len(q) >= max_hits:
            retry_after = max(1, int(window_seconds - (now - q[0])))
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=detail,
                headers={"Retry-After": str(retry_after)},
            )
        q.append(now)


def reset_rate_limiter() -> None:
    """Clear rate limiter buckets (used in automated tests)."""
    with _rate_lock:
        _ip_hits.clear()
        _email_hits.clear()
        _login_ip_hits.clear()
        _login_email_hits.clear()
        _register_ip_hits.clear()


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegister, request: Request, db: Session = Depends(get_db)):
    client_ip = _get_client_ip(request)
    _enforce_rate_limit(
        _register_ip_hits,
        client_ip,
        settings.REGISTER_RATE_LIMIT_PER_IP,
        settings.AUTH_RATE_LIMIT_WINDOW_SECONDS,
        detail="Too many registration attempts. Please try again later.",
    )
    email = payload.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    user = User(
        email=email,
        full_name=payload.full_name.strip() or email.split("@")[0],
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, user.email)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenResponse)
def login(payload: UserLogin, request: Request, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    client_ip = _get_client_ip(request)
    window = settings.AUTH_RATE_LIMIT_WINDOW_SECONDS
    _enforce_rate_limit(
        _login_ip_hits,
        client_ip,
        settings.LOGIN_RATE_LIMIT_PER_IP,
        window,
        detail="Too many login attempts. Please try again later.",
    )
    _enforce_rate_limit(
        _login_email_hits,
        email,
        settings.LOGIN_RATE_LIMIT_PER_EMAIL,
        window,
        detail="Too many login attempts for this account. Please try again later.",
    )
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    token = create_access_token(user.id, user.email)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return UserOut.model_validate(current_user)


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, request: Request, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    client_ip = _get_client_ip(request)

    window = settings.RESET_RATE_LIMIT_WINDOW_SECONDS
    _enforce_rate_limit(_ip_hits, client_ip, settings.RESET_RATE_LIMIT_PER_IP, window)
    _enforce_rate_limit(_email_hits, email, settings.RESET_RATE_LIMIT_PER_EMAIL, window)

    user = db.query(User).filter(User.email == email).first()
    if not user:
        # Anti-enumeration: return identical generic response whether or not email exists
        return {"message": GENERIC_FORGOT_MESSAGE}

    now = datetime.now(timezone.utc)
    # Invalidate any previously issued unused reset tokens for this user
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id,
        PasswordResetToken.used_at.is_(None),
    ).update({"used_at": now}, synchronize_session=False)

    raw_token = secrets.token_urlsafe(32)
    token_hash = _hash_reset_token(raw_token)
    expires_at = now + timedelta(minutes=settings.RESET_TOKEN_EXPIRE_MINUTES)

    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=expires_at,
        )
    )
    db.commit()

    reset_url = f"{settings.resolved_frontend_url}/?reset_token={quote(raw_token, safe='')}"

    if settings.is_smtp_configured:
        try:
            send_password_reset_email(user.email, reset_url, settings.RESET_TOKEN_EXPIRE_MINUTES)
        except Exception:
            # Never leak tokens or internal SMTP details in API responses
            if settings.is_production:
                logger.error("Password reset email delivery failed for a user account.")
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Unable to send password reset email right now. Please try again later.",
                )
            # Only in explicitly enabled local dev mode may we return a fallback token
            if settings.is_dev_reset_fallback_enabled:
                return {
                    "message": "SMTP delivery failed in local development mode; dev fallback token returned.",
                    "reset_token": raw_token,
                    "dev_mode": True,
                }
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Unable to send password reset email right now. Please try again later.",
            )
        return {"message": GENERIC_FORGOT_MESSAGE}

    # SMTP is not configured
    if settings.is_dev_reset_fallback_enabled:
        return {
            "message": "Local development mode: SMTP is not configured, so the single-use reset token is returned below (expires in 15 minutes).",
            "reset_token": raw_token,
            "dev_mode": True,
        }

    # Production safety: never expose reset tokens when SMTP is missing
    logger.warning("Password reset requested in production mode without SMTP configured.")
    return {"message": GENERIC_FORGOT_MESSAGE}


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    token_hash = _hash_reset_token(payload.token.strip())

    record = (
        db.query(PasswordResetToken)
        .filter(PasswordResetToken.token_hash == token_hash)
        .first()
    )
    if not record or record.used_at is not None:
        raise HTTPException(status_code=400, detail="Invalid or already used password reset token.")

    exp = record.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp <= now:
        record.used_at = now
        db.commit()
        raise HTTPException(status_code=400, detail="Password reset token has expired. Please request a new one.")

    user = db.query(User).filter(User.id == record.user_id).first()
    if not user:
        raise HTTPException(status_code=400, detail="Invalid password reset token.")

    user.password_hash = hash_password(payload.new_password)

    # Mark this token AND all other previously issued unused tokens for this user as invalidated
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id,
        PasswordResetToken.used_at.is_(None),
    ).update({"used_at": now}, synchronize_session=False)

    db.commit()
    return {
        "reset": True,
        "message": "Password updated successfully. All previous reset links are now invalidated. You can sign in with your new password.",
    }
