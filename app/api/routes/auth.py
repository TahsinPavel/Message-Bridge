"""Authentication routes."""

from __future__ import annotations

import secrets

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.api.dependencies import DbSession
from app.core.security import create_access_token
from app.models.business import Business
from app.schemas.auth import BusinessRegisterIn, BusinessRegisterOut, TokenIn, TokenOut

router = APIRouter()


@router.post("/register", response_model=BusinessRegisterOut)
async def register_business(payload: BusinessRegisterIn, db: DbSession):
    """Register a new business and receive an API key."""
    api_key = secrets.token_urlsafe(32)
    business = Business(
        name=payload.name,
        website_url=payload.website_url,
        api_key=api_key,
    )
    db.add(business)
    await db.commit()
    await db.refresh(business)
    return BusinessRegisterOut(
        id=str(business.id),
        name=business.name,
        website_url=business.website_url,
        api_key=business.api_key,
    )


@router.post("/token", response_model=TokenOut)
async def issue_token(payload: TokenIn, db: DbSession):
    """Exchange API key for a JWT access token."""
    result = await db.execute(
        select(Business).where(Business.api_key == payload.api_key)
    )
    business = result.scalar_one_or_none()
    if not business:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid api_key",
        )
    token = create_access_token(
        subject=str(business.id),
        additional_claims={"business_id": str(business.id)},
    )
    return TokenOut(access_token=token)
