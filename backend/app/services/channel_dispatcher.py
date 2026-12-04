import httpx

from app.entities.conversation import Channel, Conversation
from app.entities.errors import EntityNotFoundError
from app.entities.message import Message
from app.entities.customer_channel import CustomerChannel
from app.entities.integration_setting import IntegrationSetting
from app.services.instagram_service import InstagramService
from app.services.messenger_service import MessengerService
from app.use_cases.ports import (
    MessageDeliveryError,
    RealtimeGateway,
    Repository,
)


class ChannelDispatcher:
    def __init__(
        self,
        customer_channels: Repository[CustomerChannel],
        integration_settings: Repository[IntegrationSetting],
        instagram: InstagramService,
        messenger: MessengerService,
        realtime: RealtimeGateway,
    ) -> None:
        self._customer_channels = customer_channels
        self._integration_settings = integration_settings
        self._instagram = instagram
        self._messenger = messenger
        self._realtime = realtime

    async def send(
        self, conversation: Conversation, message: Message
    ) -> str | None:
        try:
            setting = await self._integration_settings.find_one(
                {"channel": conversation.channel.value}
            )
            if setting is not None and not setting.enabled:
                raise RuntimeError(
                    f"{conversation.channel.value} integration is disabled"
                )
            if conversation.channel == Channel.LIVECHAT:
                connected = await self._realtime.send_to_client(
                    self._livechat_client_id(conversation.id),
                    {
                        "event": "new_message",
                        "message": message.model_dump(mode="json"),
                    },
                )
                if not connected:
                    raise RuntimeError("Live Chat visitor is not connected")
                return None

            link = await self._customer_channels.find_one(
                {
                    "customer_id": conversation.customer_id,
                    "channel": conversation.channel.value,
                }
            )
            if link is None:
                raise EntityNotFoundError(
                    "CustomerChannel", conversation.customer_id
                )
            if conversation.channel == Channel.INSTAGRAM:
                return await self._instagram.send_message(link.external_id, message)
            if conversation.channel == Channel.MESSENGER:
                return await self._messenger.send_message(link.external_id, message)
            raise ValueError(f"Unsupported channel: {conversation.channel}")
        except (httpx.HTTPError, RuntimeError, ValueError, EntityNotFoundError) as error:
            raise MessageDeliveryError(
                f"Unable to deliver message through {conversation.channel.value}"
            ) from error

    @staticmethod
    def _livechat_client_id(conversation_id: str) -> str:
        return f"livechat:{conversation_id}"
