"""
SmartCity AI Assistant router (/chatbot).

Mounted under configured prefixes in app/main.py, providing:
  - POST /api/v1/chatbot/chat
  - POST /api/chatbot/chat
"""
import uuid as _uuid

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.models.worker import Worker
from app.schemas.chatbot import ChatRequest, ChatResponse
from app.services.chatbot_service import ChatbotServiceError, process_chat
from app.utils.security import decode_token, oauth2_scheme

router = APIRouter(prefix="/chatbot", tags=["SmartCity AI Assistant"])


def _resolve_authenticated_actor(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
):
    """
    Determine actor identity and role exclusively from the verified JWT.
    Never trusts role or user_id fields supplied in request JSON.
    """
    payload = decode_token(token)
    role_claim = payload.get("role", "")
    sub = payload.get("sub")
    if not sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        actor_uuid = _uuid.UUID(str(sub))
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if role_claim == "worker":
        worker = db.query(Worker).filter(Worker.id == actor_uuid).first()
        if not worker or not worker.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Worker account not found or inactive",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return worker, "worker"

    user = db.query(User).filter(User.id == actor_uuid).first()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or inactive",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user, "user"


@router.post("/chat", response_model=ChatResponse)
def chat_with_assistant(
    body: ChatRequest,
    actor_info=Depends(_resolve_authenticated_actor),
    db: Session = Depends(get_db),
):
    """
    Send a message to the SmartCity AI Assistant.
    Context is strictly scoped to the authenticated citizen's own complaints
    or the authenticated worker's own assigned tasks.
    """
    actor, actor_type = actor_info
    canonical_role = "worker" if actor_type == "worker" else "citizen"
    try:
        return process_chat(
            db=db,
            actor=actor,
            actor_type=actor_type,
            message=body.message,
            conversation_history=body.conversation_history,
        )
    except ChatbotServiceError as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "success": False,
                "reply": "",
                "role": canonical_role,
                "error_code": exc.error_code,
                "detail": exc.detail,
            },
        )
