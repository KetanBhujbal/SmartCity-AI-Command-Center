"""
Pydantic schemas for SmartCity AI Assistant (/api/v1/chatbot).
"""
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ChatTurn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=2000)

    @field_validator("content")
    @classmethod
    def normalize_content(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if not cleaned:
            raise ValueError("Conversation turn content must not be empty")
        return cleaned


class ChatRequest(BaseModel):
    # Strictly ignore any client-supplied role / user_id / worker_id fields.
    model_config = ConfigDict(extra="ignore")

    message: str = Field(..., min_length=1, max_length=1000)
    conversation_history: list[ChatTurn] = Field(default_factory=list, max_length=10)

    @field_validator("message")
    @classmethod
    def validate_message(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if not cleaned:
            raise ValueError("Message cannot be empty")
        return cleaned


class ChatResponse(BaseModel):
    reply: str
    success: bool = True
    role: str
    model: Optional[str] = None
    error_code: Optional[str] = None
