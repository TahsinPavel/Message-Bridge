"""Embedding service for product vectorization."""

from __future__ import annotations

from typing import Any

import httpx

from app.core.config import get_settings
from app.schemas.product import ProductIn


class EmbeddingService:
    """Service for generating text embeddings via Gemini API."""

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._settings = get_settings()
        self._client = client

    def _url(self, path: str) -> str:
        """Build Gemini API URL."""
        return f"https://generativelanguage.googleapis.com/v1beta/{path}?key={self._settings.gemini_api_key}"

    def _get_client(self) -> httpx.AsyncClient:
        """Get or create HTTP client."""
        if self._client is None:
            return httpx.AsyncClient(timeout=self._settings.gemini_timeout_seconds)
        return self._client

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for a list of texts."""
        if not texts:
            return []

        url = self._url(f"{self._settings.gemini_embedding_model}:batchEmbedContents")
        body: dict[str, Any] = {
            "requests": [
                {
                    "model": self._settings.gemini_embedding_model,
                    "content": {"parts": [{"text": t}]},
                }
                for t in texts
            ]
        }

        client = self._get_client()
        created_here = self._client is None
        try:
            resp = await client.post(url, json=body)
            resp.raise_for_status()
            data = resp.json()
            embeddings: list[list[float]] = []
            for item in data.get("embeddings", []):
                embeddings.append(item.get("values") or [])
            return embeddings
        finally:
            if created_here:
                await client.aclose()

    async def embed_text(self, text: str) -> list[float]:
        """Generate embedding for a single text."""
        result = await self.embed_texts([text])
        return result[0] if result else []

    def build_product_embedding_text(self, product: ProductIn) -> str:
        """Build rich text representation for product embedding."""
        parts = [product.name]

        if product.description:
            parts.append(product.description)

        if product.category:
            parts.append(f"Category: {product.category}")

        if product.variants:
            variant_parts = []
            for key, values in product.variants.items():
                variant_parts.append(f"{key}: {', '.join(values)}")
            if variant_parts:
                parts.append(f"Available in: {' | '.join(variant_parts)}")

        if product.price:
            parts.append(f"Price: {product.price} {product.currency}")

        return " | ".join(parts)

    async def embed_product(self, product: ProductIn) -> list[float]:
        """Generate embedding for a product."""
        text = self.build_product_embedding_text(product)
        return await self.embed_text(text)

    async def embed_products(self, products: list[ProductIn]) -> list[list[float]]:
        """Generate embeddings for multiple products."""
        texts = [self.build_product_embedding_text(p) for p in products]
        return await self.embed_texts(texts)
