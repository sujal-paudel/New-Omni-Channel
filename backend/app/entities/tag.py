from datetime import datetime

from pydantic import Field

from app.entities.base import Entity


class Tag(Entity):
    name: str = Field(min_length=1, max_length=64)
    color: str = Field(default="#64748b", pattern=r"^#[0-9A-Fa-f]{6}$")


class CustomerTag(Entity):
    customer_id: str = Field(min_length=1)
    tag_id: str = Field(min_length=1)
    deleted: bool = False
    deleted_at: datetime | None = None
