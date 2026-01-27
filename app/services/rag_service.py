"""RAG service combining embeddings, vector search, and AI generation."""

from __future__ import annotations

import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.business import Business
from app.models.message import Conversation, Message
from app.models.product import Product
from app.schemas.product import ProductIn, ProductOut
from app.services.embeddings import EmbeddingService
from app.services.gemini import GeminiService
from app.services.qdrant_service import QdrantService, new_product_id

logger = get_logger()


class RagService:
    """Retrieval-Augmented Generation service for product Q&A."""

    def __init__(
        self,
        *,
        embedding: EmbeddingService,
        qdrant: QdrantService | None,
        gemini: GeminiService,
    ) -> None:
        self._embedding = embedding
        self._qdrant = qdrant
        self._gemini = gemini
        self._settings = get_settings()

    async def ingest_products(
        self,
        *,
        db: AsyncSession,
        business_id: str,
        products: list[ProductIn],
    ) -> tuple[int, int]:
        """Ingest products into DB and vector store. Returns (db_count, vector_count)."""
        if not products:
            return 0, 0

        try:
            business_uuid = uuid.UUID(business_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid business_id") from exc

        product_ids: list[str] = []
        payloads: list[dict] = []

        for p in products:
            pid = new_product_id()
            product_ids.append(pid)
            
            # Build payload for vector DB
            payloads.append({
                "name": p.name,
                "price": p.price,
                "price_numeric": p.price_numeric,
                "currency": p.currency,
                "description": p.description,
                "original_url": p.original_url,
                "sku": p.sku,
                "stock_status": p.stock_status,
                "stock_quantity": p.stock_quantity,
                "variants": p.variants,
                "category": p.category,
            })

            # Add to database
            db.add(Product(
                id=uuid.UUID(pid),
                business_id=business_uuid,
                name=p.name,
                price=p.price,
                price_numeric=p.price_numeric,
                currency=p.currency,
                description=p.description,
                original_url=p.original_url,
                sku=p.sku,
                stock_status=p.stock_status,
                stock_quantity=p.stock_quantity,
                variants=p.variants,
                category=p.category,
            ))

        await db.commit()
        db_count = len(product_ids)

        # Skip vector operations if Qdrant is unavailable
        if self._qdrant is None:
            logger.warning("Qdrant unavailable - skipping vector storage")
            return db_count, 0

        # Generate embeddings
        try:
            embeddings = await self._embedding.embed_products(products)
        except Exception as exc:
            logger.error(f"Embedding generation failed: {exc}")
            raise HTTPException(
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                detail="Embedding service timeout or error",
            ) from exc

        if len(embeddings) != len(product_ids):
            raise HTTPException(status_code=500, detail="Embedding size mismatch")

        # Upsert to vector DB
        try:
            vector_count = await self._qdrant.upsert_products(
                business_id=business_id,
                product_ids=product_ids,
                embeddings=embeddings,
                payloads=payloads,
            )
        except Exception as exc:
            logger.error(f"Vector DB upsert failed: {exc}")
            raise HTTPException(status_code=502, detail="Vector DB upsert failed") from exc

        logger.info(f"Ingested {db_count} products for business {business_id}")
        return db_count, vector_count

    async def search_products(
        self,
        *,
        business_id: str,
        query: str,
        limit: int = 10,
        stock_status: str | None = None,
        price_min: float | None = None,
        price_max: float | None = None,
        category: str | None = None,
    ) -> list[dict]:
        """Semantic search for products."""
        # If Qdrant is unavailable, return empty results
        if self._qdrant is None:
            logger.warning("Qdrant unavailable - returning empty search results")
            return []

        try:
            query_vec = await self._embedding.embed_text(query)
        except Exception as exc:
            logger.error(f"Query embedding failed: {exc}")
            raise HTTPException(
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                detail="Embedding service timeout or error",
            ) from exc

        try:
            hits = await self._qdrant.search(
                business_id=business_id,
                query_vector=query_vec,
                limit=limit,
                stock_status=stock_status,
                price_min=price_min,
                price_max=price_max,
                category=category,
            )
        except Exception as exc:
            logger.error(f"Vector search failed: {exc}")
            raise HTTPException(status_code=502, detail="Vector DB search failed") from exc

        results = []
        for hit in hits:
            payload = hit.payload or {}
            # Include score for ranking
            results.append({
                "score": hit.score,
                "product_id": payload.get("product_id"),
                **payload,
            })

        return results

    async def chat(
        self,
        *,
        db: AsyncSession,
        business_id: str,
        message: str,
        instagram_user_id: str | None = None,
    ) -> tuple[str, str | None]:
        """
        Chat with RAG context. 
        Returns (response, conversation_id).
        """
        try:
            business_uuid = uuid.UUID(business_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid business_id") from exc

        # Get business
        result = await db.execute(
            select(Business).where(Business.id == business_uuid)
        )
        business = result.scalar_one_or_none()
        if not business:
            raise HTTPException(status_code=404, detail="Business not found")

        # Get or create conversation if instagram_user_id provided
        conversation: Conversation | None = None
        conversation_history: list[Message] = []
        
        if instagram_user_id:
            result = await db.execute(
                select(Conversation).where(
                    Conversation.business_id == business_uuid,
                    Conversation.instagram_user_id == instagram_user_id,
                )
            )
            conversation = result.scalar_one_or_none()
            
            if not conversation:
                conversation = Conversation(
                    business_id=business_uuid,
                    instagram_user_id=instagram_user_id,
                )
                db.add(conversation)
                await db.flush()
            
            # Get recent conversation history (last 10 messages)
            result = await db.execute(
                select(Message)
                .where(Message.conversation_id == conversation.id)
                .order_by(Message.created_at.desc())
                .limit(10)
            )
            conversation_history = list(reversed(result.scalars().all()))

        # Search for relevant products
        product_context = await self.search_products(
            business_id=business_id,
            query=message,
            limit=self._settings.rag_top_k,
        )

        # Generate response
        try:
            response = await self._gemini.generate_response(
                business_name=business.name,
                user_message=message,
                product_context=product_context,
                conversation_history=conversation_history if conversation_history else None,
            )
        except Exception as exc:
            logger.error(f"AI generation failed: {exc}")
            raise HTTPException(
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                detail="AI service timeout or error",
            ) from exc

        # Save messages to conversation
        if conversation:
            db.add(Message(
                conversation_id=conversation.id,
                role="user",
                content=message,
            ))
            db.add(Message(
                conversation_id=conversation.id,
                role="assistant",
                content=response,
            ))
            conversation.last_message_at = func.now()
            await db.commit()

        return response, str(conversation.id) if conversation else None
