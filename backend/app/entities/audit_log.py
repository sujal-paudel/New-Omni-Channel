from pydantic import Field

from app.entities.base import Entity


class AuditLog(Entity):
    actor_id: str | None = None
    action: str = Field(min_length=1, max_length=128)
    resource_type: str = Field(min_length=1, max_length=128)
    resource_id: str | None = None
