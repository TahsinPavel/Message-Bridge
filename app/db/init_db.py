from __future__ import annotations

from app.db.session import get_engine
from app.models.base import Base


async def init_db() -> None:
    """Initialize database tables."""
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
