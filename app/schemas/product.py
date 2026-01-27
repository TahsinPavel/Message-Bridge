"""Product schemas for API requests and responses."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, HttpUrl


class ProductIn(BaseModel):
    """Schema for creating/updating a product."""

    name: str = Field(min_length=1, max_length=300)
    description: str | None = None
    original_url: str | None = Field(default=None, max_length=800)

    # Pricing
    price: str | None = Field(default=None, max_length=64)
    price_numeric: float | None = Field(default=None, ge=0)
    currency: str = Field(default="BDT", max_length=3)

    # Inventory
    sku: str | None = Field(default=None, max_length=100)
    stock_status: str = Field(default="in_stock", pattern="^(in_stock|out_of_stock|limited)$")
    stock_quantity: int | None = Field(default=None, ge=0)

    # Variants as dict: {"size": ["S", "M", "L"], "color": ["Red", "Blue"]}
    variants: dict[str, list[str]] | None = None

    # Category
    category: str | None = Field(default=None, max_length=100)


class ProductOut(BaseModel):
    """Schema for product response."""

    id: str
    business_id: str
    name: str
    description: str | None
    original_url: str | None
    price: str | None
    price_numeric: float | None
    currency: str
    sku: str | None
    stock_status: str
    stock_quantity: int | None
    variants: dict[str, list[str]] | None
    category: str | None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ProductUpdate(BaseModel):
    """Schema for partial product update."""

    name: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = None
    original_url: str | None = Field(default=None, max_length=800)
    price: str | None = Field(default=None, max_length=64)
    price_numeric: float | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, max_length=3)
    sku: str | None = Field(default=None, max_length=100)
    stock_status: str | None = Field(default=None, pattern="^(in_stock|out_of_stock|limited)$")
    stock_quantity: int | None = Field(default=None, ge=0)
    variants: dict[str, list[str]] | None = None
    category: str | None = Field(default=None, max_length=100)


class ProductSearchRequest(BaseModel):
    """Schema for semantic product search."""

    query: str = Field(min_length=1, max_length=500)
    limit: int = Field(default=10, ge=1, le=50)
    stock_status: str | None = Field(default=None, pattern="^(in_stock|out_of_stock|limited)$")
    price_min: float | None = Field(default=None, ge=0)
    price_max: float | None = Field(default=None, ge=0)
    category: str | None = None


class ProductSearchResult(BaseModel):
    """Schema for a single search result."""

    product: ProductOut
    score: float


class ProductSearchResponse(BaseModel):
    """Schema for search response."""

    results: list[ProductSearchResult]
    total: int


class ProductListResponse(BaseModel):
    """Schema for paginated product list."""

    products: list[ProductOut]
    total: int
    page: int
    page_size: int
