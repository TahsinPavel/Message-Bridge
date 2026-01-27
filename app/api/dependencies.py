"""Shared API dependencies."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_business_id
from app.db.session import get_db_session
from app.services.embeddings import EmbeddingService
from app.services.gemini import GeminiService
from app.services.qdrant_service import QdrantService
from app.services.rag_service import RagService


def get_qdrant_service(request: Request) -> QdrantService | None:
    """Get QdrantService with client from app state."""
    client = request.app.state.qdrant_client
    if client is None:
        return None
    return QdrantService(client=client)


def get_embedding_service(request: Request) -> EmbeddingService:
    """Get EmbeddingService with HTTP client from app state."""
    return EmbeddingService(client=request.app.state.http_client)


def get_gemini_service(request: Request) -> GeminiService:
    """Get GeminiService with HTTP client from app state."""
    return GeminiService(client=request.app.state.http_client)


def get_rag_service(request: Request) -> RagService:
    """Get RagService with all dependencies."""
    embedding = get_embedding_service(request)
    qdrant = get_qdrant_service(request)
    gemini = get_gemini_service(request)
    return RagService(embedding=embedding, qdrant=qdrant, gemini=gemini)


# Type aliases for dependency injection
DbSession = Annotated[AsyncSession, Depends(get_db_session)]
BusinessId = Annotated[str, Depends(get_current_business_id)]
Qdrant = Annotated[QdrantService, Depends(get_qdrant_service)]
Embedding = Annotated[EmbeddingService, Depends(get_embedding_service)]
Gemini = Annotated[GeminiService, Depends(get_gemini_service)]
Rag = Annotated[RagService, Depends(get_rag_service)]
