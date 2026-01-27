from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # Application
    app_name: str = "Message Bridge"
    environment: Literal["local", "dev", "prod"] = "local"

    # PostgreSQL (async SQLAlchemy)
    database_url: str = Field(
        ...,
        description="PostgreSQL DSN using asyncpg, e.g. postgresql+asyncpg://user:pass@localhost:5432/db",
    )

    # JWT Authentication
    jwt_secret_key: str = Field(..., description="JWT signing secret")
    jwt_algorithm: str = "HS256"
    access_token_exp_minutes: int = 60 * 24

    # Qdrant Vector Database
    qdrant_url: str = Field(..., description="Qdrant URL, e.g. http://localhost:6333")
    qdrant_api_key: str | None = Field(default=None, description="Qdrant API key (optional)")
    qdrant_collection: str = "products"

    # Gemini AI
    gemini_api_key: str = Field(..., description="Google AI Studio / Gemini API key")
    gemini_embedding_model: str = "models/text-embedding-004"
    gemini_chat_model: str = "models/gemini-1.5-flash"
    gemini_embedding_dim: int = 768
    gemini_timeout_seconds: float = 30.0

    # RAG Configuration
    rag_top_k: int = 6
    rag_score_threshold: float = 0.5

    # Rate Limiting
    rate_limit_requests: int = Field(default=100, description="Max requests per window")
    rate_limit_window_seconds: int = Field(default=60, description="Rate limit window in seconds")

    # Instagram API
    instagram_app_id: str = Field(default="", description="Meta App ID for Instagram")
    instagram_app_secret: str = Field(default="", description="Meta App Secret")
    instagram_verify_token: str = Field(default="", description="Webhook verification token")
    instagram_access_token: str = Field(default="", description="Page/Business access token")

    # Scraper Configuration
    scraper_timeout_seconds: float = Field(default=30.0, description="HTTP timeout for scraping")
    scraper_max_products: int = Field(default=500, description="Maximum products to scrape per request")
    scraper_user_agent: str = Field(
        default="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
        description="User agent for scraping requests",
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Get cached application settings."""
    return Settings()
