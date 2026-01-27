"""Chat schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    """Chat request schema."""
    
    message: str = Field(min_length=1, max_length=2000)
    instagram_user_id: str | None = Field(
        default=None,
        description="Instagram user ID for conversation tracking",
    )


class ChatResponse(BaseModel):
    """Chat response schema."""
    
    answer: str
    conversation_id: str | None = None


class MessageOut(BaseModel):
    """Individual message in conversation."""
    
    id: str
    role: str  # "user" | "assistant"
    content: str
    created_at: datetime


class ConversationOut(BaseModel):
    """Conversation summary."""
    
    id: str
    instagram_user_id: str
    instagram_username: str | None
    created_at: datetime
    last_message_at: datetime


class ConversationHistoryResponse(BaseModel):
    """Full conversation with messages."""
    
    conversation: ConversationOut
    messages: list[MessageOut]
