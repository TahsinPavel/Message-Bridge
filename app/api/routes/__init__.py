"""API routes package."""

from fastapi import APIRouter

from app.api.routes import auth, chat, ingest, instagram, products

api_router = APIRouter()

# Include all route modules
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(products.router, prefix="/products", tags=["products"])
api_router.include_router(ingest.router, prefix="/ingest", tags=["ingest"])
api_router.include_router(instagram.router, prefix="/instagram", tags=["instagram"])
api_router.include_router(chat.router, prefix="/chat", tags=["chat"])
