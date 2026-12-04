import hashlib
import hmac
from typing import Protocol

from app.adapters.instagram_adapters import InstagramWebhookAdapter
from app.adapters.meta_webhook import ProviderInboundMessage
from app.adapters.messenger_adapters import MessengerWebhookAdapter
from app.config import Settings
from app.entities.conversation import Channel, ConversationStatus
from app.entities.customer import Customer
from app.entities.customer_channel import CustomerChannel
from app.entities.integration_setting import IntegrationSetting
from app.entities.message import Message, MessageDirection
from app.use_cases.conversations import ConversationUseCase
from app.use_cases.customers import CustomerUseCase
from app.use_cases.messages import MessageUseCase
from app.use_cases.ports import Repository


class WebhookAdapter(Protocol):
    def parse(self, payload: object) -> list[ProviderInboundMessage]: ...


class MetaWebhookUseCase:
    def __init__(
        self,
        settings: Settings,
        customers: CustomerUseCase,
        conversations: ConversationUseCase,
        messages: MessageUseCase,
        customer_channels: Repository[CustomerChannel],
        message_records: Repository[Message],
        integration_settings: Repository[IntegrationSetting],
    ) -> None:
        self._settings = settings
        self._customers = customers
        self._conversations = conversations
        self._messages = messages
        self._customer_channels = customer_channels
        self._message_records = message_records
        self._integration_settings = integration_settings
        self._adapters: dict[Channel, WebhookAdapter] = {
            Channel.INSTAGRAM: InstagramWebhookAdapter(),
            Channel.MESSENGER: MessengerWebhookAdapter(),
        }

    def verify_signature(self, payload: bytes, signature: str | None) -> bool:
        secret = self._settings.meta_app_secret
        if (
            secret is None
            or signature is None
            or not signature.startswith("sha256=")
        ):
            return False
        expected = hmac.new(
            secret.get_secret_value().encode("utf-8"),
            payload,
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, signature.removeprefix("sha256="))

    async def process(self, channel: Channel, payload: object) -> int:
        setting = await self._integration_settings.find_one(
            {"channel": channel.value}
        )
        if setting is not None and not setting.enabled:
            return 0
        adapter = self._adapters[channel]
        events = adapter.parse(payload)
        processed = 0
        for inbound in events:
            if inbound.message_id and await self._message_records.find_one(
                {"provider_message_id": inbound.message_id}
            ):
                continue
            link = await self._customer_channels.find_one(
                {"channel": channel.value, "external_id": inbound.sender_id}
            )
            if link is None:
                customer = await self._customers.create(
                    Customer(
                        name=inbound.sender_id,
                        external_ids={channel.value: inbound.sender_id},
                    )
                )
                link = await self._customer_channels.create(
                    CustomerChannel(
                        customer_id=customer.id,
                        channel=channel,
                        external_id=inbound.sender_id,
                    )
                )

            conversations = await self._conversations.list(
                customer_id=link.customer_id,
                channel=channel,
                status=ConversationStatus.OPEN,
                limit=1,
            )
            conversation = conversations[0] if conversations else None
            if conversation is None:
                conversation = await self._conversations.create(
                    link.customer_id, channel
                )
            await self._messages.create(
                conversation.id,
                content=inbound.content,
                message_type=inbound.message_type,
                attachment_url=inbound.attachment_url,
                direction=MessageDirection.INBOUND,
                provider_message_id=inbound.message_id,
                created_at=inbound.created_at,
            )
            processed += 1
        return processed