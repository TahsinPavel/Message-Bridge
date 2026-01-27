"""Qdrant vector database service."""

from __future__ import annotations

import uuid

from qdrant_client import AsyncQdrantClient
from qdrant_client.http import models as qm

from app.core.config import get_settings


class QdrantService:
    """Service for Qdrant vector database operations."""

    def __init__(self, client: AsyncQdrantClient) -> None:
        self._client = client
        self._settings = get_settings()

    @property
    def collection(self) -> str:
        return self._settings.qdrant_collection

    async def upsert_products(
        self,
        *,
        business_id: str,
        product_ids: list[str],
        embeddings: list[list[float]],
        payloads: list[dict],
    ) -> int:
        """Upsert product vectors with metadata."""
        points: list[qm.PointStruct] = []
        for pid, vector, payload in zip(product_ids, embeddings, payloads):
            enriched = dict(payload)
            enriched["business_id"] = business_id
            enriched["product_id"] = str(pid)
            
            # Ensure price_numeric for range filtering
            if "price_numeric" not in enriched and "price" in enriched:
                try:
                    # Extract numeric value from price string
                    import re
                    price_str = str(enriched.get("price", ""))
                    numbers = re.findall(r"[\d,]+\.?\d*", price_str)
                    if numbers:
                        enriched["price_numeric"] = float(numbers[0].replace(",", ""))
                except (ValueError, TypeError):
                    pass
            
            points.append(qm.PointStruct(
                id=str(pid),
                vector=vector,
                payload=enriched,
            ))

        if not points:
            return 0

        result = await self._client.upsert(
            collection_name=self.collection,
            points=points,
            wait=True,
        )
        return int(getattr(result, "points_count", len(points)) or len(points))

    async def search(
        self,
        *,
        business_id: str,
        query_vector: list[float],
        limit: int,
        stock_status: str | None = None,
        price_min: float | None = None,
        price_max: float | None = None,
        category: str | None = None,
        score_threshold: float | None = None,
    ) -> list[qm.ScoredPoint]:
        """Search for similar products with optional filtering."""
        must_conditions: list[qm.Condition] = [
            qm.FieldCondition(
                key="business_id",
                match=qm.MatchValue(value=business_id),
            )
        ]

        if stock_status:
            must_conditions.append(
                qm.FieldCondition(
                    key="stock_status",
                    match=qm.MatchValue(value=stock_status),
                )
            )

        if category:
            must_conditions.append(
                qm.FieldCondition(
                    key="category",
                    match=qm.MatchValue(value=category),
                )
            )

        if price_min is not None or price_max is not None:
            must_conditions.append(
                qm.FieldCondition(
                    key="price_numeric",
                    range=qm.Range(
                        gte=price_min,
                        lte=price_max,
                    ),
                )
            )

        flt = qm.Filter(must=must_conditions)

        # Use query_points (new API in qdrant-client v1.16+)
        result = await self._client.query_points(
            collection_name=self.collection,
            query=query_vector,
            limit=limit,
            with_payload=True,
            query_filter=flt,
            score_threshold=score_threshold or self._settings.rag_score_threshold,
        )
        return result.points

    async def delete_product(self, *, business_id: str, product_id: str) -> bool:
        """Delete a product vector."""
        await self._client.delete(
            collection_name=self.collection,
            points_selector=qm.PointIdsList(points=[product_id]),
        )
        return True

    async def delete_business_products(self, *, business_id: str) -> int:
        """Delete all products for a business."""
        result = await self._client.delete(
            collection_name=self.collection,
            points_selector=qm.FilterSelector(
                filter=qm.Filter(
                    must=[
                        qm.FieldCondition(
                            key="business_id",
                            match=qm.MatchValue(value=business_id),
                        )
                    ]
                )
            ),
        )
        return 1  # Qdrant doesn't return count

    async def get_product(self, *, product_id: str) -> qm.Record | None:
        """Get a single product by ID."""
        results = await self._client.retrieve(
            collection_name=self.collection,
            ids=[product_id],
            with_payload=True,
            with_vectors=False,
        )
        return results[0] if results else None


def new_product_id() -> str:
    """Generate a new product UUID."""
    return str(uuid.uuid4())
