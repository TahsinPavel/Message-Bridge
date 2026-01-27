"""Gemini AI service for chat generation."""

from __future__ import annotations

from typing import Any

import httpx

from app.core.config import get_settings
from app.models.message import Message


class GeminiService:
    """Service for generating AI responses via Gemini API."""

    SYSTEM_PROMPT_TEMPLATE = """You are a professional, friendly sales assistant for {business_name}.
Your personality: Calm, helpful, knowledgeable, never pushy.

## Rules:
1. ONLY answer using the provided product context
2. NEVER make up prices, stock status, or product details
3. If information is missing, ask clarifying questions
4. If a product is out of stock, suggest similar alternatives from the context
5. Respond in the same language the customer uses (Bangla/English)
6. Keep responses concise and DM-friendly (2-3 sentences max)
7. Use emoji sparingly for friendliness 🛒

## Context awareness:
- Remember previous messages in this conversation
- Reference products by name, not technical IDs
- Be proactive in suggesting products based on customer needs"""

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._settings = get_settings()
        self._client = client

    def _url(self, path: str) -> str:
        """Build Gemini API URL."""
        return f"https://generativelanguage.googleapis.com/v1beta/{path}?key={self._settings.gemini_api_key}"

    def _get_client(self) -> httpx.AsyncClient:
        """Get or create HTTP client."""
        if self._client is None:
            return httpx.AsyncClient(timeout=self._settings.gemini_timeout_seconds)
        return self._client

    def _format_product_context(self, products: list[dict]) -> str:
        """Format product data for context injection."""
        if not products:
            return "(No products found matching the query)"

        blocks = []
        for i, p in enumerate(products, 1):
            lines = [f"[Product {i}]"]
            lines.append(f"Name: {p.get('name', 'Unknown')}")
            
            if p.get("price"):
                currency = p.get("currency", "BDT")
                lines.append(f"Price: {p['price']} {currency}")
            
            if p.get("description"):
                # Truncate long descriptions
                desc = p["description"][:300]
                if len(p["description"]) > 300:
                    desc += "..."
                lines.append(f"Description: {desc}")
            
            if p.get("variants"):
                variant_str = ", ".join(
                    f"{k}: {', '.join(v)}" for k, v in p["variants"].items()
                )
                lines.append(f"Variants: {variant_str}")
            
            stock = p.get("stock_status", "unknown")
            if stock == "out_of_stock":
                lines.append("⚠️ Currently OUT OF STOCK")
            elif stock == "limited":
                lines.append("⏳ Limited stock available")
            else:
                lines.append("✅ In Stock")
            
            if p.get("original_url"):
                lines.append(f"Link: {p['original_url']}")
            
            blocks.append("\n".join(lines))
        
        return "\n\n".join(blocks)

    def _format_conversation_history(self, messages: list[Message]) -> list[dict]:
        """Format conversation history for multi-turn chat."""
        history = []
        for msg in messages:
            role = "user" if msg.role == "user" else "model"
            history.append({
                "role": role,
                "parts": [{"text": msg.content}]
            })
        return history

    async def generate_response(
        self,
        *,
        business_name: str,
        user_message: str,
        product_context: list[dict],
        conversation_history: list[Message] | None = None,
    ) -> str:
        """Generate AI response with product context and conversation history."""
        url = self._url(f"{self._settings.gemini_chat_model}:generateContent")

        # Build system prompt
        system_prompt = self.SYSTEM_PROMPT_TEMPLATE.format(business_name=business_name)

        # Format product context
        context_text = self._format_product_context(product_context)

        # Build user message with context
        user_text = f"""## Available Products:
{context_text}

## Customer Message:
{user_message}"""

        # Build contents with conversation history
        contents = []
        if conversation_history:
            contents.extend(self._format_conversation_history(conversation_history))
        
        contents.append({
            "role": "user",
            "parts": [{"text": user_text}]
        })

        body: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
            "generationConfig": {
                "temperature": 0.3,
                "maxOutputTokens": 500,
                "topP": 0.9,
            },
        }

        client = self._get_client()
        created_here = self._client is None
        try:
            resp = await client.post(url, json=body)
            resp.raise_for_status()
            data = resp.json()

            candidates = data.get("candidates") or []
            if not candidates:
                return "I'm sorry, I couldn't process your request. Please try again."
            
            content = (candidates[0] or {}).get("content") or {}
            parts = content.get("parts") or []
            texts = [p.get("text", "") for p in parts if p.get("text")]
            
            return "".join(texts).strip() or "Please wait for a human assistant."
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
        """Legacy method for backward compatibility."""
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

            candidates = data.get("candidates") or []
            if not candidates:
                return ""
            content = (candidates[0] or {}).get("content") or {}
            parts = content.get("parts") or []
            texts = [p.get("text", "") for p in parts if p.get("text")]
            return "".join(texts).strip()
        finally:
            if created_here:
                await client.aclose()
