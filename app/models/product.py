from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Product(Base):
    """Product model with full commerce attributes for RAG-based search."""

    __tablename__ = "products"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("businesses.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )

    # Core product info
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    original_url: Mapped[str | None] = mapped_column(String(800), nullable=True)

    # Pricing
    price: Mapped[str | None] = mapped_column(String(64), nullable=True)
    price_numeric: Mapped[float | None] = mapped_column(nullable=True, index=True)
    currency: Mapped[str] = mapped_column(String(3), default="BDT", nullable=False)

    # Inventory
    sku: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    stock_status: Mapped[str] = mapped_column(
        String(20), default="in_stock", nullable=False, index=True
    )  # in_stock | out_of_stock | limited
    stock_quantity: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Variants stored as JSONB: {"size": ["S", "M", "L"], "color": ["Red", "Blue"]}
    variants: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    # Categorization
    category: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
