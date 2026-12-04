from functools import lru_cache

from app.adapters.rushdb_repo import (
    AttachmentsRepository,
    AuditLogsRepository,
    ConversationsRepository,
    CustomersRepository,
    CustomerChannelsRepository,
    MessagesRepository,
    RefreshTokensRepository,
    RushDBClientProvider,
    CustomerTagsRepository,
    IntegrationSettingsRepository,
    TagsRepository,
    UsersRepository,
)
from app.config import get_settings
from app.services.jwt_service import JWTService
from app.services.cloudinary_service import CloudinaryService
from app.services.customer_merge_service import CustomerMergeService
from app.services.channel_dispatcher import ChannelDispatcher
from app.services.instagram_service import InstagramService
from app.services.messenger_service import MessengerService
from app.services.websocket_service import WebSocketManager
from app.use_cases.auth import AuthUseCase
from app.use_cases.attachments import AttachmentUseCase
from app.use_cases.conversations import ConversationUseCase
from app.use_cases.customers import CustomerUseCase
from app.use_cases.messages import MessageUseCase
from app.use_cases.livechat import LiveChatUseCase
from app.use_cases.integrations import MetaWebhookUseCase
from app.use_cases.integration_settings import IntegrationSettingsUseCase
from app.use_cases.tags import TagUseCase


@lru_cache
def get_rushdb_provider() -> RushDBClientProvider:
    return RushDBClientProvider(get_settings())


@lru_cache
def get_auth_use_case() -> AuthUseCase:
    settings = get_settings()
    provider = get_rushdb_provider()
    return AuthUseCase(
        users=UsersRepository(provider),
        refresh_tokens=RefreshTokensRepository(provider),
        audit_logs=AuditLogsRepository(provider),
        jwt_service=JWTService(settings),
        settings=settings,
    )


@lru_cache
def get_websocket_manager() -> WebSocketManager:
    return WebSocketManager()


@lru_cache
def get_message_use_case() -> MessageUseCase:
    settings = get_settings()
    provider = get_rushdb_provider()
    return MessageUseCase(
        messages=MessagesRepository(provider),
        conversations=ConversationsRepository(provider),
        realtime=get_websocket_manager(),
        channel_dispatcher=ChannelDispatcher(
            customer_channels=CustomerChannelsRepository(provider),
            integration_settings=IntegrationSettingsRepository(provider),
            instagram=InstagramService(settings),
            messenger=MessengerService(settings),
            realtime=get_websocket_manager(),
        ),
    )


@lru_cache
def get_customer_use_case() -> CustomerUseCase:
    return CustomerUseCase(CustomersRepository(get_rushdb_provider()))


@lru_cache
def get_conversation_use_case() -> ConversationUseCase:
    provider = get_rushdb_provider()
    return ConversationUseCase(
        conversations=ConversationsRepository(provider),
        customers=CustomersRepository(provider),
    )


@lru_cache
def get_attachment_use_case() -> AttachmentUseCase:
    settings = get_settings()
    return AttachmentUseCase(
        attachments=AttachmentsRepository(get_rushdb_provider()),
        cloudinary=CloudinaryService(settings),
    )


@lru_cache
def get_livechat_use_case() -> LiveChatUseCase:
    settings = get_settings()
    provider = get_rushdb_provider()
    return LiveChatUseCase(
        customers=get_customer_use_case(),
        conversations=get_conversation_use_case(),
        jwt_service=JWTService(settings),
        settings=settings,
    )


@lru_cache
def get_tag_use_case() -> TagUseCase:
    provider = get_rushdb_provider()
    return TagUseCase(
        tags=TagsRepository(provider),
        customer_tags=CustomerTagsRepository(provider),
        customers=CustomersRepository(provider),
    )


@lru_cache
def get_meta_webhook_use_case() -> MetaWebhookUseCase:
    provider = get_rushdb_provider()
    return MetaWebhookUseCase(
        settings=get_settings(),
        customers=get_customer_use_case(),
        conversations=get_conversation_use_case(),
        messages=get_message_use_case(),
        customer_channels=CustomerChannelsRepository(provider),
        message_records=MessagesRepository(provider),
        integration_settings=IntegrationSettingsRepository(provider),
    )


@lru_cache
def get_integration_settings_use_case() -> IntegrationSettingsUseCase:
    return IntegrationSettingsUseCase(
        repository=IntegrationSettingsRepository(get_rushdb_provider()),
        settings=get_settings(),
    )


@lru_cache
def get_customer_merge_service() -> CustomerMergeService:
    provider = get_rushdb_provider()
    return CustomerMergeService(
        customers=CustomersRepository(provider),
        channels=CustomerChannelsRepository(provider),
        conversations=ConversationsRepository(provider),
        customer_tags=CustomerTagsRepository(provider),
    )
