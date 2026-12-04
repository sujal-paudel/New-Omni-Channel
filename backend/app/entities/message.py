from datetime import datetime
from enum import StrEnum

from pydantic import Field, model_validator

from app.entities.base import Entity
from app.entities.conversation import Channel


class MessageDirection(StrEnum):
    INBOUND = "inbound"
    OUTBOUND = "outbound"


class MessageType(StrEnum):
    TEXT = "text"
    IMAGE = "image"
    VIDEO = "video"
    FILE = "file"


class DeliveryStatus(StrEnum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"


class Message(Entity):
    conversation_id: str = Field(min_length=1)
    channel: Channel
    direction: MessageDirection
    type: MessageType = MessageType.TEXT
    content: str | None = None
    attachment_url: str | None = None
    read: bool = False
    deleted: bool = False
    deleted_at: datetime | None = None
    delivery_status: DeliveryStatus = DeliveryStatus.SENT
    provider_message_id: str | None = None

    @model_validator(mode="after")
    def validate_payload(self) -> "Message":
        if self.type == MessageType.TEXT and not (self.content and self.content.strip()):
            raise ValueError("Text messages require non-empty content")
        if self.type != MessageType.TEXT and not self.attachment_url:
            raise ValueError("Media messages require an attachment URL")
        return self