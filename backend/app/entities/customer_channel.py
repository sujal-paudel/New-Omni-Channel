from pydantic import Field

from app.entities.base import Entity
from app.entities.conversation import Channel


class CustomerChannel(Entity):
    customer_id: str = Field(min_length=1)
    channel: Channel
    external_id: str = Field(min_length=1, max_length=255)
