from datetime import datetime

from pydantic import Field

from app.entities.base import Entity


class RefreshToken(Entity):
    user_id: str = Field(min_length=1)
    token_hash: str = Field(repr=False, min_length=1)
    expires_at: datetime
    revoked_at: datetime | None = None
