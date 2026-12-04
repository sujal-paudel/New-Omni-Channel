from __future__ import annotations

from threading import local
from time import monotonic, sleep
from typing import Generic, TypeVar

import anyio
from rushdb import RushDB
from rushdb.models.record import Record

from app.config import Settings, get_settings
from app.entities.attachment import Attachment
from app.entities.audit_log import AuditLog
from app.entities.base import Entity, utc_now
from app.entities.conversation import Conversation
from app.entities.customer import Customer
from app.entities.customer_channel import CustomerChannel
from app.entities.errors import EntityNotFoundError
from app.entities.integration_setting import IntegrationSetting
from app.entities.message import Message
from app.entities.refresh_token import RefreshToken
from app.entities.tag import CustomerTag, Tag
from app.entities.user import User
from app.use_cases.ports import SearchRepository

EntityType = TypeVar("EntityType", bound=Entity)


class RushDBClientProvider:
    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._thread_clients = local()

    def get(self) -> RushDB:
        client = getattr(self._thread_clients, "client", None)
        if client is None:
            api_key = self._settings.rushdb_api_key
            if api_key is None or not api_key.get_secret_value().strip():
                raise RuntimeError("RUSHDB_API_KEY must be configured to use RushDB")
            client = RushDB(
                api_key=api_key.get_secret_value(),
                url=self._settings.rushdb_url,
            )
            self._thread_clients.client = client
        return client

    async def ping(self) -> bool:
        return await anyio.to_thread.run_sync(lambda: self.get().ping())

    async def ensure_text_indexes(self) -> None:
        await anyio.to_thread.run_sync(self._ensure_text_indexes_sync)

    def _ensure_text_indexes_sync(self) -> None:
        client = self.get()
        targets = {("customers", "*"), ("messages", "*")}
        indexes = client.text_indexes.find().data
        existing = self._text_index_keys(indexes)
        for label, property_name in targets - existing:
            client.text_indexes.create(
                {
                    "label": label,
                    "property": property_name,
                    "name": f"omni_{label}_text",
                    "consistency": "immediate",
                }
            )
        deadline = monotonic() + 90
        while True:
            indexes = client.text_indexes.find().data
            ready = {
                (item.get("label"), item.get("property"))
                for item in indexes
                if isinstance(item, dict) and item.get("status") == "ready"
            }
            if targets.issubset(ready):
                return
            if monotonic() >= deadline:
                raise TimeoutError("RushDB text indexes did not become ready in 90 seconds")
            sleep(0.5)

    @staticmethod
    def _text_index_keys(indexes: object) -> set[tuple[object, object]]:
        if not isinstance(indexes, list):
            raise TypeError("RushDB text index listing must be a list")
        keys: set[tuple[object, object]] = set()
        for item in indexes:
            if isinstance(item, dict):
                keys.add((item.get("label"), item.get("property")))
        return keys


