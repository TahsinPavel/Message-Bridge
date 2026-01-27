"""Instagram API service for webhook handling and messaging."""

from __future__ import annotations

import hmac
import hashlib
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger()


class InstagramService:
    """Service for Instagram Messaging API integration."""

    GRAPH_API_BASE = "https://graph.facebook.com/v18.0"

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._settings = get_settings()
        self._client = client

    def _get_client(self) -> httpx.AsyncClient:
        """Get or create HTTP client."""
        if self._client is None:
            return httpx.AsyncClient(timeout=30.0)
        return self._client

    def verify_webhook(self, mode: str, token: str, challenge: str) -> str | None:
        """
        Verify Meta webhook subscription.
        Returns challenge string if valid, None otherwise.
        """
        if mode == "subscribe" and token == self._settings.instagram_verify_token:
            logger.info("Instagram webhook verified successfully")
            return challenge
        logger.warning(f"Webhook verification failed: mode={mode}")
        return None

    def verify_signature(self, payload: bytes, signature: str) -> bool:
        """Verify webhook payload signature from Meta."""
        if not signature.startswith("sha256="):
            return False
        
        expected_sig = signature[7:]  # Remove 'sha256=' prefix
        
        computed_sig = hmac.new(
            self._settings.instagram_app_secret.encode(),
            payload,
            hashlib.sha256,
        ).hexdigest()
        
        return hmac.compare_digest(computed_sig, expected_sig)

    def parse_webhook_payload(self, payload: dict[str, Any]) -> list[dict]:
        """
        Parse Instagram webhook payload and extract messaging events.
        Returns list of: {sender_id, recipient_id, message_text, timestamp}
        """
        events = []
        
        if payload.get("object") != "instagram":
            logger.warning(f"Unexpected webhook object type: {payload.get('object')}")
            return events
        
        for entry in payload.get("entry", []):
            for messaging in entry.get("messaging", []):
                sender_id = messaging.get("sender", {}).get("id")
                recipient_id = messaging.get("recipient", {}).get("id")
                timestamp = messaging.get("timestamp")
                
                message = messaging.get("message", {})
                message_text = message.get("text")
                message_id = message.get("mid")
                
                if sender_id and message_text:
                    events.append({
                        "sender_id": sender_id,
                        "recipient_id": recipient_id,
                        "message_text": message_text,
                        "message_id": message_id,
                        "timestamp": timestamp,
                    })
        
        return events

    async def send_message(
        self,
        recipient_id: str,
        message: str,
        page_access_token: str | None = None,
    ) -> dict[str, Any]:
        """
        Send a message via Instagram Messaging API.
        Returns API response or error dict.
        """
        token = page_access_token or self._settings.instagram_access_token
        if not token:
            logger.error("No Instagram access token configured")
            return {"error": "No access token configured"}
        
        url = f"{self.GRAPH_API_BASE}/me/messages"
        
        payload = {
            "recipient": {"id": recipient_id},
            "message": {"text": message},
        }
        
        client = self._get_client()
        created_here = self._client is None
        
        try:
            resp = await client.post(
                url,
                json=payload,
                params={"access_token": token},
            )
            
            data = resp.json()
            
            if resp.status_code != 200:
                logger.error(f"Instagram API error: {data}")
                return {"error": data}
            
            logger.info(f"Message sent to {recipient_id}")
            return data
            
        except Exception as e:
            logger.error(f"Failed to send Instagram message: {e}")
            return {"error": str(e)}
        finally:
            if created_here:
                await client.aclose()

    async def get_user_profile(
        self,
        user_id: str,
        page_access_token: str | None = None,
    ) -> dict[str, Any] | None:
        """
        Fetch Instagram user profile.
        Returns profile dict or None if unavailable.
        """
        token = page_access_token or self._settings.instagram_access_token
        if not token:
            return None
        
        url = f"{self.GRAPH_API_BASE}/{user_id}"
        
        client = self._get_client()
        created_here = self._client is None
        
        try:
            resp = await client.get(
                url,
                params={
                    "fields": "name,username",
                    "access_token": token,
                },
            )
            
            if resp.status_code == 200:
                return resp.json()
            return None
            
        except Exception as e:
            logger.warning(f"Failed to get user profile: {e}")
            return None
        finally:
            if created_here:
                await client.aclose()
