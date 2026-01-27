from __future__ import annotations

from pydantic import BaseModel, Field


class BusinessRegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    website_url: str | None = Field(default=None, max_length=500)


class BusinessRegisterOut(BaseModel):
    id: str
    name: str
    website_url: str | None
    api_key: str


class TokenIn(BaseModel):
    api_key: str = Field(min_length=10, max_length=256)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
