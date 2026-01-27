"""Message Bridge - AI-Powered Commerce Assistant Platform."""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import api_router
from app.core.config import get_settings
from app.core.logging import get_logger, request_id_ctx
from app.core.rate_limiter import RateLimitMiddleware
from app.db.init_db import init_db
from app.db.qdrant import ensure_qdrant_collection, get_qdrant_client

logger = get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    settings = get_settings()
    logger.info(f"Starting {settings.app_name} in {settings.environment} mode")

    # Initialize database
    await init_db()
    logger.info("Database initialized")

    # Initialize Qdrant (optional - app works without it)
    qdrant_client = get_qdrant_client()
    if qdrant_client:
        try:
            await ensure_qdrant_collection(qdrant_client)
            app.state.qdrant_client = qdrant_client
            logger.info("Qdrant collection ready")
        except Exception as e:
            logger.warning(f"Qdrant unavailable: {e}. Vector search features disabled.")
            app.state.qdrant_client = None
    else:
        logger.warning("Qdrant client not configured. Vector search features disabled.")
        app.state.qdrant_client = None

    # Shared HTTP client for external APIs
    app.state.http_client = httpx.AsyncClient(
        timeout=settings.gemini_timeout_seconds,
        limits=httpx.Limits(max_connections=100, max_keepalive_connections=20),
    )
    logger.info("HTTP client initialized")

    try:
        yield
    finally:
        logger.info("Shutting down...")
        await app.state.http_client.aclose()
        if app.state.qdrant_client:
            await app.state.qdrant_client.close()
        logger.info("Cleanup complete")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title="Message Bridge",
        description="AI-Powered Commerce Assistant for Instagram DM Automation",
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/docs" if settings.environment != "prod" else None,
        redoc_url="/redoc" if settings.environment != "prod" else None,
    )

    # CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if settings.environment != "prod" else [],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Rate limiting middleware
    app.add_middleware(RateLimitMiddleware)

    # Request ID middleware
    @app.middleware("http")
    async def add_request_id(request: Request, call_next):
        request_id = str(uuid.uuid4())[:8]
        request_id_ctx.set(request_id)
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response

    # Global exception handler
    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        logger.error(f"Unhandled exception: {exc}", exc_info=True)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal server error"},
        )

    # Include API routes
    app.include_router(api_router)

    # Health check endpoint
    @app.get("/health")
    async def health_check():
        """Health check endpoint."""
        return {
            "status": "healthy",
            "app": settings.app_name,
            "environment": settings.environment,
        }

    # Root endpoint
    @app.get("/")
    async def root():
        """Root endpoint."""
        return {
            "app": "Message Bridge",
            "version": "1.0.0",
            "docs": "/docs",
        }

    return app


# Create the application instance
app = create_app()
