from app.entities.base import Entity
from app.entities.conversation import Channel


class IntegrationSetting(Entity):
    channel: Channel
    enabled: bool = False
    account_id: str | None = None
