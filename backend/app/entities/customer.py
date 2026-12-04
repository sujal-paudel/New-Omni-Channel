from datetime import datetime

from pydantic import EmailStr, Field

from app.entities.base import Entity


class Customer(Entity):
    name: str = Field(min_length=1, max_length=255)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=32)
    external_ids: dict[str, str] = Field(default_factory=dict)
    deleted: bool = False
    deleted_at: datetime | None = None


class LiveChatVisitor(Entity):
    name: str = Field(min_length=1, max_length=255)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=32)