from datetime import timedelta
from dataclasses import dataclass

from app.config import Settings
from app.entities.conversation import Channel, Conversation
from app.entities.customer import Customer, LiveChatVisitor
from app.entities.errors import EntityNotFoundError
from app.use_cases.conversations import ConversationUseCase
from app.use_cases.customers import CustomerUseCase
from app.use_cases.ports import AuthTokenService


@dataclass(frozen=True)
class LiveChatSession:
    customer: Customer
    conversation: Conversation
    visitor_token: str


class LiveChatUseCase:
    def __init__(
        self,
        customers: CustomerUseCase,
        conversations: ConversationUseCase,
        jwt_service: AuthTokenService,
        settings: Settings,
    ) -> None:
        self._customers = customers
        self._conversations = conversations
        self._jwt = jwt_service
        self._settings = settings

    async def create_session(self, visitor: LiveChatVisitor) -> LiveChatSession:
        customer = await self._customers.create_live_chat_visitor(visitor)
        conversation = await self._conversations.create(
            customer.id, Channel.LIVECHAT
        )
        token = await self._jwt.issue(
            conversation.id,
            "visitor",
            timedelta(days=self._settings.refresh_token_days),
        )
        return LiveChatSession(customer, conversation, token.value)

    async def authenticate_visitor(
        self, conversation_id: str, token: str
    ) -> Conversation:
        claims = await self._jwt.decode(token, "visitor")
        if claims is None or claims.sub != conversation_id:
            raise PermissionError("Invalid Live Chat visitor token")
        conversation = await self._conversations.get(conversation_id)
        if conversation.channel != Channel.LIVECHAT:
            raise EntityNotFoundError("Conversation", conversation_id)
        return conversation
