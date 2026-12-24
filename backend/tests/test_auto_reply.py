from __future__ import annotations

import tempfile
import unittest
import unittest.mock
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import legacy_main
from app.main import app
from app.modules.auth.models import UserRecord, UserRole
from app.core.ids import BYTECODE_COMPANY_ID

COMPANY = BYTECODE_COMPANY_ID


class ChatAutoReplyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.features = legacy_main.FeatureStore(Path(self.directory.name) / "features.json")
        self.features.update(COMPANY, {"ai_auto_reply_allowed": True})
        chats = [legacy_main.Conversation(id=item, company_id=COMPANY, name=item, email=item, channel="facebook",
                                          avatar="A", preview="") for item in ("one", "two")]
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
                                            avatar="A", preview="",
                                            messages=[legacy_main.Message(id="m", conversation_id="quiet", text="hi",
                                                                          author="customer", created_at=datetime.now(timezone.utc))])
            with patch.object(legacy_main, "feature_store", features), \
                    patch.object(legacy_main, "get_integration_service") as service:
                self.assertFalse(await legacy_main.auto_reply_to_conversation(chat))
                service.assert_not_called()
                service.return_value.connected_for.return_value = False
                self.assertFalse(await legacy_main.auto_reply_to_conversation(chat.model_copy(update={"id": "other"})))
                service.assert_called_once()



class AutoReplyGuardTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        legacy_main._answered.clear()
        self.integration = unittest.mock.MagicMock()
        self.integration.connected_for.return_value = True
        self.integration.send_message = unittest.mock.AsyncMock(return_value="sent-1")
        self.features = legacy_main.MerchantFeatures(company_id=COMPANY, ai_auto_reply_enabled=True)

    def chat(self, *messages: legacy_main.Message) -> legacy_main.Conversation:
        return legacy_main.Conversation(
            id="c", company_id=COMPANY, name="N", email="e", channel="whatsapp", avatar="N", preview="",
            messages=list(messages),
        )

    @staticmethod
    def msg(id: str, author: str, ai: bool = False, at: str | None = None) -> legacy_main.Message:
        return legacy_main.Message(
            id=id, conversation_id="c", text="hi", author=author, ai_generated=ai,
            created_at=at or datetime.now(timezone.utc).isoformat(),
        )

    async def run_reply(self, chat: legacy_main.Conversation, generate=None) -> bool:
        generate = generate or unittest.mock.AsyncMock(return_value=legacy_main.AIReplyResponse(text="Hello"))
        self.generate = generate
        with (
            patch.object(legacy_main.feature_store, "get", return_value=self.features),
            patch.object(legacy_main, "get_integration_service", return_value=self.integration),
            patch.object(legacy_main, "_generate_ai_reply", new=generate),
            patch.object(legacy_main.store, "add_message") as add_message,
        ):
            result = await legacy_main.auto_reply_to_conversation(chat)
        self.add_message = add_message
        return result

    async def test_replies_once_and_marks_the_reply_as_ai(self) -> None:
        chat = self.chat(self.msg("m1", "customer"))
        self.assertTrue(await self.run_reply(chat))
        self.add_message.assert_called_once_with("c", "Hello", "sent-1", ai_generated=True)
        self.assertFalse(await self.run_reply(chat))  # the same message is never answered twice
        self.integration.send_message.assert_awaited_once()

    async def test_ignores_chats_whose_latest_message_is_ours(self) -> None:
        self.assertFalse(await self.run_reply(self.chat(self.msg("m1", "customer"), self.msg("m2", "agent", ai=True))))
        self.integration.send_message.assert_not_awaited()

    async def test_human_reply_stops_the_ai(self) -> None:
        chat = self.chat(self.msg("m1", "customer"), self.msg("m2", "agent"), self.msg("m3", "customer"))
        self.assertFalse(await self.run_reply(chat))
        self.integration.send_message.assert_not_awaited()

    async def test_old_human_reply_does_not_stop_the_ai(self) -> None:
        old = "2020-01-01T00:00:00+00:00"
        chat = self.chat(self.msg("m1", "agent", at=old), self.msg("m2", "customer"))
        self.assertTrue(await self.run_reply(chat))

    async def test_disabled_ai_sends_nothing(self) -> None:
        self.features = legacy_main.MerchantFeatures(company_id=COMPANY)
        self.assertFalse(await self.run_reply(self.chat(self.msg("m1", "customer"))))
        self.generate.assert_not_awaited()

    async def test_provider_failure_sends_nothing_and_allows_a_later_retry(self) -> None:
        failing = unittest.mock.AsyncMock(side_effect=legacy_main.HTTPException(status_code=502, detail="down"))
        chat = self.chat(self.msg("m1", "customer"))
        self.assertFalse(await self.run_reply(chat, failing))
        self.integration.send_message.assert_not_awaited()
        self.assertTrue(await self.run_reply(chat))

    async def test_failed_send_is_not_repeated(self) -> None:
        self.integration.send_message.side_effect = legacy_main.IntegrationError("boom")
        chat = self.chat(self.msg("m1", "customer"))
        self.assertFalse(await self.run_reply(chat))
        self.assertFalse(await self.run_reply(chat))
        self.integration.send_message.assert_awaited_once()


