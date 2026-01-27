"""Product ingestion API routes."""

from __future__ import annotations

import csv
import io
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, Request, UploadFile

from app.api.dependencies import BusinessId, DbSession, Rag
from app.core.logging import get_logger
from app.schemas.ingest import (
    CSVIngestRequest,
    IngestRequest,
    IngestResponse,
    WebsiteIngestRequest,
    WebsiteIngestResponse,
)
from app.schemas.product import ProductIn
from app.services.scraper import ScraperService

logger = get_logger()
router = APIRouter()


@router.post("/products", response_model=IngestResponse)
async def ingest_products(
    payload: IngestRequest,
    db: DbSession,
    business_id: BusinessId,
    rag: Rag,
):
    """
    Ingest products manually (single or bulk).
    Products are stored in DB and vectorized for search.
    """
    # Validate business_id if provided
    if payload.business_id and payload.business_id != business_id:
        raise HTTPException(status_code=403, detail="business_id mismatch")

    if not payload.products:
        return IngestResponse(upserted=0, vectors_created=0)

    db_count, vector_count = await rag.ingest_products(
        db=db,
        business_id=business_id,
        products=payload.products,
    )

    logger.info(f"Ingested {db_count} products, {vector_count} vectors for {business_id}")
    return IngestResponse(upserted=db_count, vectors_created=vector_count)


@router.post("/url", response_model=WebsiteIngestResponse)
async def ingest_from_url(
    payload: WebsiteIngestRequest,
    db: DbSession,
    business_id: BusinessId,
    request: Request,
    rag: Rag,
):
    """
    Scrape products from a website URL.
    Extracts product data and ingests into the system.
    """
    scraper = ScraperService(client=request.app.state.http_client)
    
    try:
        scraped_products = await scraper.scrape_website(
            url=str(payload.url),
            max_products=payload.max_products,
            custom_selectors=payload.selectors,
        )
    except Exception as e:
        logger.error(f"Scraping failed for {payload.url}: {e}")
        raise HTTPException(
            status_code=502,
            detail=f"Failed to scrape website: {str(e)}",
        )

    if not scraped_products:
        return WebsiteIngestResponse(
            url=str(payload.url),
            products_found=0,
            products_ingested=0,
            errors=["No products found on the page"],
        )

    # Convert scraped products to ProductIn
    products = [scraper.to_product_in(p) for p in scraped_products]
    errors: list[str] = []

    try:
        db_count, _ = await rag.ingest_products(
            db=db,
            business_id=business_id,
            products=products,
        )
    except Exception as e:
        logger.error(f"Ingestion failed: {e}")
        errors.append(f"Ingestion error: {str(e)}")
        db_count = 0

    return WebsiteIngestResponse(
        url=str(payload.url),
        products_found=len(scraped_products),
        products_ingested=db_count,
        errors=errors,
    )


@router.post("/csv", response_model=IngestResponse)
async def ingest_from_csv(
    file: Annotated[UploadFile, File(description="CSV file with product data")],
    db: DbSession,
    business_id: BusinessId,
    rag: Rag,
    skip_header: bool = True,
    name_col: str = "name",
    price_col: str = "price",
    description_col: str = "description",
    sku_col: str = "sku",
    category_col: str = "category",
    stock_col: str = "stock_status",
):
    """
    Ingest products from a CSV file.
    Column names are configurable via query parameters.
    """
    if not file.filename or not file.filename.endswith(".csv"):
        raise HTTPException(status_code=400, detail="File must be a CSV")

    try:
        content = await file.read()
        text = content.decode("utf-8")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to read file: {e}")

    # Parse CSV
    reader = csv.DictReader(io.StringIO(text))
    products: list[ProductIn] = []
    errors: list[str] = []

    for i, row in enumerate(reader, start=2):  # Start at 2 (header is row 1)
        try:
            name = row.get(name_col, "").strip()
            if not name:
                errors.append(f"Row {i}: Missing product name")
                continue

            # Parse price
            price_str = row.get(price_col, "").strip()
            price_numeric = None
            if price_str:
                try:
                    import re
                    numbers = re.findall(r"[\d,]+\.?\d*", price_str)
                    if numbers:
                        price_numeric = float(numbers[0].replace(",", ""))
                except ValueError:
                    pass

            products.append(ProductIn(
                name=name,
                price=price_str or None,
                price_numeric=price_numeric,
                description=row.get(description_col, "").strip() or None,
                sku=row.get(sku_col, "").strip() or None,
                category=row.get(category_col, "").strip() or None,
                stock_status=row.get(stock_col, "in_stock").strip() or "in_stock",
            ))
        except Exception as e:
            errors.append(f"Row {i}: {str(e)}")

    if not products:
        raise HTTPException(
            status_code=400,
            detail=f"No valid products found. Errors: {errors[:5]}",
        )

    db_count, vector_count = await rag.ingest_products(
        db=db,
        business_id=business_id,
        products=products,
    )

    if errors:
        logger.warning(f"CSV ingestion had {len(errors)} errors")

    return IngestResponse(upserted=db_count, vectors_created=vector_count)
