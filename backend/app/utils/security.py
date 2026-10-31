"""
JWT token creation and verification helpers.

Supports two separate entity types:
  - User (admin / user roles) — looks up app.models.user.User table
  - Worker — looks up app.models.worker.Worker table, role claim = "worker"
"""
from datetime import datetime, timedelta, timezone
from typing import Optional

from jose import JWTError, jwt
from fastapi import HTTPException, status, Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
import bcrypt as _bcrypt

from app.config import get_settings
from app.database import get_db

settings = get_settings()

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def hash_password(plain: str) -> str:
    return _bcrypt.hashpw(plain.encode("utf-8"), _bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return _bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    )
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.secret_key, algorithm=settings.algorithm)


def decode_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
        return payload
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )


# ── User auth ─────────────────────────────────────────────────────────────────

def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
):
    """Resolve JWT → User row. Accepts admin/user tokens only."""
    from app.models.user import User

    payload = decode_token(token)
    role_claim = payload.get("role", "")

    # Workers must use get_current_worker — reject here
    if role_claim == "worker":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Use worker authentication endpoints",
        )

    user_id: str = payload.get("sub")
    if user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    try:
        import uuid as _uuid
        user_pk = _uuid.UUID(str(user_id))
    except (ValueError, AttributeError, TypeError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    user = db.query(User).filter(User.id == user_pk).first()
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return user


def require_admin(current_user=Depends(get_current_user)):
    from app.models.user import UserRole

    if current_user.role != UserRole.admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required",
        )
    return current_user


# ── Worker auth ───────────────────────────────────────────────────────────────

def get_current_worker(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
):
    """Resolve JWT → Worker row. Only accepts worker tokens."""
    from app.models.worker import Worker

    payload = decode_token(token)
    role_claim = payload.get("role", "")

    if role_claim != "worker":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Worker authentication required",
        )

    worker_uuid_str: str = payload.get("sub")
    if not worker_uuid_str:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    try:
        import uuid as _uuid
        worker_pk = _uuid.UUID(str(worker_uuid_str))
    except (ValueError, AttributeError, TypeError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    worker = db.query(Worker).filter(Worker.id == worker_pk).first()
    if worker is None or not worker.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Worker not found or inactive")
    return worker


def require_worker(current_worker=Depends(get_current_worker)):
    """Dependency alias — same as get_current_worker but named for clarity."""
    return current_worker


# ── Flexible auth — accepts EITHER an admin User OR a Worker ──────────────────

def get_current_user_or_worker(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
):
    """
    Flexible resolver — accepts tokens from both User (admin/user) and Worker tables.
    Returns a tuple: (entity, entity_type) where entity_type is 'user' or 'worker'.
    """
    payload = decode_token(token)
    role_claim = payload.get("role", "")

    if role_claim == "worker":
        from app.models.worker import Worker
        import uuid as _uuid
        wid = _uuid.UUID(str(payload.get("sub")))
        worker = db.query(Worker).filter(Worker.id == wid).first()
        if not worker or not worker.is_active:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Worker not found")
        return worker, "worker"
    else:
        from app.models.user import User
        import uuid as _uuid
        uid = _uuid.UUID(str(payload.get("sub")))
        user = db.query(User).filter(User.id == uid).first()
        if not user or not user.is_active:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
        return user, "user"
