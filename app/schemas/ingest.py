"""Ingestion schemas for product import."""

from __future__ import annotations

from pydantic import BaseModel, Field, HttpUrl

from app.schemas.product import ProductIn


class IngestRequest(BaseModel):
    """Manual product ingestion request."""

    business_id: str | None = None  # Optional, JWT business_id used if not provided
    products: list[ProductIn] = Field(default_factory=list)


class IngestResponse(BaseModel):
    """Response after ingestion."""

    upserted: int
    vectors_created: int


class WebsiteIngestRequest(BaseModel):
    """Request to scrape products from a website."""

    url: HttpUrl
    max_products: int = Field(default=100, ge=1, le=500)
    selectors: dict[str, str] | None = Field(
        default=None,
        description="Optional CSS selectors: {name, price, description, image, link}"
    )


class WebsiteIngestResponse(BaseModel):
    """Response from website scraping."""

    url: str
    products_found: int
    products_ingested: int
    errors: list[str] = Field(default_factory=list)


class CSVIngestRequest(BaseModel):
    """Metadata for CSV upload."""

    column_mapping: dict[str, str] | None = Field(
        default=None,
        description="Map CSV columns to product fields: {'Product Name': 'name', 'Price': 'price'}"
    )
    skip_header: bool = True


class BulkIngestStatus(BaseModel):
    """Status of a bulk ingestion job."""

    job_id: str
    status: str  # pending | processing | completed | failed
    products_processed: int
    products_total: int
    errors: list[str] = Field(default_factory=list)
