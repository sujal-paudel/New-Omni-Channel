from pydantic import BaseModel, SecretStr

from app.config import Settings
from app.entities.conversation import Channel
from app.entities.integration_setting import IntegrationSetting
from app.use_cases.ports import Repository


class IntegrationStatus(BaseModel):
    channel: Channel
    enabled: bool
    configured: bool
    account_id: str | None


class IntegrationSettingsUseCase:
    def __init__(
        self,
        repository: Repository[IntegrationSetting],
        settings: Settings,
    ) -> None:
        self._repository = repository
        self._settings = settings

    async def list(self) -> list[IntegrationStatus]:
        existing = await self._repository.list(limit=500)
        by_channel = {item.channel: item for item in existing}
        return [
            self._status(channel, by_channel.get(channel))
            for channel in Channel
        ]

    async def set_enabled(
        self, channel: Channel, enabled: bool
    ) -> IntegrationStatus:
        account_id = self._account_id(channel)
        configured = self._is_configured(channel)
        if enabled and not configured:
            raise ValueError(
                f"Configure {channel.value} credentials in the backend environment first"
            )

        current = await self._repository.find_one({"channel": channel.value})
        if current is None:
            current = await self._repository.create(
                IntegrationSetting(
                    channel=channel,
                    enabled=enabled,
                    account_id=account_id,
                )
            )
        else:
            current = await self._repository.update(
                current.id,
                {"enabled": enabled, "account_id": account_id},
            )
        return self._status(channel, current)

    def _status(
        self, channel: Channel, setting: IntegrationSetting | None
    ) -> IntegrationStatus:
        return IntegrationStatus(
            channel=channel,
            enabled=(
                setting.enabled
                if setting is not None
                else self._is_configured(channel)
            ),
            configured=self._is_configured(channel),
            account_id=self._account_id(channel),
        )

    def _is_configured(self, channel: Channel) -> bool:
        if channel == Channel.INSTAGRAM:
            return bool(
                self._secret_value(self._settings.instagram_access_token)
                and self._settings.instagram_account_id
                and self._settings.meta_graph_api_version
            )
        if channel == Channel.MESSENGER:
            return bool(
                self._secret_value(self._settings.messenger_page_access_token)
                and self._settings.messenger_page_id
                and self._settings.meta_graph_api_version
            )
        return self._secret_value(self._settings.jwt_secret_key) is not None

    def _account_id(self, channel: Channel) -> str | None:
        if channel == Channel.INSTAGRAM:
            return self._settings.instagram_account_id
        if channel == Channel.MESSENGER:
            return self._settings.messenger_page_id
        return None

    @staticmethod
    def _secret_value(secret: SecretStr | None) -> str | None:
        if secret is None:
            return None
        value = secret.get_secret_value()
        return value if value.strip() else None
