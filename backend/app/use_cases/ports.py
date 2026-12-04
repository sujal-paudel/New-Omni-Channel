from datetime import datetime, timedelta
from typing import Literal, Protocol, TypeVar

from app.entities.base import Entity
from app.entities.conversation import Conversation
from app.entities.message import Message

EntityType = TypeVar("EntityType", bound=Entity)


class Repository(Protocol[EntityType]):
    async def get(self, entity_id: str) -> EntityType | None: ...

    async def find_one(self, filters: dict[str, object]) -> EntityType | None: ...

    async def list(
        self,
        filters: dict[str, object] | None = None,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[EntityType]: ...

    async def create(self, entity: EntityType) -> EntityType: ...

    async def update(
        self, entity_id: str, changes: dict[str, object]
    ) -> EntityType: ...

    async def soft_delete(self, entity_id: str) -> EntityType: ...


class SearchRepository(Repository[EntityType], Protocol[EntityType]):
    async def search(
        self,
        query: str,
        filters: dict[str, object] | None = None,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[EntityType]: ...


class IssuedToken(Protocol):
    value: str
    token_id: str
    expires_at: datetime


class TokenClaims(Protocol):
    sub: str
    jti: str


class AuthTokenService(Protocol):
    async def hash_password(self, password: str) -> str: ...

    async def verify_password(self, password: str, password_hash: str) -> bool: ...

    async def issue(
        self,
        subject: str,
        token_type: Literal["access", "refresh", "visitor"],
        lifetime: timedelta,
    ) -> IssuedToken: ...

    async def decode(
        self, token: str, expected_type: Literal["access", "refresh", "visitor"]
    ) -> TokenClaims | None: ...


class MessageSender(Protocol):
    async def send(
        self, conversation: Conversation, message: Message
    ) -> str | None: ...


class RealtimeGateway(Protocol):
    async def broadcast(
        self, event: dict[str, object], client_ids: set[str] | None = None
    ) -> None: ...

    async def send_to_client(
        self, client_id: str, event: dict[str, object]
    ) -> bool: ...


class MessageDeliveryError(RuntimeError):
    pass
