from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import legacy_main
from app.main import app
from app.modules.auth.models import UserRecord, UserRole

COMPANY = "bytecode-developers"


class ChatAutoReplyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.features = legacy_main.FeatureStore(Path(self.directory.name) / "features.json")
        self.features.update(COMPANY, {"ai_auto_reply_allowed": True})
        chats = [legacy_main.Conversation(id=item, company_id=COMPANY, name=item, email=item, channel="facebook",
                                          avatar="A", preview="", time="now") for item in ("one", "two")]
        self.patches = [
            patch.object(legacy_main, "feature_store", self.features),
            patch.object(legacy_main, "get_visible_conversation",
                         side_effect=lambda item, user: next(chat for chat in chats if chat.id == item)),
        ]
        for item in self.patches:
            item.start()
        self.previous_overrides = app.dependency_overrides.copy()
        self.sign_in(UserRole.MANAGER)
        self.client = TestClient(app)

    def tearDown(self) -> None:
        for item in self.patches:
            item.stop()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self.previous_overrides)
        self.directory.cleanup()

    def sign_in(self, role: UserRole, company_id: str = COMPANY) -> None:
        app.dependency_overrides[legacy_main._authenticated_user] = lambda: UserRecord(
            id="u", name="User", email="user@example.com", password_hash="unused", role=role,
            company_id=company_id, created_at=datetime.now(timezone.utc),
        )

    def switch_chat(self, chat: str, enabled: bool) -> int:
        return self.client.put(f"/api/conversations/{chat}/auto-reply", json={"enabled": enabled}).status_code

    def switch_all(self, enabled: bool) -> None:
        response = self.client.put(f"/api/features/{COMPANY}", json={"ai_auto_reply_enabled": enabled})
        self.assertEqual(response.status_code, 200)

    def overrides(self) -> dict[str, bool]:
        return self.features.get(COMPANY).ai_auto_reply_chats

    def test_chat_switch_changes_only_that_chat(self) -> None:
        self.assertEqual(self.switch_chat("one", True), 200)
        self.assertEqual(self.overrides(), {"one": True})
        self.assertFalse(self.features.get(COMPANY).ai_auto_reply_enabled)

        self.switch_all(True)
        self.assertEqual(self.switch_chat("two", False), 200)
        self.assertEqual(self.overrides(), {"two": False})

    def test_main_switch_applies_to_every_chat(self) -> None:
        self.switch_chat("one", True)
        self.switch_all(False)
        self.assertEqual(self.overrides(), {})

    def test_withdrawn_permission_clears_chat_switches(self) -> None:
        self.switch_chat("one", True)
        self.features.update(COMPANY, {"ai_auto_reply_allowed": False})
        self.assertEqual(self.overrides(), {})
        self.assertEqual(self.switch_chat("one", True), 403)

    def test_only_the_companys_managers_can_switch_a_chat(self) -> None:
        self.sign_in(UserRole.OPERATOR)
        self.assertEqual(self.switch_chat("one", True), 403)
        self.sign_in(UserRole.MANAGER, "another-company")
        self.assertEqual(self.switch_chat("one", True), 403)
        self.assertEqual(self.overrides(), {})


class AutoReplySendingTests(unittest.IsolatedAsyncioTestCase):
    async def test_chat_switch_decides_whether_a_reply_is_attempted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            features = legacy_main.FeatureStore(Path(directory) / "features.json")
            features.update(COMPANY, {"ai_auto_reply_allowed": True})
            features.update(COMPANY, {"ai_auto_reply_enabled": True})
            features.set_chat_auto_reply(COMPANY, "quiet", False)
            chat = legacy_main.Conversation(id="quiet", company_id=COMPANY, name="A", email="a", channel="facebook",
                                            avatar="A", preview="", time="now")
            with patch.object(legacy_main, "feature_store", features), \
                    patch.object(legacy_main, "get_integration_service") as service:
                self.assertFalse(await legacy_main.auto_reply_to_conversation(chat))
                service.assert_not_called()
                service.return_value.connected_for.return_value = False
                self.assertFalse(await legacy_main.auto_reply_to_conversation(chat.model_copy(update={"id": "other"})))
                service.assert_called_once()


if __name__ == "__main__":
    unittest.main()
