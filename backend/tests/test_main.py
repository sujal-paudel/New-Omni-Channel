from __future__ import annotations

import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import HTTPException

from app.modules.auth.models import UserRecord, UserRole

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


SUPER_ADMIN = UserRecord(
    id="test-super-admin",
    name="Test Super Admin",
    email="super-admin@example.com",
    password_hash="unused",
    role=UserRole.SUPER_ADMIN,
    company_id="",
    created_at=datetime.now(timezone.utc),
)


class MessageDispatchTests(unittest.IsolatedAsyncioTestCase):
    def test_seeded_companies_share_the_inbox_with_company_filters(self) -> None:
        from app.main import ConversationStore

        with patch.dict(os.environ, {"RUSHDB_API_KEY": "", "RUSHDB_ENGINE_URL": ""}):
            test_store = ConversationStore()

        self.assertEqual(len(test_store.list()), 6)
        self.assertEqual(len(test_store.list("bytecode-developers")), 3)
        self.assertEqual(len(test_store.list("brandcode-digital")), 3)
        self.assertTrue(all(
            message.country and message.city and message.location and message.ip_address
            for conversation in test_store.list()
            for message in conversation.messages
        ))

    async def test_ai_reply_uses_conversation_context_and_free_model(self) -> None:
        from app import main

        response = MagicMock()
        response.raise_for_status.return_value = None
        response.json.return_value = {
            "choices": [{"message": {"content": "Thanks for contacting us."}}],
        }
        client = AsyncMock()
        client.__aenter__.return_value = client
        client.post.return_value = response

        with (
            patch.object(main, "store", main.ConversationStore()),
            patch.object(main.httpx, "AsyncClient", return_value=client),
            patch.dict(
                os.environ,
                {
                    "OMNI_ROUTER_BASE_URL": "https://api.omnirouter.ai/v1",
                    "OMNI_ROUTER_MODEL": "free",
                    "OMNI_ROUTER_API_KEY": "",
                },
            ),
        ):
            result = await main.generate_ai_reply("conv-1", SUPER_ADMIN)

        self.assertEqual(result.text, "Thanks for contacting us.")
        request = client.post.await_args
        self.assertEqual(request.args[0], "https://api.omnirouter.ai/v1/chat/completions")
        self.assertEqual(request.kwargs["json"]["model"], "free")
        self.assertEqual(request.kwargs["json"]["messages"][2]["role"], "user")

    async def test_ip_geolocation_returns_country_city_and_coordinates(self) -> None:
        from app import main

        response = MagicMock()
        response.raise_for_status.return_value = None
        response.json.return_value = {
            "country_name": "Nepal",
            "city": "Kathmandu",
            "latitude": 27.7172,
            "longitude": 85.324,
        }
        client = AsyncMock()
        client.__aenter__.return_value = client
        client.get.return_value = response

        with patch.object(main.httpx, "AsyncClient", return_value=client):
            location = await main.geolocate_ip("203.0.113.10")

        self.assertEqual(location["country"], "Nepal")
        self.assertEqual(location["city"], "Kathmandu")
        self.assertEqual(location["location"], "27.7172,85.324")

    def test_company_registry_persists_new_companies(self) -> None:
        from app.main import CompanyStore

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "companies.json"
            registry = CompanyStore(path)
            company = registry.create(
                "Northstar Studio",
                "https://northstar.example/",
                "https://northstar.example/logo.png",
            )
            restored = CompanyStore(path)

            self.assertEqual(company.id, "northstar-studio")
            self.assertEqual(company.logo_url, "https://northstar.example/logo.png")
            self.assertEqual(restored.get(company.id), company)
            with self.assertRaises(ValueError):
                registry.create(
                    "Northstar Studio",
                    "https://northstar.example/",
                    "https://northstar.example/logo.png",
                )

    def test_features_persist_and_revoking_permission_switches_them_off(self) -> None:
        from app.main import FeatureStore

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "features.json"
            store = FeatureStore(path)
            self.assertFalse(store.get("brandcode-digital").ai_auto_reply_allowed)

            store.update("brandcode-digital", {"ai_auto_reply_allowed": True})
            store.update("brandcode-digital", {"ai_auto_reply_enabled": True})
            self.assertTrue(FeatureStore(path).get("brandcode-digital").ai_auto_reply_enabled)

            store.update("brandcode-digital", {"ai_auto_reply_allowed": False})
            restored = store.update("brandcode-digital", {"ai_auto_reply_allowed": True})
            self.assertFalse(restored.ai_auto_reply_enabled)

    async def test_ai_auto_reply_is_opt_in_and_sends_to_connected_channel(self) -> None:
        from app import main

        conversation = main.store.get("conv-1")
        assert conversation is not None
        integration = MagicMock()
        integration.connected_for.return_value = True
        integration.send_message = AsyncMock(return_value="provider-message-id")

        with (
            patch.object(
                main.feature_store,
                "get",
                return_value=main.MerchantFeatures(
                    company_id=conversation.company_id, ai_auto_reply_enabled=True
                ),
            ),
            patch.object(main, "get_integration_service", return_value=integration),
            patch.object(
                main,
                "_generate_ai_reply",
                new=AsyncMock(return_value=main.AIReplyResponse(text="AI response")),
            ),
            patch.object(main.store, "add_message", wraps=main.store.add_message) as add_message,
        ):
            sent = await main.auto_reply_to_conversation(conversation)

        self.assertTrue(sent)
        integration.send_message.assert_awaited_once()
        add_message.assert_called_once_with(
            conversation.id,
            "AI response",
            "provider-message-id",
        )

    def test_dashboard_report_returns_company_totals_and_latest_messages(self) -> None:
        from app import main

        status = {
            "gmail": {"connected": False},
            "meta": {
                "facebook_pages": [],
                "instagram_accounts": [],
                "whatsapp_configured": False,
            },
        }
        with (
            patch.object(main, "store", main.ConversationStore()),
            patch.object(main, "get_integration_service", return_value=type(
                "IntegrationStatusService",
                (),
                {"status": lambda _self: status},
            )()),
        ):
            manager = UserRecord(
                id="test-user",
                name="Test User",
                email="test@example.com",
                password_hash="unused",
                role=UserRole.MANAGER,
                company_id="brandcode-digital",
                created_at=datetime.now(timezone.utc),
            )
            report = main.dashboard_report("brandcode-digital", manager)

        self.assertEqual(report["totals"]["companies"], 1)
        self.assertEqual(report["totals"]["conversations"], 3)
        self.assertEqual(report["totals"]["messages"], 3)
        self.assertEqual(report["channels"]["email"], 1)
        self.assertEqual(len(report["latest_messages"]), 3)
        self.assertEqual(report["latest_messages"][0]["company_id"], "brandcode-digital")

    def test_inbound_threads_with_same_provider_id_are_separate_by_company(self) -> None:
        from app.main import ConversationStore

        with patch.dict(os.environ, {"RUSHDB_API_KEY": "", "RUSHDB_ENGINE_URL": ""}):
            test_store = ConversationStore()
        for company_id in ("bytecode-developers", "brandcode-digital"):
            test_store.receive_external_message(
                channel="email",
                thread_id="gmail:thread-1",
                provider_message_id="message-1",
                sender_name="Customer",
                sender_address="customer@example.com",
                text=f"Message for {company_id}",
                created_at="2026-01-01T10:00:00+00:00",
                company_id=company_id,
            )

        bytecode_threads = test_store.list("bytecode-developers")
        brandcode_threads = test_store.list("brandcode-digital")
        self.assertEqual(len(bytecode_threads), 4)
        self.assertEqual(len(brandcode_threads), 4)
        self.assertTrue(any(
            thread.messages[-1].text == "Message for bytecode-developers"
            for thread in bytecode_threads
        ))
        self.assertTrue(any(
            thread.messages[-1].text == "Message for brandcode-digital"
            for thread in brandcode_threads
        ))

    async def test_demo_reply_is_not_sent_to_a_connected_provider(self) -> None:
        with patch.dict(os.environ, {"RUSHDB_API_KEY": "", "RUSHDB_ENGINE_URL": ""}):
            from app import main

        test_store = main.ConversationStore()
        with (
            patch.object(main, "store", test_store),
            patch.object(main.integrations, "connected_for", return_value=True) as connected_for,
            patch.object(main.integrations, "send_message", new_callable=AsyncMock) as send_message,
        ):
            updated = await main.send_message("conv-1", main.MessageInput(text="Demo reply"), SUPER_ADMIN)

        connected_for.assert_not_called()
        send_message.assert_not_awaited()
        self.assertEqual(updated.source, "demo")
        self.assertEqual(updated.messages[-1].text, "Demo reply")

    async def test_manual_conversation_reply_stays_local_with_provider_connected(self) -> None:
        with patch.dict(os.environ, {"RUSHDB_API_KEY": "", "RUSHDB_ENGINE_URL": ""}):
            from app import main

        test_store = main.ConversationStore()
        conversation = test_store.create("Alex Morgan", "alex@example.com", "email")
        with (
            patch.object(main, "store", test_store),
            patch.object(main.integrations, "connected_for", return_value=True) as connected_for,
            patch.object(main.integrations, "send_message", new_callable=AsyncMock) as send_message,
        ):
            updated = await main.send_message(
                conversation.id,
                main.MessageInput(text="Local follow-up"),
                SUPER_ADMIN,
            )

        connected_for.assert_not_called()
        send_message.assert_not_awaited()
        self.assertEqual(updated.messages[-1].text, "Local follow-up")

    async def test_expired_whatsapp_freeform_reply_is_rejected(self) -> None:
        with patch.dict(os.environ, {"RUSHDB_API_KEY": "", "RUSHDB_ENGINE_URL": ""}):
            from app import main

        test_store = main.ConversationStore()
        conversation = test_store.get("conv-3")
        assert conversation is not None
        conversation.source = "provider"
        conversation.provider_thread_id = "whatsapp:phone-1:15551234567"
        with (
            patch.object(main, "store", test_store),
            patch.object(main.integrations, "whatsapp_service_window_open", return_value=False),
            patch.object(main.integrations, "send_message", new_callable=AsyncMock) as send_message,
        ):
            with self.assertRaises(HTTPException) as raised:
                await main.send_message("conv-3", main.MessageInput(text="Reply"), SUPER_ADMIN)

        self.assertEqual(raised.exception.status_code, 422)
        send_message.assert_not_awaited()

    async def test_bulk_template_requires_explicit_opt_in(self) -> None:
        with patch.dict(os.environ, {"RUSHDB_API_KEY": "", "RUSHDB_ENGINE_URL": ""}):
            from app import main

        body = main.WhatsAppTemplateInput(
            conversation_ids=["conv-3"],
            template_name="welcome_message",
            language_code="en_US",
        )
        with patch.object(main.integrations, "connected_for", return_value=True):
            with self.assertRaises(HTTPException) as raised:
                await main.send_whatsapp_template(body, SUPER_ADMIN)

        self.assertEqual(raised.exception.status_code, 422)
        self.assertIn("opted in", raised.exception.detail)

    async def test_bulk_template_saves_only_provider_accepted_recipients(self) -> None:
        with patch.dict(os.environ, {"RUSHDB_API_KEY": "", "RUSHDB_ENGINE_URL": ""}):
            from app import main

        test_store = main.ConversationStore()
        first = test_store.create(
            "Ari Customer",
            "15551234567",
            "whatsapp",
            provider_account_id="phone-1",
            provider_recipient_id="15551234567",
            source="provider",
        )
        second = test_store.create(
            "Sam Customer",
            "15557654321",
            "whatsapp",
            provider_account_id="phone-1",
            provider_recipient_id="15557654321",
            source="provider",
        )
        with (
            patch.object(main, "store", test_store),
            patch.object(main.integrations, "connected_for", return_value=True),
            patch.object(
                main.integrations,
                "send_whatsapp_template",
                new_callable=AsyncMock,
                side_effect=["wamid.accepted", main.IntegrationError("Provider rejected message.")],
            ) as send_template,
        ):
            result = await main.send_whatsapp_template(
                main.WhatsAppTemplateInput(
                    conversation_ids=[first.id, second.id],
                    template_name="welcome_message",
                    language_code="en_US",
                    confirmed_opt_in=True,
                ),
                SUPER_ADMIN,
            )

        self.assertEqual((result["sent"], result["failed"]), (1, 1))
        self.assertEqual(result["results"][0]["conversation"]["messages"][-1]["provider_id"], "wamid.accepted")
        self.assertEqual(len(test_store.get(first.id).messages), 1)
        self.assertEqual(len(test_store.get(second.id).messages), 0)
        self.assertEqual(send_template.await_count, 2)

    def test_rushdb_failures_return_service_unavailable_for_sync_and_dashboard(self) -> None:
        from fastapi.testclient import TestClient
        from rushdb.common import RushDBError

        from app import main
        from app import legacy_main
        from app.modules.auth.models import UserRecord, UserRole
        from datetime import datetime, timezone

        company = main.Company(
            id="test-merchant",
            name="Test Merchant",
            website="https://merchant.example/",
        )
        test_store = MagicMock()
        test_store.list.side_effect = RushDBError("HTTP 502", status=502)
        integration_service = MagicMock()
        integration_service.sync_gmail = AsyncMock()
        super_admin = UserRecord(
            id="test-super-admin",
            name="Test Super Admin",
            email="super-admin@example.com",
            password_hash="unused",
            role=UserRole.SUPER_ADMIN,
            company_id="",
            created_at=datetime.now(timezone.utc),
        )

        with (
            patch.dict(main.app.dependency_overrides, {legacy_main._authenticated_user: lambda: super_admin}),
            patch.object(main, "store", test_store),
            patch.object(main, "companies") as company_store,
            patch.object(main, "get_integration_service", return_value=integration_service),
        ):
            company_store.list.return_value = [company]
            client = TestClient(main.app, raise_server_exceptions=False)

            sync_response = client.post("/api/integrations/sync")
            conversations_response = client.get(
                f"/api/conversations?company_id={company.id}"
            )
            dashboard_response = client.get(
                f"/api/dashboard?company_id={company.id}"
            )

        self.assertEqual(sync_response.status_code, 503)
        self.assertEqual(conversations_response.status_code, 503)
        self.assertEqual(dashboard_response.status_code, 503)