class RushDBRepository(SearchRepository[EntityType], Generic[EntityType]):
    def __init__(
        self,
        client_provider: RushDBClientProvider,
        label: str,
        entity_type: type[EntityType],
    ) -> None:
        self._client_provider = client_provider
        self._label = label
        self._entity_type = entity_type

    async def get(self, entity_id: str) -> EntityType | None:
        record = await anyio.to_thread.run_sync(self._find_record, {"id": entity_id})
        return self._to_entity(record) if record is not None else None

    async def find_one(self, filters: dict[str, object]) -> EntityType | None:
        record = await anyio.to_thread.run_sync(self._find_record, filters)
        return self._to_entity(record) if record is not None else None

    async def list(
        self,
        filters: dict[str, object] | None = None,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[EntityType]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        if offset < 0:
            raise ValueError("offset must not be negative")
        return await anyio.to_thread.run_sync(
            self._list_sync, filters or {}, limit, offset
        )

    async def search(
        self,
        query: str,
        filters: dict[str, object] | None = None,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[EntityType]:
        if not query.strip():
            return await self.list(filters, limit=limit, offset=offset)
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        if offset < 0:
            raise ValueError("offset must not be negative")
        return await anyio.to_thread.run_sync(
            self._search_sync, query, filters or {}, limit, offset
        )

    async def create(self, entity: EntityType) -> EntityType:
        return await anyio.to_thread.run_sync(self._create_sync, entity)

    async def update(
        self, entity_id: str, changes: dict[str, object]
    ) -> EntityType:
        if "id" in changes or "created_at" in changes:
            raise ValueError("id and created_at cannot be changed")
        return await anyio.to_thread.run_sync(self._update_sync, entity_id, changes)

    async def soft_delete(self, entity_id: str) -> EntityType:
        if "deleted" not in self._entity_type.model_fields:
            raise TypeError(
                f"{self._entity_type.__name__} does not support soft delete"
            )
        return await self.update(
            entity_id,
            {"deleted": True, "deleted_at": utc_now()},
        )

    def _find_record(self, filters: dict[str, object]) -> Record | None:
        return self._client_provider.get().records.find_one(
            {"labels": [self._label], "where": filters}
        )

    def _list_sync(
        self, filters: dict[str, object], limit: int, offset: int
    ) -> list[EntityType]:
        result = self._client_provider.get().records.find(
            {
                "labels": [self._label],
                "where": filters,
                "limit": limit,
                "skip": offset,
            }
        )
        return [self._to_entity(record) for record in result.data]

    def _search_sync(
        self,
        query: str,
        filters: dict[str, object],
        limit: int,
        offset: int,
    ) -> list[EntityType]:
        result = self._client_provider.get().records.text_search(
            {
                "query": query,
                "labels": [self._label],
                "where": filters,
                "limit": limit,
                "skip": offset,
            },
            wait_for_pending=2.0,
        )
        return [self._to_entity(record) for record in result.data]

    def _create_sync(self, entity: EntityType) -> EntityType:
        record = self._client_provider.get().records.create(
            self._label, entity.model_dump(mode="json")
        )
        return self._to_entity(record)

    def _update_sync(
        self, entity_id: str, changes: dict[str, object]
    ) -> EntityType:
        record = self._find_record({"id": entity_id})
        if record is None:
            raise EntityNotFoundError(self._entity_type.__name__, entity_id)
        current = self._entity_type.model_validate(record.fields)
        updated = self._entity_type.model_validate(
            {
                **current.model_dump(mode="python"),
                **changes,
                "updated_at": utc_now(),
            }
        )
        self._client_provider.get().records.update(
            record.id,
            updated.model_dump(mode="json"),
            label=self._label,
        )
        return updated

    def _to_entity(self, record: Record) -> EntityType:
        return self._entity_type.model_validate(record.fields)


class UsersRepository(RushDBRepository[User]):
    def __init__(self, client_provider: RushDBClientProvider) -> None:
        super().__init__(client_provider, "users", User)


class CustomersRepository(RushDBRepository[Customer]):
    def __init__(self, client_provider: RushDBClientProvider) -> None:
        super().__init__(client_provider, "customers", Customer)


class CustomerChannelsRepository(RushDBRepository[CustomerChannel]):
    def __init__(self, client_provider: RushDBClientProvider) -> None:
        super().__init__(client_provider, "customer_channels", CustomerChannel)


class ConversationsRepository(RushDBRepository[Conversation]):
    def __init__(self, client_provider: RushDBClientProvider) -> None:
        super().__init__(client_provider, "conversations", Conversation)


class MessagesRepository(RushDBRepository[Message]):
    def __init__(self, client_provider: RushDBClientProvider) -> None:
        super().__init__(client_provider, "messages", Message)


class AttachmentsRepository(RushDBRepository[Attachment]):
    def __init__(self, client_provider: RushDBClientProvider) -> None:
        super().__init__(client_provider, "attachments", Attachment)


class TagsRepository(RushDBRepository[Tag]):
    def __init__(self, client_provider: RushDBClientProvider) -> None:
        super().__init__(client_provider, "tags", Tag)


class CustomerTagsRepository(RushDBRepository[CustomerTag]):
    def __init__(self, client_provider: RushDBClientProvider) -> None:
        super().__init__(client_provider, "customer_tags", CustomerTag)


class RefreshTokensRepository(RushDBRepository[RefreshToken]):
    def __init__(self, client_provider: RushDBClientProvider) -> None:
        super().__init__(client_provider, "refresh_tokens", RefreshToken)


class IntegrationSettingsRepository(RushDBRepository[IntegrationSetting]):
    def __init__(self, client_provider: RushDBClientProvider) -> None:
        super().__init__(client_provider, "integration_settings", IntegrationSetting)


class AuditLogsRepository(RushDBRepository[AuditLog]):
    def __init__(self, client_provider: RushDBClientProvider) -> None:
        super().__init__(client_provider, "audit_logs", AuditLog)