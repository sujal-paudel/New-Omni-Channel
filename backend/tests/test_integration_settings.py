import unittest

from pydantic import SecretStr

from app.config import Settings
from app.entities.conversation import Channel
from app.entities.integration_setting import IntegrationSetting
from app.use_cases.integration_settings import IntegrationSettingsUseCase


class IntegrationSettingsRepository:
    def __init__(self) -> None:
        self.settings: list[IntegrationSetting] = []

    async def list(
        self,
        filters: dict[str, object] | None = None,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[IntegrationSetting]:
        return self.settings[offset : offset + limit]

    async def find_one(
        self, filters: dict[str, object]
    ) -> IntegrationSetting | None:
        return next(
            (
                item
                for item in self.settings
                if item.channel.value == filters.get("channel")
            ),
            None,
        )

    async def create(self, setting: IntegrationSetting) -> IntegrationSetting:
        self.settings.append(setting)
        return setting

    async def update(
        self, entity_id: str, changes: dict[str, object]
    ) -> IntegrationSetting:
        for index, setting in enumerate(self.settings):
            if setting.id == entity_id:
                updated = setting.model_copy(update=changes)
                self.settings[index] = updated
                return updated
        raise AssertionError(f"Unknown integration setting: {entity_id}")


class IntegrationSettingsTests(unittest.IsolatedAsyncioTestCase):
    async def test_integrations_are_not_enabled_without_credentials(self) -> None:
        use_case = IntegrationSettingsUseCase(
            repository=IntegrationSettingsRepository(),  # type: ignore[arg-type]
            settings=Settings(_env_file=None),
        )

        with self.assertRaisesRegex(ValueError, "credentials"):
            await use_case.set_enabled(Channel.INSTAGRAM, True)

    async def test_configured_channel_status_never_contains_access_tokens(self) -> None:
        repository = IntegrationSettingsRepository()
        use_case = IntegrationSettingsUseCase(
            repository=repository,  # type: ignore[arg-type]
            settings=Settings(
                _env_file=None,
                meta_graph_api_version="v23.0",
                instagram_access_token=SecretStr("provider-secret"),
                instagram_account_id="instagram-account",
            ),
        )

        status = await use_case.set_enabled(Channel.INSTAGRAM, True)

        self.assertTrue(status.enabled)
        self.assertTrue(status.configured)
        self.assertEqual(status.account_id, "instagram-account")
        self.assertNotIn("provider-secret", status.model_dump_json())
