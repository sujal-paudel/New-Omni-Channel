from __future__ import annotations

import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

from app import legacy_main
from app.integrations.provider_service import IntegrationService
from app.main import app
from app.modules.auth.models import UserRecord, UserRole
from app.modules.inbox.conversation_store import DEMO_CHAT
from app.core.ids import BYTECODE_COMPANY_ID, BRANDCODE_COMPANY_ID

META_ITEM = {
    "participants": {"data": [{"id": "page1", "name": "Shop"}, {"id": "psid9", "name": "Ada"}]},
    "messages": {
        "data": [
            {"id": "mid.2", "message": "Sure", "from": {"id": "page1"}, "created_time": "2026-12-01T10:05:00+0000"},
            {"id": "mid.1", "message": "Hi", "from": {"id": "psid9"}, "created_time": "2026-12-01T10:00:00+0000"},
        ]
    },
}


class ChatTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        with patch.dict(os.environ, {"RUSHDB_API_KEY": "", "RUSHDB_ENGINE_URL": ""}):
            self.store = legacy_main.ConversationStore()
        self.integration = MagicMock()
        self.integration.fetch_meta_history = AsyncMock(
            return_value=[IntegrationService._meta_thread(META_ITEM, "facebook", "page1")]
        )
        self.patches = [
            patch.object(legacy_main, "store", self.store),
            patch.object(legacy_main, "hidden_store", legacy_main.HiddenStore(Path(self.directory.name) / "h.json")),
            patch.object(legacy_main, "get_integration_service", return_value=self.integration),
        ]
        for item in self.patches:
            item.start()
        self.previous_overrides = app.dependency_overrides.copy()
        self.sign_in(BYTECODE_COMPANY_ID)
        self.client = TestClient(app)

    def tearDown(self) -> None:
        for item in self.patches:
            item.stop()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self.previous_overrides)
        self.directory.cleanup()

    def sign_in(self, company_id: str) -> None:
        app.dependency_overrides[legacy_main._authenticated_user] = lambda: UserRecord(
            id="u",
            name="Agent",
            email="agent@example.com",
            password_hash="unused",
            role=UserRole.OPERATOR,
            company_id=company_id,
            created_at=datetime.now(timezone.utc),
        )

    def load(self):
        return self.client.post(f"/api/meta/history?company_id={BYTECODE_COMPANY_ID}")

    def chat(self) -> dict | None:
        items = self.client.get("/api/conversations").json()
        return next((item for item in items if item["email"] == "psid9"), None)

    def test_history_is_imported_once_in_order(self) -> None:
        self.assertEqual(self.load().json()["new_messages"], 2)
        self.assertEqual(self.load().json()["new_messages"], 0)

        chat = self.chat()
        self.assertEqual([item["text"] for item in chat["messages"]], ["Hi", "Sure"])
        self.assertEqual([item["author"] for item in chat["messages"]], ["customer", "agent"])
        self.assertEqual((chat["name"], chat["preview"]), ("Ada", "Sure"))

    def test_deleted_message_stays_deleted_after_reload(self) -> None:
        self.load()
        chat = self.chat()

        response = self.client.delete(f"/api/conversations/{chat['id']}/messages/{chat['messages'][1]['id']}")
        self.load()

        self.assertEqual(response.status_code, 204)
        self.assertEqual([item["text"] for item in self.chat()["messages"]], ["Hi"])
        self.assertEqual(self.chat()["preview"], "Hi")

    def test_deleted_chat_returns_only_with_new_messages(self) -> None:
        self.load()
        chat_id = self.chat()["id"]

        self.assertEqual(self.client.delete(f"/api/conversations/{chat_id}").status_code, 204)
        self.load()
        self.assertIsNone(self.chat())
        self.assertEqual(self.client.delete(f"/api/conversations/{chat_id}").status_code, 404)

        self.store.receive_external_message(
            channel="facebook",
            thread_id="facebook:page1:psid9",
            provider_message_id="mid.3",
            sender_name="Ada",
            sender_address="psid9",
            text="Are you there?",
            created_at="2026-12-02T09:00:00+00:00",
            company_id=BYTECODE_COMPANY_ID,
        )
        self.assertEqual([item["text"] for item in self.chat()["messages"]], ["Are you there?"])

    def test_other_companies_and_channels_cannot_be_deleted(self) -> None:
        self.load()
        chat_id = self.chat()["id"]

        self.assertEqual(self.client.delete(f"/api/conversations/{DEMO_CHAT[2]}").status_code, 400)
        self.sign_in(BRANDCODE_COMPANY_ID)
        self.assertEqual(self.client.delete(f"/api/conversations/{chat_id}").status_code, 404)
        self.assertEqual(self.load().status_code, 403)


class PagingTests(unittest.TestCase):
    def test_reads_past_one_page(self) -> None:
        with patch.dict(os.environ, {"RUSHDB_API_KEY": "", "RUSHDB_ENGINE_URL": ""}):
            store = legacy_main.ConversationStore()
        rows = list(range(230))
        store._db = MagicMock()
        store._db.records.find.side_effect = lambda query: rows[query["skip"] : query["skip"] + query["limit"]]

        self.assertEqual(store._find_all("CONVERSATION", 100), rows)


if __name__ == "__main__":
    unittest.main()
