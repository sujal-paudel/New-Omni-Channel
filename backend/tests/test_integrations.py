from __future__ import annotations

import hashlib
import hmac
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlparse

from cryptography.fernet import Fernet

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.integrations import IntegrationError, IntegrationService, OAuthStates, TokenVault
from app.core.ids import BRANDCODE_COMPANY_ID


class TokenVaultTests(unittest.TestCase):
    def test_tokens_are_encrypted_and_round_trip(self) -> None:
        key = Fernet.generate_key().decode("ascii")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "tokens.enc"
            with patch.dict(
                os.environ,
                {"TOKEN_ENCRYPTION_KEY": key, "TOKEN_VAULT_PATH": str(path)},
            ):
                vault = TokenVault()
                vault.set("gmail", {"refresh_token": "private-token"})
                self.assertNotIn(b"private-token", path.read_bytes())
                self.assertEqual(vault.get("gmail"), {"refresh_token": "private-token"})
                vault.delete("gmail")
                self.assertIsNone(vault.get("gmail"))

    def test_invalid_key_is_reported(self) -> None:
        with patch.dict(os.environ, {"TOKEN_ENCRYPTION_KEY": "not-a-fernet-key"}):
            with self.assertRaises(IntegrationError):
                TokenVault().set("gmail", {"refresh_token": "token"})

    def test_local_encryption_key_is_generated_once_without_environment_setup(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "provider_tokens.enc"
            with patch.dict(
                os.environ,
                {"TOKEN_ENCRYPTION_KEY": "", "TOKEN_VAULT_PATH": str(path)},
            ):
                first_vault = TokenVault()
                first_vault.set("meta", {"access_token": "private-token"})
                generated_key = path.with_suffix(".key").read_text(encoding="ascii")

                second_vault = TokenVault()
                self.assertEqual(second_vault.get("meta"), {"access_token": "private-token"})
                self.assertEqual(path.with_suffix(".key").read_text(encoding="ascii"), generated_key)


class OAuthStateTests(unittest.IsolatedAsyncioTestCase):
    def test_state_is_provider_bound_and_single_use(self) -> None:
        states = OAuthStates()
        state = states.issue("gmail")
        self.assertFalse(states.consume(state, "meta"))
        self.assertTrue(states.consume(state, "gmail"))

        valid_state = states.issue("gmail")
        self.assertTrue(states.consume(valid_state, "gmail"))
        self.assertFalse(states.consume(valid_state, "gmail"))

    def test_oauth_state_retains_company_scope(self) -> None:
        states = OAuthStates()
        state = states.issue("meta", BRANDCODE_COMPANY_ID)

        self.assertEqual(states.consume_company(state, "meta"), BRANDCODE_COMPANY_ID)
        self.assertIsNone(states.consume_company(state, "meta"))

    def test_provider_credentials_are_isolated_by_company(self) -> None:
        key = Fernet.generate_key().decode("ascii")
        with tempfile.TemporaryDirectory() as directory, patch.dict(
            os.environ,
            {
                "TOKEN_ENCRYPTION_KEY": key,
                "TOKEN_VAULT_PATH": str(Path(directory) / "tokens.enc"),
            },
        ):
            vault = TokenVault()
            states = OAuthStates()
            bytecode = IntegrationService(vault=vault, states=states)
            brandcode = IntegrationService(BRANDCODE_COMPANY_ID, vault, states)
            vault.set("gmail", {"email": "support@bytecodedevelopers.com"})
            vault.set(
                f"{BRANDCODE_COMPANY_ID}:gmail",
                {"email": "support@brandcodedigital.com.np"},
            )

            self.assertEqual(bytecode.status()["gmail"]["email"], "support@bytecodedevelopers.com")
            self.assertEqual(brandcode.status()["gmail"]["email"], "support@brandcodedigital.com.np")
            brandcode.disconnect("gmail")
            self.assertTrue(bytecode.connected_for("email"))
            self.assertFalse(brandcode.connected_for("email"))

    def test_google_authorization_uses_server_callback_and_offline_access(self) -> None:
        with patch.dict(
            os.environ,
            {
                "TOKEN_ENCRYPTION_KEY": Fernet.generate_key().decode("ascii"),
                "GOOGLE_CLIENT_ID": "google-client",
                "GOOGLE_CLIENT_SECRET": "google-secret",
            },
        ):
            url, state = IntegrationService().gmail_authorization_url()

        params = parse_qs(urlparse(url).query)
        self.assertEqual(params["client_id"], ["google-client"])
        self.assertEqual(params["redirect_uri"], ["http://localhost:8000/api/integrations/gmail/callback"])
        self.assertEqual(params["access_type"], ["offline"])
        self.assertEqual(params["state"], [state])
        self.assertIn("https://www.googleapis.com/auth/gmail.send", params["scope"][0])

    def test_meta_authorization_requests_all_supported_channels(self) -> None:
        with patch.dict(
            os.environ,
            {
                "TOKEN_ENCRYPTION_KEY": Fernet.generate_key().decode("ascii"),
                "META_APP_ID": "meta-app",
                "META_APP_SECRET": "meta-secret",
                "META_GRAPH_API_VERSION": "v27.0",
            },
        ):
            url, state = IntegrationService().meta_authorization_url()

        params = parse_qs(urlparse(url).query)
        self.assertEqual(urlparse(url).path, "/v27.0/dialog/oauth")
        self.assertEqual(params["client_id"], ["meta-app"])
        self.assertEqual(params["state"], [state])
        self.assertIn("pages_messaging", params["scope"][0])
        self.assertIn("instagram_manage_messages", params["scope"][0])
        self.assertIn("whatsapp_business_messaging", params["scope"][0])
        self.assertIn("business_management", params["scope"][0])

    async def test_meta_oauth_discovers_and_selects_whatsapp_number(self) -> None:
        client = AsyncMock()
        client.__aenter__.return_value = client
        client.__aexit__.return_value = False
        responses = [
            {"access_token": "short-token"},
            {"access_token": "long-token", "expires_in": 3600},
            {"data": []},
            {
                "data": [
                    {
                        "id": "business-1",
                        "owned_whatsapp_business_accounts": {
                            "data": [
                                {
                                    "id": "waba-1",
                                    "name": "Studio North",
                                    "phone_numbers": {
                                        "data": [
                                            {
                                                "id": "phone-1",
                                                "display_phone_number": "+1 555 123 4567",
                                                "verified_name": "Studio North",
                                            },
                                            {
                                                "id": "phone-2",
                                                "display_phone_number": "+1 555 765 4321",
                                                "verified_name": "Studio North 2",
                                            },
                                        ]
                                    },
                                }
                            ]
                        },
                    }
                ]
            },
            {},
        ]
        with tempfile.TemporaryDirectory() as directory, patch.dict(
            os.environ,
            {
                "TOKEN_ENCRYPTION_KEY": Fernet.generate_key().decode("ascii"),
                "TOKEN_VAULT_PATH": str(Path(directory) / "tokens.enc"),
                "META_APP_ID": "meta-app",
                "META_APP_SECRET": "meta-secret",
            },
        ), patch("app.integrations.httpx.AsyncClient", return_value=client):
            service = IntegrationService()
            with patch.object(
                service, "_json_request", new_callable=AsyncMock, side_effect=responses
            ) as request:
                await service.complete_meta_oauth("oauth-code")

                stored = service.vault.get("meta")
                self.assertEqual(len(stored["whatsapp_phone_numbers"]), 2)
                self.assertEqual(stored["whatsapp_phone_number_id"], "")
                await service.select_whatsapp_phone_number("phone-1")
                self.assertEqual(service.vault.get("meta")["whatsapp_phone_number_id"], "phone-1")
                self.assertEqual(request.await_count, 5)


class MetaWebhookTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.vault_environment = patch.dict(
            os.environ,
            {
                "TOKEN_ENCRYPTION_KEY": Fernet.generate_key().decode("ascii"),
                "TOKEN_VAULT_PATH": str(Path(self.directory.name) / "tokens.enc"),
            },
        )
        self.vault_environment.start()
        self.service = IntegrationService()

    def tearDown(self) -> None:
        self.vault_environment.stop()
        self.directory.cleanup()

    def test_parses_whatsapp_text_and_contact_name(self) -> None:
        payload = {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "metadata": {"phone_number_id": "phone-1"},
                                "contacts": [
                                    {"wa_id": "15551234567", "profile": {"name": "Ari Customer"}}
                                ],
                                "messages": [
                                    {
                                        "id": "wamid.1",
                                        "from": "15551234567",
                                        "timestamp": "1796050800",
                                        "type": "text",
                                        "text": {"body": "Hello there"},
                                    }
                                ],
                            },
                        }
                    ]
                }
            ],
        }

        messages = self.service.parse_meta_webhook(payload)

        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0].channel, "whatsapp")
        self.assertEqual(messages[0].sender_name, "Ari Customer")
        self.assertEqual(messages[0].text, "Hello there")
        self.assertEqual(messages[0].provider_recipient_id, "15551234567")

    def test_parses_facebook_page_message(self) -> None:
        payload = {
            "object": "page",
            "entry": [
                {
                    "id": "page-1",
                    "messaging": [
                        {
                            "sender": {"id": "person-1"},
                            "timestamp": 1796050800000,
                            "message": {"mid": "mid.1", "text": "Hi from Messenger"},
                        }
                    ],
                }
            ],
        }

        message = self.service.parse_meta_webhook(payload)[0]

        self.assertEqual(message.channel, "facebook")
        self.assertEqual(message.provider_account_id, "page-1")
        self.assertEqual(message.provider_recipient_id, "person-1")

    def test_ignores_echoes_of_our_own_messages(self) -> None:
        payload = {
            "object": "page",
            "entry": [{"id": "page-1", "messaging": [{
                "sender": {"id": "page-1"}, "timestamp": 1,
                "message": {"mid": "m1", "text": "AI reply", "is_echo": True},
            }]}],
        }
        self.assertEqual(self.service.parse_meta_webhook(payload), [])

    def test_checks_meta_webhook_signature(self) -> None:
        body = b'{"object":"page","entry":[]}'
        secret = "local-test-secret"
        signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        with patch.dict(os.environ, {"META_APP_SECRET": secret}):
            self.assertTrue(self.service.valid_meta_signature(body, f"sha256={signature}"))
            self.assertFalse(self.service.valid_meta_signature(body, "sha256=invalid"))

    def test_whatsapp_freeform_window_uses_latest_customer_message(self) -> None:
        recent = (datetime.now(timezone.utc) - timedelta(hours=23)).isoformat()
        expired = (datetime.now(timezone.utc) - timedelta(hours=25)).isoformat()

        self.assertTrue(self.service.whatsapp_service_window_open({
            "messages": [
                {"author": "customer", "created_at": expired},
                {"author": "agent", "created_at": datetime.now(timezone.utc).isoformat()},
                {"author": "customer", "created_at": recent},
            ]
        }))
        self.assertFalse(self.service.whatsapp_service_window_open({
            "messages": [{"author": "customer", "created_at": expired}]
        }))
        self.assertFalse(self.service.whatsapp_service_window_open({
            "messages": [{"author": "customer", "created_at": "not-a-timestamp"}]
        }))

    async def test_sends_whatsapp_template_with_contact_name_parameters(self) -> None:
        service = IntegrationService()
        client = AsyncMock()
        client.__aenter__.return_value = client
        client.__aexit__.return_value = False
        conversation = {
            "name": "Ari Customer",
            "provider_account_id": "phone-1",
            "provider_recipient_id": "15551234567",
        }
        with (
            patch.object(
                service.vault,
                "get",
                return_value={"access_token": "meta-token", "whatsapp_phone_number_id": "phone-1"},
            ),
            patch("app.integrations.httpx.AsyncClient", return_value=client),
            patch.object(service, "_json_request", new_callable=AsyncMock) as request,
        ):
            request.return_value = {"messages": [{"id": "wamid.template"}]}
            result = await service.send_whatsapp_template(
                conversation,
                "welcome_message",
                "en_US",
                ["Hello {{name}}", "Your order is ready"],
            )

        self.assertEqual(result, "wamid.template")
        payload = request.call_args.kwargs["json"]
        self.assertEqual(payload["type"], "template")
        self.assertEqual(payload["template"]["language"], {"code": "en_US"})
        self.assertEqual(
            payload["template"]["components"][0]["parameters"],
            [
                {"type": "text", "text": "Hello Ari Customer"},
                {"type": "text", "text": "Your order is ready"},
            ],
        )


if __name__ == "__main__":
    unittest.main()
