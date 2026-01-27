"""Instagram webhook API routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import select

from app.api.dependencies import DbSession, Rag
from app.core.logging import get_logger
from app.models.business import Business
from app.services.instagram import InstagramService

logger = get_logger()
router = APIRouter()


class WebhookPayload(BaseModel):
    """Instagram webhook payload."""
    
    object: str
    entry: list[dict]


@router.get("/webhook")
async def verify_webhook(
    hub_mode: str = Query(alias="hub.mode", default=""),
    hub_verify_token: str = Query(alias="hub.verify_token", default=""),
    hub_challenge: str = Query(alias="hub.challenge", default=""),
):
    """
    Verify Meta webhook subscription.
    Meta sends a GET request with verification parameters.
    """
    instagram = InstagramService()
    challenge = instagram.verify_webhook(
        mode=hub_mode,
        token=hub_verify_token,
        challenge=hub_challenge,
    )
    
    if challenge:
        return int(challenge)
    
    raise HTTPException(status_code=403, detail="Verification failed")


@router.post("/webhook")
async def receive_webhook(
    request: Request,
    db: DbSession,
    rag: Rag,
):
    """
    Receive Instagram DM webhook events.
    Processes incoming messages and sends AI-generated responses.
    """
    # Get raw body for signature verification
    body = await request.body()
    
    # Verify signature (optional but recommended)
    signature = request.headers.get("X-Hub-Signature-256", "")
    instagram = InstagramService(client=request.app.state.http_client)
    
    if signature and not instagram.verify_signature(body, signature):
        logger.warning("Invalid webhook signature")
        raise HTTPException(status_code=403, detail="Invalid signature")
    
    # Parse payload
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")
    
    # Extract messaging events
    events = instagram.parse_webhook_payload(payload)
    
    if not events:
        # No messaging events, just acknowledge
        return {"status": "ok", "events_processed": 0}
    
    processed = 0
    
    for event in events:
        sender_id = event["sender_id"]
        recipient_id = event["recipient_id"]
        message_text = event["message_text"]
        
        logger.info(f"Processing message from {sender_id}: {message_text[:50]}...")
        
        # Find business by Instagram ID (recipient)
        # In production, you'd have a mapping of Instagram Page IDs to business IDs
        # For now, we'll try to find a business and use it
        result = await db.execute(select(Business).limit(1))
        business = result.scalar_one_or_none()
        
        if not business:
            logger.warning("No business found to handle webhook")
            continue
        
        try:
            # Generate AI response using RAG
            answer, conversation_id = await rag.chat(
                db=db,
                business_id=str(business.id),
                message=message_text,
                instagram_user_id=sender_id,
            )
            
            # Send response back via Instagram
            send_result = await instagram.send_message(
                recipient_id=sender_id,
                message=answer,
            )
            
            if "error" in send_result:
                logger.error(f"Failed to send response: {send_result['error']}")
            else:
                processed += 1
                logger.info(f"Response sent to {sender_id}")
                
        except Exception as e:
            logger.error(f"Error processing message: {e}")
    
    return {"status": "ok", "events_processed": processed}


@router.post("/test")
async def test_webhook(
    db: DbSession,
    rag: Rag,
    request: Request,
):
    """
    Test endpoint simulating an Instagram webhook.
    Use this for development/testing without actual Instagram integration.
    """
    payload = await request.json()
    
    sender_id = payload.get("sender_id", "test_user_123")
    message = payload.get("message", "Hello, what products do you have?")
    business_id = payload.get("business_id")
    
    if not business_id:
        # Get first business
        result = await db.execute(select(Business).limit(1))
        business = result.scalar_one_or_none()
        if not business:
            raise HTTPException(status_code=404, detail="No business found")
        business_id = str(business.id)
    
    # Generate response
    answer, conversation_id = await rag.chat(
        db=db,
        business_id=business_id,
        message=message,
        instagram_user_id=sender_id,
    )
    
    return {
        "sender_id": sender_id,
        "message": message,
        "response": answer,
        "conversation_id": conversation_id,
    }
