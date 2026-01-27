"""Product API routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select

from app.api.dependencies import BusinessId, DbSession, Qdrant, Rag
from app.models.product import Product
from app.schemas.product import (
    ProductListResponse,
    ProductOut,
    ProductSearchRequest,
    ProductSearchResponse,
    ProductSearchResult,
    ProductUpdate,
)

router = APIRouter()


@router.get("", response_model=ProductListResponse)
async def list_products(
    db: DbSession,
    business_id: BusinessId,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    stock_status: str | None = Query(default=None),
    category: str | None = Query(default=None),
):
    """List products with pagination and filtering."""
    try:
        business_uuid = uuid.UUID(business_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid business_id") from exc

    # Build query
    query = select(Product).where(Product.business_id == business_uuid)
    
    if stock_status:
        query = query.where(Product.stock_status == stock_status)
    if category:
        query = query.where(Product.category == category)
    
    # Get total count
    count_query = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_query)).scalar() or 0
    
    # Apply pagination
    query = query.offset((page - 1) * page_size).limit(page_size)
    query = query.order_by(Product.created_at.desc())
    
    result = await db.execute(query)
    products = result.scalars().all()
    
    return ProductListResponse(
        products=[
            ProductOut(
                id=str(p.id),
                business_id=str(p.business_id),
                name=p.name,
                description=p.description,
                original_url=p.original_url,
                price=p.price,
                price_numeric=p.price_numeric,
                currency=p.currency,
                sku=p.sku,
                stock_status=p.stock_status,
                stock_quantity=p.stock_quantity,
                variants=p.variants,
                category=p.category,
                created_at=p.created_at,
                updated_at=p.updated_at,
            )
            for p in products
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{product_id}", response_model=ProductOut)
async def get_product(
    product_id: str,
    db: DbSession,
    business_id: BusinessId,
):
    """Get a single product by ID."""
    try:
        product_uuid = uuid.UUID(product_id)
        business_uuid = uuid.UUID(business_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid ID format") from exc

    result = await db.execute(
        select(Product).where(
            Product.id == product_uuid,
            Product.business_id == business_uuid,
        )
    )
    product = result.scalar_one_or_none()
    
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    return ProductOut(
        id=str(product.id),
        business_id=str(product.business_id),
        name=product.name,
        description=product.description,
        original_url=product.original_url,
        price=product.price,
        price_numeric=product.price_numeric,
        currency=product.currency,
        sku=product.sku,
        stock_status=product.stock_status,
        stock_quantity=product.stock_quantity,
        variants=product.variants,
        category=product.category,
        created_at=product.created_at,
        updated_at=product.updated_at,
    )


@router.patch("/{product_id}", response_model=ProductOut)
async def update_product(
    product_id: str,
    payload: ProductUpdate,
    db: DbSession,
    business_id: BusinessId,
):
    """Update a product."""
    try:
        product_uuid = uuid.UUID(product_id)
        business_uuid = uuid.UUID(business_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid ID format") from exc

    result = await db.execute(
        select(Product).where(
            Product.id == product_uuid,
            Product.business_id == business_uuid,
        )
    )
    product = result.scalar_one_or_none()
    
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    # Update only provided fields
    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(product, field, value)
    
    await db.commit()
    await db.refresh(product)
    
    return ProductOut(
        id=str(product.id),
        business_id=str(product.business_id),
        name=product.name,
        description=product.description,
        original_url=product.original_url,
        price=product.price,
        price_numeric=product.price_numeric,
        currency=product.currency,
        sku=product.sku,
        stock_status=product.stock_status,
        stock_quantity=product.stock_quantity,
        variants=product.variants,
        category=product.category,
        created_at=product.created_at,
        updated_at=product.updated_at,
    )


@router.delete("/{product_id}")
async def delete_product(
    product_id: str,
    db: DbSession,
    business_id: BusinessId,
    qdrant: Qdrant,
):
    """Delete a product."""
    try:
        product_uuid = uuid.UUID(product_id)
        business_uuid = uuid.UUID(business_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid ID format") from exc

    result = await db.execute(
        select(Product).where(
            Product.id == product_uuid,
            Product.business_id == business_uuid,
        )
    )
    product = result.scalar_one_or_none()
    
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    # Delete from vector DB
    await qdrant.delete_product(business_id=business_id, product_id=product_id)
    
    # Delete from database
    await db.delete(product)
    await db.commit()
    
    return {"deleted": True, "product_id": product_id}


@router.post("/search", response_model=ProductSearchResponse)
async def search_products(
    payload: ProductSearchRequest,
    business_id: BusinessId,
    rag: Rag,
):
    """Semantic search for products."""
    results = await rag.search_products(
        business_id=business_id,
        query=payload.query,
        limit=payload.limit,
        stock_status=payload.stock_status,
        price_min=payload.price_min,
        price_max=payload.price_max,
        category=payload.category,
    )
    
    # Convert to response format
    search_results = []
    for r in results:
        search_results.append(ProductSearchResult(
            product=ProductOut(
                id=r.get("product_id", ""),
                business_id=business_id,
                name=r.get("name", ""),
                description=r.get("description"),
                original_url=r.get("original_url"),
                price=r.get("price"),
                price_numeric=r.get("price_numeric"),
                currency=r.get("currency", "BDT"),
                sku=r.get("sku"),
                stock_status=r.get("stock_status", "in_stock"),
                stock_quantity=r.get("stock_quantity"),
                variants=r.get("variants"),
                category=r.get("category"),
                created_at=r.get("created_at"),
                updated_at=r.get("updated_at"),
            ),
            score=r.get("score", 0.0),
        ))
    
    return ProductSearchResponse(
        results=search_results,
        total=len(search_results),
    )
