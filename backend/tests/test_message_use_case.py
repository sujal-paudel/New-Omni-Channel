import unittest

from app.entities.conversation import Channel, Conversation
from app.entities.message import Message, MessageDirection, MessageType
from app.use_cases.messages import MessageUseCase


class ConversationRepository:
    def __init__(self, conversation: Conversation) -> None:
        self.conversation = conversation

    async def get(self, entity_id: str) -> Conversation | None:
        return self.conversation if self.conversation.id == entity_id else None

    async def update(
        self, entity_id: str, changes: dict[str, object]
    ) -> Conversation:
        self.conversation = self.conversation.model_copy(update=changes)
        return self.conversation


class MessageRepository:
    def __init__(self, initial: list[Message] | None = None) -> None:
        self.messages = initial or []

    async def create(self, message: Message) -> Message:
        self.messages.append(message)
        return message

    async def update(
        self, entity_id: str, changes: dict[str, object]
    ) -> Message:
        for index, message in enumerate(self.messages):
            if message.id == entity_id:
                updated = message.model_copy(update=changes)
                self.messages[index] = updated
                return updated
        raise AssertionError(f"Unknown message: {entity_id}")

    async def list(
        self,
        filters: dict[str, object] | None = None,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Message]:
        filters = filters or {}
        matching = [
            message
            for message in self.messages
            if all(getattr(message, key) == value for key, value in filters.items())
        ]
        return matching[offset : offset + limit]


class RealtimeGateway:
    def __init__(self) -> None:
        self.broadcast_events: list[dict[str, object]] = []
        self.client_events: list[tuple[str, dict[str, object]]] = []

    async def broadcast(
        self, event: dict[str, object], client_ids: set[str] | None = None
    ) -> None:
        self.broadcast_events.append(event)

    async def send_to_client(
        self, client_id: str, event: dict[str, object]
    ) -> bool:
        self.client_events.append((client_id, event))
        return True


class ChannelDispatcher:
    async def send(self, conversation: Conversation, message: Message) -> str:
        return "provider-message-id"


class MessageUseCaseTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.conversation = Conversation(
            id="conversation-1",
            customer_id="customer-1",
            channel=Channel.LIVECHAT,
        )
        self.conversations = ConversationRepository(self.conversation)
        self.messages = MessageRepository()
        self.realtime = RealtimeGateway()
        self.use_case = MessageUseCase(
            messages=self.messages,  # type: ignore[arg-type]
            conversations=self.conversations,  # type: ignore[arg-type]
            realtime=self.realtime,
            channel_dispatcher=ChannelDispatcher(),
        )

    async def test_create_livechat_message_does_not_reference_read_state(self) -> None:
        message = await self.use_case.create(
            self.conversation.id,
            content="Hello",
            message_type=MessageType.TEXT,
            attachment_url=None,
        )

        self.assertEqual(message.content, "Hello")
        self.assertEqual(message.provider_message_id, "provider-message-id")
        self.assertTrue(
            any(
                event.get("event") == "new_message"
                for event in self.realtime.broadcast_events
            )
        )

    async def test_mark_read_notifies_livechat_visitor(self) -> None:
        incoming = Message(
            conversation_id=self.conversation.id,
            channel=Channel.LIVECHAT,
            direction=MessageDirection.INBOUND,
            content="Hello",
            read=False,
        )
        self.messages.messages.append(incoming)

        changed = await self.use_case.mark_read(self.conversation.id)

        self.assertEqual([incoming.id], [message.id for message in changed])
        self.assertEqual(
            self.realtime.client_events[0][0],
            f"livechat:{self.conversation.id}",
        )
        self.assertEqual(
            self.realtime.client_events[0][1]["event"], "read_receipt"
        )
