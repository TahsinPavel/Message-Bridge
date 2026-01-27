from __future__ import annotations

from qdrant_client import AsyncQdrantClient
from qdrant_client.http import models as qm
from qdrant_client.http.exceptions import UnexpectedResponse

from app.core.config import get_settings


def get_qdrant_client() -> AsyncQdrantClient | None:
    settings = get_settings()
    try:
        return AsyncQdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key)
    except Exception:
        return None


async def ensure_qdrant_collection(client: AsyncQdrantClient) -> None:
    settings = get_settings()
    collection_name = settings.qdrant_collection
    try:
        await client.get_collection(collection_name)
        return
    except UnexpectedResponse as exc:
        # Only create if collection is missing.
        if getattr(exc, "status_code", None) != 404:
            raise
    except Exception:
        raise

    await client.create_collection(
        collection_name=collection_name,
        vectors_config=qm.VectorParams(size=settings.gemini_embedding_dim, distance=qm.Distance.COSINE),
    )
