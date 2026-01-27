"""Chat API routes."""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.dependencies import BusinessId, DbSession, Rag
from app.models.message import Conversation, Message

router = APIRouter()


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
    """Message output schema."""
    
    id: str
    role: str
    content: str
    created_at: datetime


class ConversationHistoryResponse(BaseModel):
    """Conversation history response."""
    
    conversation_id: str
    messages: list[MessageOut]


@router.post("", response_model=ChatResponse)
async def chat(
    payload: ChatRequest,
    db: DbSession,
    business_id: BusinessId,
    rag: Rag,
):
    """
    Chat with the AI assistant using RAG.
    Optionally provide instagram_user_id to maintain conversation history.
    """
    answer, conversation_id = await rag.chat(
        db=db,
        business_id=business_id,
        message=payload.message,
        instagram_user_id=payload.instagram_user_id,
    )
    
    return ChatResponse(answer=answer, conversation_id=conversation_id)


@router.get("/history/{conversation_id}", response_model=ConversationHistoryResponse)
async def get_conversation_history(
    conversation_id: str,
    db: DbSession,
    business_id: BusinessId,
    limit: int = Query(default=50, ge=1, le=200),
):
    """Get conversation history by ID."""
    try:
        conv_uuid = uuid.UUID(conversation_id)
        business_uuid = uuid.UUID(business_id)
    except ValueError:
        return ConversationHistoryResponse(
            conversation_id=conversation_id,
            messages=[],
        )
    
    # Verify conversation belongs to business
    result = await db.execute(
        select(Conversation).where(
            Conversation.id == conv_uuid,
            Conversation.business_id == business_uuid,
        )
    )
    conversation = result.scalar_one_or_none()
    
    if not conversation:
        return ConversationHistoryResponse(
            conversation_id=conversation_id,
            messages=[],
        )
    
    # Get messages
    result = await db.execute(
        select(Message)
        .where(Message.conversation_id == conv_uuid)
        .order_by(Message.created_at.asc())
        .limit(limit)
    )
    messages = result.scalars().all()
    
    return ConversationHistoryResponse(
        conversation_id=conversation_id,
        messages=[
            MessageOut(
                id=str(m.id),
                role=m.role,
                content=m.content,
                created_at=m.created_at,
            )
            for m in messages
        ],
    )


@router.get("/conversations")
async def list_conversations(
    db: DbSession,
    business_id: BusinessId,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    """List all conversations for a business."""
    try:
        business_uuid = uuid.UUID(business_id)
    except ValueError:
        return {"conversations": [], "total": 0}
    
    result = await db.execute(
        select(Conversation)
        .where(Conversation.business_id == business_uuid)
        .order_by(Conversation.last_message_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    conversations = result.scalars().all()
    
    return {
        "conversations": [
            {
                "id": str(c.id),
                "instagram_user_id": c.instagram_user_id,
                "instagram_username": c.instagram_username,
                "created_at": c.created_at.isoformat(),
                "last_message_at": c.last_message_at.isoformat(),
            }
            for c in conversations
        ],
        "page": page,
        "page_size": page_size,
    }
