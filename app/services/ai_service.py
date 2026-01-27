from __future__ import annotations

from typing import Any

import httpx

from app.core.config import get_settings


class GeminiAIService:
    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._settings = get_settings()
        self._client = client

    def _url(self, path: str) -> str:
        # Gemini REST API (Generative Language) base.
        return f"https://generativelanguage.googleapis.com/v1beta/{path}?key={self._settings.gemini_api_key}"

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            return httpx.AsyncClient(timeout=self._settings.gemini_timeout_seconds)
        return self._client

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        url = self._url(f"{self._settings.gemini_embedding_model}:batchEmbedContents")
        body: dict[str, Any] = {
            "requests": [
                {
                    "model": self._settings.gemini_embedding_model,
                    "content": {"parts": [{"text": t}]},
                }
                for t in texts
            ]
        }

        client = self._get_client()
        created_here = self._client is None
        try:
            resp = await client.post(url, json=body)
            resp.raise_for_status()
            data = resp.json()
            embeddings: list[list[float]] = []
            for item in data.get("embeddings", []):
                # { "values": [...] }
                embeddings.append(item.get("values") or [])
            return embeddings
        finally:
            if created_here:
                await client.aclose()

    async def generate_answer(
        self,
        *,
        system_prompt: str,
        user_message: str,
        context_blocks: list[str],
    ) -> str:
        url = self._url(f"{self._settings.gemini_chat_model}:generateContent")

        context_text = "\n\n".join(context_blocks).strip()
        if context_text:
            user_text = f"Context:\n{context_text}\n\nUser message:\n{user_message}"
        else:
            user_text = f"Context:\n(none)\n\nUser message:\n{user_message}"

        body: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_text}]}],
            "generationConfig": {"temperature": 0.2},
        }

        client = self._get_client()
        created_here = self._client is None
        try:
            resp = await client.post(url, json=body)
            resp.raise_for_status()
            data = resp.json()

            # candidates[0].content.parts[*].text
            candidates = data.get("candidates") or []
            if not candidates:
                return ""
            content = (candidates[0] or {}).get("content") or {}
            parts = content.get("parts") or []
            texts: list[str] = []
            for p in parts:
                t = p.get("text")
                if t:
                    texts.append(t)
            return "".join(texts).strip()
        finally:
            if created_here:
                await client.aclose()
