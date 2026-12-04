from datetime import datetime
from enum import StrEnum

from pydantic import Field

from app.entities.base import Entity


class Channel(StrEnum):
    INSTAGRAM = "instagram"
    MESSENGER = "messenger"
    LIVECHAT = "livechat"


class ConversationStatus(StrEnum):
    OPEN = "open"
    PENDING = "pending"
    CLOSED = "closed"


class Conversation(Entity):
    customer_id: str = Field(min_length=1)
    channel: Channel
    status: ConversationStatus = ConversationStatus.OPEN
    assigned_to: str | None = None
    last_message_at: datetime | None = None
    unread_count: int = Field(default=0, ge=0)