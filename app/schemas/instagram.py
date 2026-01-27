"""Instagram webhook schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class MessagingEventSender(BaseModel):
    """Sender information in messaging event."""
    
    id: str


class MessagingEventRecipient(BaseModel):
    """Recipient information in messaging event."""
    
    id: str


class MessagingEventMessage(BaseModel):
    """Message content in messaging event."""
    
    mid: str = Field(description="Message ID")
    text: str | None = None


class MessagingEvent(BaseModel):
    """Single messaging event from webhook."""
    
    sender: MessagingEventSender
    recipient: MessagingEventRecipient
    timestamp: int
    message: MessagingEventMessage | None = None


class WebhookEntry(BaseModel):
    """Single entry in webhook payload."""
    
    id: str
    time: int
    messaging: list[MessagingEvent] = Field(default_factory=list)


class InstagramWebhookPayload(BaseModel):
    """Full Instagram webhook payload."""
    
    object: str
    entry: list[WebhookEntry] = Field(default_factory=list)


class SendMessageRequest(BaseModel):
    """Request to send a message via Instagram."""
    
    recipient_id: str
    message: str = Field(max_length=1000)


class SendMessageResponse(BaseModel):
    """Response from sending a message."""
    
    success: bool
    message_id: str | None = None
    error: str | None = None