class OmniRouteRequestTests(unittest.IsolatedAsyncioTestCase):
    async def test_timeout_is_retried_once_then_succeeds(self) -> None:
        import httpx
        from unittest.mock import AsyncMock, MagicMock

        ok = MagicMock()
        ok.raise_for_status.return_value = None
        ok.json.return_value = {"choices": [{"message": {"content": " Hi "}}]}
        client = AsyncMock()
        client.__aenter__.return_value = client
        client.post.side_effect = [httpx.ReadTimeout("slow"), ok]
        chat = legacy_main.Conversation(id="c", company_id=COMPANY, name="N", email="e", channel="facebook",
                                        avatar="N", preview="")
        with patch.object(legacy_main.httpx, "AsyncClient", return_value=client):
            result = await legacy_main._generate_ai_reply(chat)
        self.assertEqual(result.text, "Hi")
        self.assertEqual(client.post.await_count, 2)

    async def test_persistent_failure_returns_502(self) -> None:
        import httpx
        from unittest.mock import AsyncMock

        client = AsyncMock()
        client.__aenter__.return_value = client
        client.post.side_effect = httpx.ConnectError("down")
        chat = legacy_main.Conversation(id="c", company_id=COMPANY, name="N", email="e", channel="facebook",
                                        avatar="N", preview="")
        with patch.object(legacy_main.httpx, "AsyncClient", return_value=client):
            with self.assertRaises(legacy_main.HTTPException) as caught:
                await legacy_main._generate_ai_reply(chat)
        self.assertEqual(caught.exception.status_code, 502)
        self.assertEqual(client.post.await_count, 2)



class TimestampTests(unittest.TestCase):
    def message(self, value):
        return legacy_main.Message(id="m", conversation_id="c", text="t", author="customer", created_at=value)

    def test_timestamps_are_aware_utc_datetimes(self) -> None:
        self.assertEqual(self.message("2026-12-22T10:00:00Z").created_at, datetime(2026, 12, 22, 10, tzinfo=timezone.utc))
        self.assertEqual(self.message("2026-12-22T10:00:00").created_at.tzinfo, timezone.utc)

    def test_old_free_text_times_load_instead_of_failing(self) -> None:
        self.assertEqual(self.message("10:24").created_at, datetime.fromtimestamp(0, tz=timezone.utc))

    def test_conversation_takes_its_time_from_the_newest_message(self) -> None:
        early, late = self.message("2026-01-01T00:00:00+00:00"), self.message("2026-02-01T00:00:00+00:00")
        chat = legacy_main.Conversation(id="c", name="N", email="e", channel="email", avatar="N", preview="",
                                        messages=[early, late])
        self.assertEqual(chat.last_message_at, late.created_at)


if __name__ == "__main__":
    unittest.main()
