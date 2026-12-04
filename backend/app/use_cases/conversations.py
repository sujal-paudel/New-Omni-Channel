from app.entities.conversation import Channel, Conversation, ConversationStatus
from app.entities.customer import Customer
from app.entities.errors import EntityNotFoundError
from app.use_cases.ports import Repository


class ConversationUseCase:
    def __init__(
        self,
        conversations: Repository[Conversation],
        customers: Repository[Customer],
    ) -> None:
        self._conversations = conversations
        self._customers = customers

    async def list(
        self,
        *,
        customer_id: str | None = None,
        status: ConversationStatus | None = None,
        channel: Channel | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Conversation]:
        filters: dict[str, object] = {}
        if customer_id is not None:
            filters["customer_id"] = customer_id
        if status is not None:
            filters["status"] = status.value
        if channel is not None:
            filters["channel"] = channel.value
        return await self._conversations.list(
            filters, limit=limit, offset=offset
        )

    async def create(
        self, customer_id: str, channel: Channel
    ) -> Conversation:
        customer = await self._customers.get(customer_id)
        if customer is None or customer.deleted:
            raise EntityNotFoundError("Customer", customer_id)
        return await self._conversations.create(
            Conversation(customer_id=customer_id, channel=channel)
        )

    async def get(self, conversation_id: str) -> Conversation:
        conversation = await self._conversations.get(conversation_id)
        if conversation is None:
            raise EntityNotFoundError("Conversation", conversation_id)
        return conversation

    async def update_status(
        self, conversation_id: str, status: ConversationStatus
    ) -> Conversation:
        conversation = await self._conversations.get(conversation_id)
        if conversation is None:
            raise EntityNotFoundError("Conversation", conversation_id)
        return await self._conversations.update(
            conversation_id, {"status": status.value}
        )