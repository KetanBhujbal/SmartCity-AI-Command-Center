"""
Auth router — register, login, logout, me (users) + worker-login, worker-logout, worker-me (workers).

On successful login:
  1. Authenticate credentials
  2. Create/update the active presence session
  3. Set presence_status = ONLINE, last_seen = server time
  4. Return JWT access token

On logout:
  1. Validate JWT
  2. Mark entity OFFLINE
  3. Revoke presence session
  4. Client must clear token and stop heartbeat
"""
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.user import User, UserRole
from app.models.worker import Worker
from app.schemas.auth import TokenResponse, RegisterRequest, ForgotPasswordRequest
from app.schemas.user import UserResponse
from app.schemas.worker import WorkerResponse
from app.services import presence_service
from app.utils.security import (
    hash_password,
    verify_password,
    create_access_token,
    get_current_user,
    get_current_worker,
)

router = APIRouter(prefix="/auth", tags=["Auth"])
settings = get_settings()


# ── User register ─────────────────────────────────────────────────────────────

@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    """Register a new user account (role=user by default)."""
    existing = db.query(User).filter(User.email == payload.email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered.",
        )
    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name,
        phone=payload.phone,
        role=UserRole.user,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


# ── Forgot password ──────────────────────────────────────────────────────────

@router.post("/forgot-password", status_code=status.HTTP_200_OK)
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    """
    Reset password by email. The user provides their registered email
    and the new password they want. No email token flow — direct reset
    suitable for a self-contained college project without an SMTP server.
    """
    user = db.query(User).filter(User.email == payload.email).first()
    if not user:
        # Return 200 even on miss to prevent email enumeration
        return {"detail": "If that email exists, the password has been updated."}
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled. Contact support.",
        )
    user.password_hash = hash_password(payload.new_password)
    db.commit()
    return {"detail": "Password reset successfully. Please log in with your new password."}


# ── User login ────────────────────────────────────────────────────────────────

@router.post("/login", response_model=TokenResponse)
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    """
    Login with email + password → JWT access token.
    Sets presence_status = ONLINE immediately on successful login.
    Uses OAuth2 form so it works with the Swagger UI 'Authorize' button too.
    """
    user = db.query(User).filter(User.email == form_data.username).first()
    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account disabled.")

    token = create_access_token({"sub": str(user.id), "role": user.role.value})

    # Create presence session — sets ONLINE + last_seen = server time
    expires_at = None
    try:
        from datetime import datetime, timezone
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_expire_minutes)
    except Exception:
        pass
    presence_service.create_or_renew_session(db, user.id, user.role.value, expires_at)

    # Broadcast to admin WebSocket (fire-and-forget via background)
    import asyncio
    _broadcast_presence_change(str(user.id), "user", "online", None, user.last_seen)

    return TokenResponse(access_token=token)


# ── User logout ───────────────────────────────────────────────────────────────

@router.post("/logout", status_code=status.HTTP_200_OK)
def logout(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Explicit logout — immediately sets presence_status = OFFLINE.
    Client must:
      1. Call this endpoint before clearing the token
      2. Stop the heartbeat timer
      3. Clear the stored token
    """
    presence_service.mark_offline(db, current_user.id, current_user.role.value)

    # Broadcast to admin WebSocket
    _broadcast_presence_change(str(current_user.id), "user", "offline", None, None)

    return {"detail": "Logged out successfully", "status": "offline"}


# ── User me ───────────────────────────────────────────────────────────────────

@router.get("/me", response_model=UserResponse)
def me(current_user: User = Depends(get_current_user)):
    """Return the currently authenticated user's profile."""
    return current_user


# ── Worker login ──────────────────────────────────────────────────────────────

@router.post("/worker-login", response_model=TokenResponse, summary="Worker login")
def worker_login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    """
    Worker login with worker_id-or-email + password → JWT access token.
    Sets presence_status = ONLINE immediately on successful login.

    The `username` field accepts either:
    - Worker ID  (e.g. WRK-001)
    - Worker email address
    """
    # Try worker_id first, then email
    worker = db.query(Worker).filter(Worker.worker_id == form_data.username).first()
    if not worker:
        worker = db.query(Worker).filter(Worker.email == form_data.username).first()

    if not worker or not verify_password(form_data.password, worker.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect Worker ID/email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not worker.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Worker account is inactive. Contact your administrator.",
        )

    token = create_access_token({
        "sub":       str(worker.id),
        "role":      "worker",
        "worker_id": worker.worker_id,
    })

    # Create presence session — sets ONLINE + last_seen = server time
    expires_at = None
    try:
        from datetime import datetime, timezone
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_expire_minutes)
    except Exception:
        pass
    presence_service.create_or_renew_session(db, worker.id, "worker", expires_at)

    # Broadcast to admin WebSocket (fire-and-forget)
    db.refresh(worker)
    _broadcast_presence_change(
        str(worker.id), "worker", "online",
        worker.availability_status.value, worker.last_seen
    )

    return TokenResponse(access_token=token)


# ── Worker logout ──────────────────────────────────────────────────────────────

@router.post("/worker-logout", status_code=status.HTTP_200_OK, summary="Worker logout")
def worker_logout(
    current_worker: Worker = Depends(get_current_worker),
    db: Session = Depends(get_db),
):
    """
    Explicit worker logout — immediately sets presence_status = OFFLINE.
    Client must stop heartbeat and clear token after calling this.
    """
    presence_service.mark_offline(db, current_worker.id, "worker")

    # Broadcast to admin WebSocket
    _broadcast_presence_change(
        str(current_worker.id), "worker", "offline",
        current_worker.availability_status.value, None
    )

    return {"detail": "Worker logged out successfully", "status": "offline"}


# ── Worker me ─────────────────────────────────────────────────────────────────

@router.get("/worker-me", response_model=WorkerResponse, summary="Get current worker profile")
def worker_me(current_worker: Worker = Depends(get_current_worker)):
    """Return the currently authenticated worker's profile."""
    return current_worker


# ── Internal helper ───────────────────────────────────────────────────────────

def _broadcast_presence_change(
    entity_id: str,
    role: str,
    status_val: str,
    availability_status,
    last_seen,
) -> None:
    """Fire-and-forget WebSocket broadcast via asyncio event loop."""
    import asyncio
    from app.services.presence_service import manager

    event = {
        "type": "presence_update",
        "user_id": entity_id,
        "role": role,
        "status": status_val,
        "availability_status": availability_status,
        "last_seen": last_seen.isoformat() if last_seen else None,
    }
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            asyncio.ensure_future(manager.broadcast(event))
    except Exception:
        pass  # Non-fatal — heartbeat/timeout will sync state eventually
