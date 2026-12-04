from datetime import datetime

from app.entities.base import utc_now
from app.entities.conversation import Channel, Conversation
from app.entities.errors import EntityNotFoundError
from app.entities.message import (
    DeliveryStatus,
    Message,
    MessageDirection,
    MessageType,
)
from app.use_cases.ports import (
    MessageDeliveryError,
    MessageSender,
    RealtimeGateway,
    Repository,
    SearchRepository,
)


class MessageUseCase:
    def __init__(
        self,
        messages: SearchRepository[Message],
        conversations: Repository[Conversation],
        realtime: RealtimeGateway,
        channel_dispatcher: MessageSender,
    ) -> None:
        self._messages = messages
        self._conversations = conversations
        self._realtime = realtime
        self._channel_dispatcher = channel_dispatcher

    async def list_for_conversation(
        self, conversation_id: str, *, limit: int = 100, offset: int = 0
    ) -> list[Message]:
        conversation = await self._conversations.get(conversation_id)
        if conversation is None:
            raise EntityNotFoundError("Conversation", conversation_id)
        return await self._messages.list(
            {"conversation_id": conversation_id, "deleted": False},
            limit=limit,
            offset=offset,
        )

    async def search(
        self,
        query: str,
        *,
        conversation_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Message]:
        filters: dict[str, object] = {"deleted": False}
        if conversation_id is not None:
            filters["conversation_id"] = conversation_id
        return await self._messages.search(
            query, filters, limit=limit, offset=offset
        )

    async def create(
        self,
        conversation_id: str,
        *,
        content: str | None,
        message_type: MessageType,
        attachment_url: str | None,
        direction: MessageDirection = MessageDirection.OUTBOUND,
        provider_message_id: str | None = None,
        created_at: datetime | None = None,
    ) -> Message:
        conversation = await self._conversations.get(conversation_id)
        if conversation is None:
            raise EntityNotFoundError("Conversation", conversation_id)
        message = await self._messages.create(
            Message(
                conversation_id=conversation_id,
                channel=conversation.channel,
                direction=direction,
                type=message_type,
                content=content,
                attachment_url=attachment_url,
                provider_message_id=provider_message_id,
                created_at=created_at or utc_now(),
                updated_at=created_at or utc_now(),
                delivery_status=(
                    DeliveryStatus.PENDING
                    if direction == MessageDirection.OUTBOUND
                    else DeliveryStatus.SENT
                ),
            )
        )
        if direction == MessageDirection.OUTBOUND:
            try:
                provider_message_id = await self._channel_dispatcher.send(
                    conversation, message
                )
            except MessageDeliveryError:
                await self._messages.update(
                    message.id, {"delivery_status": DeliveryStatus.FAILED}
                )
                raise
            message = await self._messages.update(
                message.id,
                {
                    "delivery_status": DeliveryStatus.SENT,
                    "provider_message_id": provider_message_id,
                },
            )
        await self._conversations.update(
            conversation_id,
            {
                "last_message_at": message.created_at,
                "unread_count": conversation.unread_count
                + int(direction == MessageDirection.INBOUND),
            },
        )
        await self._realtime.broadcast(
            {"event": "new_message", "message": message.model_dump(mode="json")}
        )
        if (
            direction == MessageDirection.INBOUND
            and conversation.channel == Channel.LIVECHAT
        ):
            await self._realtime.send_to_client(
                f"livechat:{conversation_id}",
                {"event": "new_message", "message": message.model_dump(mode="json")},
            )
        await self._realtime.broadcast(
            {
                "event": "conversation_updated",
                "conversation_id": conversation_id,
                "last_message_at": message.created_at.isoformat(),
            }
        )
        return message

    async def mark_read(
        self, conversation_id: str, message_id: str | None = None
    ) -> list[Message]:
        conversation = await self._conversations.get(conversation_id)
        if conversation is None:
            raise EntityNotFoundError("Conversation", conversation_id)
        filters: dict[str, object] = {
            "conversation_id": conversation_id,
            "deleted": False,
            "read": False,
        }
        if message_id is not None:
            filters["id"] = message_id
        changed: list[Message] = []
        while True:
            unread = await self._messages.list(filters, limit=500)
            if not unread:
                break
            for message in unread:
                updated = await self._messages.update(message.id, {"read": True})
                changed.append(updated)
            if message_id is not None:
                break
        if changed:
            unread_remaining = (
                await self._messages.list(
                    {
                        "conversation_id": conversation_id,
                        "deleted": False,
                        "read": False,
                    },
                    limit=500,
                )
                if message_id is not None
                else []
            )
            unread_count = (
                len(unread_remaining)
                if message_id is not None
                else 0
            )
            await self._conversations.update(
                conversation_id, {"unread_count": unread_count}
            )
            await self._realtime.broadcast(
                {
                    "event": "read_receipt",
                    "conversation_id": conversation_id,
                    "message_ids": [message.id for message in changed],
                    "read_at": utc_now().isoformat(),
                }
            )
            if conversation.channel == Channel.LIVECHAT:
                await self._realtime.send_to_client(
                    f"livechat:{conversation_id}",
                    {
                        "event": "read_receipt",
                        "conversation_id": conversation_id,
                        "message_ids": [message.id for message in changed],
                    },
                )
        return changed

    async def soft_delete(self, message_id: str) -> Message:
        deleted = await self._messages.soft_delete(message_id)
        await self._realtime.broadcast(
            {
                "event": "message_deleted",
                "message_id": deleted.id,
                "conversation_id": deleted.conversation_id,
            }
        )
        return deleted
