from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import parseaddr, parsedate_to_datetime
from pathlib import Path
from threading import RLock
from typing import Any
from urllib.parse import urlencode

import httpx
from cryptography.fernet import Fernet, InvalidToken

from dotenv import load_dotenv

from ..core.ids import BYTECODE_COMPANY_ID

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

GOOGLE_AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GMAIL_API = "https://gmail.googleapis.com/gmail/v1"
META_GRAPH_ROOT = "https://graph.facebook.com"
DEFAULT_COMPANY_ID = BYTECODE_COMPANY_ID
GMAIL_SCOPES = (
    "openid",
    "email",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
)


class IntegrationError(RuntimeError):
    pass


class ProviderAPIError(IntegrationError):
    pass


@dataclass
class IncomingMessage:
    channel: str
    thread_id: str
    provider_message_id: str
    sender_name: str
    sender_address: str
    text: str
    created_at: str
    provider_account_id: str = ""
    provider_recipient_id: str = ""
    subject: str = ""
    reply_to_header: str = ""


class TokenVault:
    def __init__(self) -> None:
        default_path = Path(__file__).resolve().parents[2] / ".data" / "provider_tokens.enc"
        self.path = Path(os.getenv("TOKEN_VAULT_PATH", str(default_path)))
        self.key_path = self.path.with_suffix(".key")
        self._lock = RLock()

    @property
    def configured(self) -> bool:
        self._encryption_key()
        return True

    def _encryption_key(self) -> str:
        key = os.getenv("TOKEN_ENCRYPTION_KEY")
        if key:
            return key
        with self._lock:
            try:
                return self.key_path.read_text(encoding="ascii").strip()
            except FileNotFoundError:
                self.key_path.parent.mkdir(parents=True, exist_ok=True)
                generated_key = Fernet.generate_key().decode("ascii")
                try:
                    with self.key_path.open("x", encoding="ascii") as key_file:
                        key_file.write(generated_key)
                    try:
                        self.key_path.chmod(0o600)
                    except OSError:
                        pass
                    return generated_key
                except FileExistsError:
                    return self.key_path.read_text(encoding="ascii").strip()
            except (OSError, UnicodeError) as exc:
                raise IntegrationError("Could not read the local token-encryption key.") from exc

    def _cipher(self) -> Fernet:
        key = self._encryption_key()
        try:
            return Fernet(key.encode("ascii"))
        except (ValueError, UnicodeEncodeError) as exc:
            raise IntegrationError("TOKEN_ENCRYPTION_KEY is not a valid Fernet key.") from exc

    def _read(self) -> dict[str, Any]:
        if not self.path.exists():
            return {}
        try:
            payload = self._cipher().decrypt(self.path.read_bytes())
            value = json.loads(payload)
        except (InvalidToken, json.JSONDecodeError, OSError) as exc:
            raise IntegrationError(
                "The encrypted provider token vault cannot be read. Check the encryption key and vault file."
            ) from exc
        if not isinstance(value, dict):
            raise IntegrationError("The provider token vault has an invalid format.")
        return value

    def get(self, provider: str) -> dict[str, Any] | None:
        with self._lock:
            value = self._read().get(provider)
            return value if isinstance(value, dict) else None

    def set(self, provider: str, value: dict[str, Any]) -> None:
        with self._lock:
            data = self._read()
            data[provider] = value
            self._write(data)

    def delete(self, provider: str) -> None:
        with self._lock:
            data = self._read()
            data.pop(provider, None)
            self._write(data)

    def _write(self, value: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        encrypted = self._cipher().encrypt(json.dumps(value).encode("utf-8"))
        temporary = self.path.with_suffix(".tmp")
        temporary.write_bytes(encrypted)
        os.replace(temporary, self.path)


class OAuthStates:
    def __init__(self) -> None:
        self._states: dict[str, tuple[str, float, str]] = {}
        self._lock = RLock()

    def issue(self, provider: str, company_id: str = DEFAULT_COMPANY_ID) -> str:
        state = secrets.token_urlsafe(32)
        with self._lock:
            self._states[state] = (provider, time.monotonic() + 600, company_id)
        return state

    def consume(self, state: str, provider: str) -> bool:
        return self.consume_company(state, provider) is not None

    def consume_company(self, state: str, provider: str) -> str | None:
        with self._lock:
            item = self._states.get(state)
            if not item or item[0] != provider:
                return None
            self._states.pop(state)
        return item[2] if item[1] >= time.monotonic() else None


class IntegrationService:
    def __init__(
        self,
        company_id: str = DEFAULT_COMPANY_ID,
        vault: TokenVault | None = None,
        states: OAuthStates | None = None,
    ) -> None:
        self.company_id = company_id
        self.vault = vault or TokenVault()
        self.states = states or OAuthStates()
        self._last_gmail_sync = 0.0
        self._sync_lock = RLock()

    def _credential_key(self, provider: str) -> str:
        if self.company_id == DEFAULT_COMPANY_ID:
            return provider
        return f"{self.company_id}:{provider}"

    def _credentials(self, provider: str) -> dict[str, Any] | None:
        return self.vault.get(self._credential_key(provider))

    def _save_credentials(self, provider: str, credentials: dict[str, Any]) -> None:
        self.vault.set(self._credential_key(provider), credentials)

    def disconnect(self, provider: str) -> None:
        self.vault.delete(self._credential_key(provider))

    @property
    def frontend_url(self) -> str:
        return os.getenv("APP_FRONTEND_URL", "http://localhost:3000").rstrip("/")

    @staticmethod
    def _gmail_redirect_uri() -> str:
        return os.getenv(
            "GOOGLE_OAUTH_REDIRECT_URI",
            "http://localhost:8000/api/integrations/gmail/callback",
        )

    @staticmethod
    def _meta_redirect_uri() -> str:
        return os.getenv(
            "META_REDIRECT_URI",
            "http://localhost:8000/api/integrations/meta/callback",
        )

    @staticmethod
    def _meta_version() -> str:
        return os.getenv("META_GRAPH_API_VERSION", "v27.0")

    @staticmethod
    def _meta_url(path: str) -> str:
        return f"{META_GRAPH_ROOT}/{IntegrationService._meta_version()}/{path.lstrip('/')}"

    @staticmethod
    def _meta_proof_params(access_token: str) -> dict[str, str]:
        app_secret = os.getenv("META_APP_SECRET")
        if not app_secret:
            return {}
        proof = hmac.new(
            app_secret.encode("utf-8"),
            access_token.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        return {"appsecret_proof": proof}

    @staticmethod
    def _require_env(*names: str) -> dict[str, str]:
        missing = [name for name in names if not os.getenv(name)]
        if missing:
            raise IntegrationError(f"Configure these environment variables first: {', '.join(missing)}")
        return {name: os.environ[name] for name in names}

    @staticmethod
    def _provider_detail(response: httpx.Response) -> str:
        try:
            body = response.json()
        except ValueError:
            body = {}
        error = body.get("error", {}) if isinstance(body, dict) else {}
        message = error.get("message") if isinstance(error, dict) else None
        return str(message or response.reason_phrase or "Provider request failed.")

    async def _json_request(
        self,
        client: httpx.AsyncClient,
        method: str,
        url: str,
        **kwargs: Any,
    ) -> dict[str, Any]:
        try:
            response = await client.request(method, url, **kwargs)
        except httpx.RequestError as exc:
            raise ProviderAPIError(f"Could not reach the provider: {exc.__class__.__name__}.") from exc
        if response.is_error:
            raise ProviderAPIError(
                f"Provider API returned HTTP {response.status_code}: {self._provider_detail(response)}"
            )
        try:
            result = response.json()
        except ValueError as exc:
            raise ProviderAPIError("Provider returned an invalid JSON response.") from exc
        if not isinstance(result, dict):
            raise ProviderAPIError("Provider returned an unexpected response.")
        return result

    def gmail_authorization_url(self) -> tuple[str, str]:
        config = self._require_env("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET")
        state = self.states.issue("gmail", self.company_id)
        params = {
            "client_id": config["GOOGLE_CLIENT_ID"],
            "redirect_uri": self._gmail_redirect_uri(),
            "response_type": "code",
            "scope": " ".join(GMAIL_SCOPES),
            "access_type": "offline",
            "prompt": "consent",
            "include_granted_scopes": "true",
            "state": state,
        }
        return f"{GOOGLE_AUTHORIZE_URL}?{urlencode(params)}", state

    def meta_authorization_url(self) -> tuple[str, str]:
        config = self._require_env("META_APP_ID", "META_APP_SECRET")
        state = self.states.issue("meta", self.company_id)
        scopes = os.getenv(
            "META_SCOPES",
            ",".join(
                (
                    "pages_show_list",
                    "pages_read_engagement",
                    "pages_manage_metadata",
                    "pages_messaging",
                    "business_management",
                    "instagram_basic",
                    "instagram_manage_messages",
                    "whatsapp_business_management",
                    "whatsapp_business_messaging",
                )
            ),
        )
        params = {
            "client_id": config["META_APP_ID"],
            "redirect_uri": self._meta_redirect_uri(),
            "response_type": "code",
            "scope": scopes,
            "state": state,
        }
        url = f"https://www.facebook.com/{self._meta_version()}/dialog/oauth?{urlencode(params)}"
        return url, state

    async def complete_gmail_oauth(self, code: str) -> None:
        config = self._require_env("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET")
        async with httpx.AsyncClient(timeout=20) as client:
            token = await self._json_request(
                client,
                "POST",
                GOOGLE_TOKEN_URL,
                data={
                    "code": code,
                    "client_id": config["GOOGLE_CLIENT_ID"],
                    "client_secret": config["GOOGLE_CLIENT_SECRET"],
                    "redirect_uri": self._gmail_redirect_uri(),
                    "grant_type": "authorization_code",
                },
            )
            access_token = token.get("access_token")
            if not isinstance(access_token, str):
                raise ProviderAPIError("Google did not return an access token.")
            profile = await self._json_request(
                client,
                "GET",
                f"{GMAIL_API}/users/me/profile",
                headers={"Authorization": f"Bearer {access_token}"},
            )
        existing = self._credentials("gmail") or {}
        refresh_token = token.get("refresh_token") or existing.get("refresh_token")
        if not refresh_token:
            raise IntegrationError(
                "Google did not return a refresh token. Remove this app from your Google account "
                "and reconnect with consent enabled."
            )
        self._save_credentials(
            "gmail",
            {
                "access_token": access_token,
                "refresh_token": refresh_token,
                "expires_at": time.time() + int(token.get("expires_in", 3600)),
                "email": profile.get("emailAddress", ""),
            },
        )

    async def complete_meta_oauth(self, code: str) -> list[str]:
        config = self._require_env("META_APP_ID", "META_APP_SECRET")
        redirect_uri = self._meta_redirect_uri()
        async with httpx.AsyncClient(timeout=30) as client:
            short_token = await self._json_request(
                client,
                "GET",
                self._meta_url("oauth/access_token"),
                params={
                    "client_id": config["META_APP_ID"],
                    "client_secret": config["META_APP_SECRET"],
                    "redirect_uri": redirect_uri,
                    "code": code,
                },
            )
            raw_token = short_token.get("access_token")
            if not isinstance(raw_token, str):
                raise ProviderAPIError("Meta did not return an access token.")
            long_token = await self._json_request(
                client,
                "GET",
                self._meta_url("oauth/access_token"),
                params={
                    "grant_type": "fb_exchange_token",
                    "client_id": config["META_APP_ID"],
                    "client_secret": config["META_APP_SECRET"],
                    "fb_exchange_token": raw_token,
                },
            )
            access_token = long_token.get("access_token", raw_token)
            pages_result = await self._json_request(
                client,
                "GET",
                self._meta_url("me/accounts"),
                headers={"Authorization": f"Bearer {access_token}"},
                params={
                    **self._meta_proof_params(access_token),
                    "fields": "id,name,access_token,instagram_business_account{id,username}",
                    "limit": 100,
                },
            )

            pages: list[dict[str, Any]] = []
            subscription_warnings: list[str] = []
            for page in pages_result.get("data", []):
                if not isinstance(page, dict) or not page.get("id") or not page.get("access_token"):
                    continue
                pages.append(page)
                try:
                    await self._json_request(
                        client,
                        "POST",
                        self._meta_url(f"{page['id']}/subscribed_apps"),
                        headers={"Authorization": f"Bearer {page['access_token']}"},
                        params=self._meta_proof_params(page["access_token"]),
                        data={"subscribed_fields": "messages,messaging_postbacks"},
                    )
                except ProviderAPIError as exc:
                    subscription_warnings.append(f"{page.get('name', page['id'])}: {exc}")

            whatsapp_phone_numbers: list[dict[str, str]] = []
            try:
                businesses_result = await self._json_request(
                    client,
                    "GET",
                    self._meta_url("me/businesses"),
                    headers={"Authorization": f"Bearer {access_token}"},
                    params={
                        **self._meta_proof_params(access_token),
                        "fields": (
                            "id,name,"
                            "owned_whatsapp_business_accounts{id,name,"
                            "phone_numbers{id,display_phone_number,verified_name}},"
                            "client_whatsapp_business_accounts{id,name,"
                            "phone_numbers{id,display_phone_number,verified_name}}"
                        ),
                        "limit": 100,
                    },
                )
                seen_phone_ids: set[str] = set()
                for business in businesses_result.get("data", []):
                    if not isinstance(business, dict):
                        continue
                    for account_field in (
                        "owned_whatsapp_business_accounts",
                        "client_whatsapp_business_accounts",
                    ):
                        accounts = business.get(account_field, {})
                        account_items = accounts.get("data", []) if isinstance(accounts, dict) else []
                        for account in account_items:
                            if not isinstance(account, dict) or not account.get("id"):
                                continue
                            phone_numbers = account.get("phone_numbers", {})
                            phone_items = phone_numbers.get("data", []) if isinstance(phone_numbers, dict) else []
                            for phone in phone_items:
                                if not isinstance(phone, dict) or not phone.get("id"):
                                    continue
                                phone_id = str(phone["id"])
                                if phone_id in seen_phone_ids:
                                    continue
                                seen_phone_ids.add(phone_id)
                                whatsapp_phone_numbers.append({
                                    "id": phone_id,
                                    "display_phone_number": str(phone.get("display_phone_number", "")),
                                    "verified_name": str(phone.get("verified_name", "")),
                                    "waba_id": str(account["id"]),
                                    "waba_name": str(account.get("name", "")),
                                })
            except ProviderAPIError as exc:
                subscription_warnings.append(f"WhatsApp number discovery: {exc}")

            selected_phone_number_id = ""
            selected_waba_id = ""
            if len(whatsapp_phone_numbers) == 1:
                selected_phone_number_id = whatsapp_phone_numbers[0]["id"]
                selected_waba_id = whatsapp_phone_numbers[0]["waba_id"]
                try:
                    await self._json_request(
                        client,
                        "POST",
                        self._meta_url(f"{selected_waba_id}/subscribed_apps"),
                        headers={"Authorization": f"Bearer {access_token}"},
                        params=self._meta_proof_params(access_token),
                    )
                except ProviderAPIError as exc:
                    subscription_warnings.append(f"WhatsApp Business Account: {exc}")

        self._save_credentials(
            "meta",
            {
                "access_token": access_token,
                "expires_at": time.time() + int(long_token.get("expires_in", 60 * 24 * 3600)),
                "pages": pages,
                "whatsapp_phone_numbers": whatsapp_phone_numbers,
                "whatsapp_phone_number_id": selected_phone_number_id,
                "whatsapp_waba_id": selected_waba_id,
                "subscription_warnings": subscription_warnings,
            },
        )
        return subscription_warnings

    async def select_whatsapp_phone_number(self, phone_number_id: str) -> None:
        meta = self._credentials("meta")
        if not meta or not meta.get("access_token") or float(meta.get("expires_at", 0)) <= time.time():
            raise IntegrationError("Connect your Meta business account before selecting a WhatsApp number.")
        phone_number = next(
            (
                item for item in meta.get("whatsapp_phone_numbers", [])
                if isinstance(item, dict) and item.get("id") == phone_number_id
            ),
            None,
        )
        if not phone_number:
            raise IntegrationError("That WhatsApp number is not available in the connected Meta account.")
        waba_id = str(phone_number.get("waba_id", ""))
        if not waba_id:
            raise IntegrationError("The selected WhatsApp number has no associated business account.")
        async with httpx.AsyncClient(timeout=30) as client:
            await self._json_request(
                client,
                "POST",
                self._meta_url(f"{waba_id}/subscribed_apps"),
                headers={"Authorization": f"Bearer {meta['access_token']}"},
                params=self._meta_proof_params(meta["access_token"]),
            )
        meta["whatsapp_phone_number_id"] = phone_number_id
        meta["whatsapp_waba_id"] = waba_id
        self._save_credentials("meta", meta)

    async def _gmail_access_token(self, client: httpx.AsyncClient) -> dict[str, Any] | None:
        credentials = self._credentials("gmail")
        if not credentials:
            return None
        if float(credentials.get("expires_at", 0)) > time.time() + 60:
            return credentials
        config = self._require_env("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET")
        token = await self._json_request(
            client,
            "POST",
            GOOGLE_TOKEN_URL,
            data={
                "client_id": config["GOOGLE_CLIENT_ID"],
                "client_secret": config["GOOGLE_CLIENT_SECRET"],
                "refresh_token": credentials["refresh_token"],
                "grant_type": "refresh_token",
            },
        )
        credentials["access_token"] = token["access_token"]
        credentials["expires_at"] = time.time() + int(token.get("expires_in", 3600))
        self._save_credentials("gmail", credentials)
        return credentials

    async def sync_gmail(self, store: Any, on_message: Any | None = None) -> None:
        if not self._credentials("gmail"):
            return
        with self._sync_lock:
            if time.monotonic() - self._last_gmail_sync < 20:
                return
            self._last_gmail_sync = time.monotonic()

        async with httpx.AsyncClient(timeout=30) as client:
            credentials = await self._gmail_access_token(client)
            if not credentials:
                return
            headers = {"Authorization": f"Bearer {credentials['access_token']}"}
            profile = await self._json_request(
                client, "GET", f"{GMAIL_API}/users/me/profile", headers=headers
            )
            own_email = str(profile.get("emailAddress", credentials.get("email", ""))).lower()
            response = await self._json_request(
                client,
                "GET",
                f"{GMAIL_API}/users/me/messages",
                headers=headers,
                params={"q": "in:inbox -from:me newer_than:30d", "maxResults": 50},
            )
            known_ids = {
                message.provider_id
                for conversation in store.list(self.company_id)
                for message in conversation.messages
                if message.provider_id
            }
            for summary in response.get("messages", []):
                if (
                    not isinstance(summary, dict)
                    or not summary.get("id")
                    or str(summary["id"]) in known_ids
                ):
                    continue
                message = await self._json_request(
                    client,
                    "GET",
                    f"{GMAIL_API}/users/me/messages/{summary['id']}",
                    headers=headers,
                    params={"format": "full"},
                )
                payload = message.get("payload", {})
                headers_list = payload.get("headers", []) if isinstance(payload, dict) else []
                message_headers = {
                    item.get("name", "").lower(): item.get("value", "")
                    for item in headers_list
                    if isinstance(item, dict)
                }
                sender_name, sender_email = parseaddr(message_headers.get("from", ""))
                if not sender_email or sender_email.lower() == own_email:
                    continue
                body = self._gmail_text(payload)
                if not body:
                    body = str(message.get("snippet", ""))
                timestamp = message_headers.get("date", "")
                try:
                    created_at = parsedate_to_datetime(timestamp).astimezone(timezone.utc).isoformat()
                except (TypeError, ValueError, OverflowError):
                    created_at = datetime.fromtimestamp(
                        int(message.get("internalDate", 0)) / 1000,
                        tz=timezone.utc,
                    ).isoformat()
                conversation = store.receive_external_message(
                    channel="email",
                    thread_id=str(message.get("threadId", message["id"])),
                    provider_message_id=str(message["id"]),
                    sender_name=sender_name or sender_email,
                    sender_address=sender_email,
                    text=body,
                    created_at=created_at,
                    company_id=self.company_id,
                    provider_account_id=own_email,
                    subject=message_headers.get("subject", ""),
                    reply_to_header=message_headers.get("message-id", ""),
                )
                if on_message is not None and conversation is not None:
                    await on_message(conversation)

    @classmethod
    def _gmail_text(cls, payload: Any) -> str:
        if not isinstance(payload, dict):
            return ""
        body = payload.get("body")
        if payload.get("mimeType") == "text/plain" and isinstance(body, dict) and body.get("data"):
            raw = str(body["data"])
            try:
                return base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)).decode("utf-8", "replace")
            except (ValueError, TypeError):
                return ""
        for part in payload.get("parts", []):
            text = cls._gmail_text(part)
            if text:
                return text
        return ""

    def connected_for(self, channel: str, conversation: dict[str, Any] | None = None) -> bool:
        if channel == "email":
            return self._credentials("gmail") is not None
        meta = self._credentials("meta")
        if not meta or float(meta.get("expires_at", 0)) <= time.time():
            return False
        if channel == "whatsapp":
            phone_number_id = meta.get("whatsapp_phone_number_id")
            account_id = (conversation or {}).get("provider_account_id")
            return bool(
                meta.get("access_token")
                and phone_number_id
                and (not account_id or account_id == phone_number_id)
            )
        pages = meta.get("pages", [])
        account_id = (conversation or {}).get("provider_account_id")
        return any(
            page.get("access_token")
            and (
                not account_id
                or page.get("id") == account_id
                or page.get("instagram_business_account", {}).get("id") == account_id
            )
            and (channel == "facebook" or page.get("instagram_business_account"))
            for page in pages
            if isinstance(page, dict)
        )

    def status(self) -> dict[str, Any]:
        gmail = self._credentials("gmail")
        meta = self._credentials("meta")
        meta_active = bool(meta and meta.get("access_token") and float(meta.get("expires_at", 0)) > time.time())
        pages = meta.get("pages", []) if meta_active and meta else []
        instagram_pages = [
            {
                "id": page.get("instagram_business_account", {}).get("id"),
                "username": page.get("instagram_business_account", {}).get("username", ""),
                "page_name": page.get("name", ""),
            }
            for page in pages
            if isinstance(page, dict) and page.get("instagram_business_account")
        ]
        facebook_pages = [
            {"id": page.get("id"), "name": page.get("name", "")}
            for page in pages
            if isinstance(page, dict) and page.get("id")
        ]
        return {
            "vault_configured": self.vault.configured,
            "gmail": {
                "connected": bool(gmail),
                "email": gmail.get("email", "") if gmail else "",
                "configured": bool(os.getenv("GOOGLE_CLIENT_ID") and os.getenv("GOOGLE_CLIENT_SECRET")),
            },
            "meta": {
                "connected": meta_active,
                "facebook_pages": facebook_pages,
                "instagram_accounts": instagram_pages,
                "whatsapp_configured": bool(meta_active and meta and meta.get("whatsapp_phone_number_id")),
                "whatsapp_phone_number_id": meta.get("whatsapp_phone_number_id", "") if meta else "",
                "whatsapp_phone_numbers": meta.get("whatsapp_phone_numbers", []) if meta else [],
                "expires_at": datetime.fromtimestamp(
                    float(meta["expires_at"]), tz=timezone.utc
                ).isoformat() if meta and meta.get("expires_at") else "",
                "warnings": meta.get("subscription_warnings", []) if meta else [],
                "configured": bool(os.getenv("META_APP_ID") and os.getenv("META_APP_SECRET")),
                "webhook_verify_configured": bool(os.getenv("META_WEBHOOK_VERIFY_TOKEN")),
                "webhook_url": os.getenv("META_WEBHOOK_PUBLIC_URL", ""),
            },
        }

    async def send_message(self, conversation: dict[str, Any], text: str) -> str:
        channel = conversation["channel"]
        if channel == "email":
            return await self._send_gmail(conversation, text)
        if channel == "whatsapp":
            return await self._send_whatsapp(conversation, text)
        if channel in ("instagram", "facebook"):
            return await self._send_meta_page_message(conversation, text)
        raise IntegrationError(f"Unsupported messaging channel: {channel}")

    async def _send_gmail(self, conversation: dict[str, Any], text: str) -> str:
        if not conversation.get("email"):
            raise IntegrationError("This conversation has no email address to reply to.")
        async with httpx.AsyncClient(timeout=30) as client:
            credentials = await self._gmail_access_token(client)
            if not credentials:
                raise IntegrationError("Gmail is not connected.")
            message = EmailMessage()
            message["To"] = conversation["email"]
            message["From"] = credentials.get("email", "")
            subject = str(conversation.get("subject") or "Message from Studio North")
            message["Subject"] = subject if subject.lower().startswith("re:") else f"Re: {subject}"
            messages = conversation.get("messages", [])
            last_external = next(
                (
                    item
                    for item in reversed(messages)
                    if item.get("author") == "customer" and item.get("reply_to_header")
                ),
                None,
            )
            if last_external:
                message["In-Reply-To"] = last_external["reply_to_header"]
                message["References"] = last_external["reply_to_header"]
            message.set_content(text)
            raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii").rstrip("=")
            body: dict[str, Any] = {"raw": raw}
            if conversation.get("provider_thread_id"):
                body["threadId"] = conversation["provider_thread_id"]
            result = await self._json_request(
                client,
                "POST",
                f"{GMAIL_API}/users/me/messages/send",
                headers={"Authorization": f"Bearer {credentials['access_token']}"},
                json=body,
            )
        return str(result.get("id", ""))

    async def _send_whatsapp(self, conversation: dict[str, Any], text: str) -> str:
        meta = self._credentials("meta") or {}
        if not meta.get("access_token"):
            raise IntegrationError("Meta is not connected.")
        phone_number_id = str(meta.get("whatsapp_phone_number_id", ""))
        if not phone_number_id:
            raise IntegrationError("Select a WhatsApp Business phone number in channel settings first.")
        if (
            conversation.get("provider_account_id")
            and conversation["provider_account_id"] != phone_number_id
        ):
            raise IntegrationError("This conversation belongs to a different WhatsApp phone number.")
        recipient = conversation.get("provider_recipient_id")
        if not recipient:
            raise IntegrationError("This WhatsApp conversation has no provider recipient ID.")
        async with httpx.AsyncClient(timeout=30) as client:
            result = await self._json_request(
                client,
                "POST",
                self._meta_url(f"{phone_number_id}/messages"),
                headers={"Authorization": f"Bearer {meta['access_token']}"},
                params=self._meta_proof_params(meta["access_token"]),
                json={
                    "messaging_product": "whatsapp",
                    "recipient_type": "individual",
                    "to": recipient,
                    "type": "text",
                    "text": {"body": text},
                },
            )
        messages = result.get("messages", [])
        return str(messages[0].get("id", "")) if messages else ""

    async def send_whatsapp_template(
        self,
        conversation: dict[str, Any],
        template_name: str,
        language_code: str,
        body_parameters: list[str] | None = None,
    ) -> str:
        meta = self._credentials("meta") or {}
        if not meta.get("access_token"):
            raise IntegrationError("Meta is not connected.")
        phone_number_id = str(meta.get("whatsapp_phone_number_id", ""))
        if not phone_number_id:
            raise IntegrationError("Select a WhatsApp Business phone number in channel settings first.")
        if (
            conversation.get("provider_account_id")
            and conversation["provider_account_id"] != phone_number_id
        ):
            raise IntegrationError("This conversation belongs to a different WhatsApp phone number.")
        recipient = conversation.get("provider_recipient_id")
        if not recipient:
            raise IntegrationError("This WhatsApp conversation has no provider recipient ID.")

        template: dict[str, Any] = {
            "name": template_name,
            "language": {"code": language_code},
        }
        if body_parameters:
            template["components"] = [
                {
                    "type": "body",
                    "parameters": [
                        {
                            "type": "text",
                            "text": parameter.replace("{{name}}", str(conversation.get("name", ""))),
                        }
                        for parameter in body_parameters
                    ],
                }
            ]

        async with httpx.AsyncClient(timeout=30) as client:
            result = await self._json_request(
                client,
                "POST",
                self._meta_url(f"{phone_number_id}/messages"),
                headers={"Authorization": f"Bearer {meta['access_token']}"},
                params=self._meta_proof_params(meta["access_token"]),
                json={
                    "messaging_product": "whatsapp",
                    "recipient_type": "individual",
                    "to": recipient,
                    "type": "template",
                    "template": template,
                },
            )
        messages = result.get("messages", [])
        return str(messages[0].get("id", "")) if messages else ""

    @staticmethod
    def whatsapp_service_window_open(conversation: dict[str, Any]) -> bool:
        now = datetime.now(timezone.utc)
        received_at: list[datetime] = []
        for message in conversation.get("messages", []):
            if isinstance(message, dict) and message.get("author") == "customer":
                value = message.get("created_at")
            else:
                continue
            if not isinstance(value, str):
                continue
            try:
                timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError:
                continue
            if timestamp.tzinfo is None:
                timestamp = timestamp.replace(tzinfo=timezone.utc)
            received_at.append(timestamp.astimezone(timezone.utc))
        if not received_at:
            return False
        age = now - max(received_at)
        return timedelta(0) <= age < timedelta(hours=24)

    async def _send_meta_page_message(self, conversation: dict[str, Any], text: str) -> str:
        meta = self._credentials("meta") or {}
        account_id = conversation.get("provider_account_id")
        recipient = conversation.get("provider_recipient_id")
        if not account_id or not recipient:
            raise IntegrationError("This conversation is missing its Meta page or recipient ID.")
        page = next(
            (
                item
                for item in meta.get("pages", [])
                if isinstance(item, dict)
                and (
                    item.get("id") == account_id
                    or item.get("instagram_business_account", {}).get("id") == account_id
                )
            ),
            None,
        )
        if not page or not page.get("access_token"):
            raise IntegrationError("The Meta Page for this conversation is not connected.")
        async with httpx.AsyncClient(timeout=30) as client:
            result = await self._json_request(
                client,
                "POST",
                self._meta_url(f"{page['id']}/messages"),
                headers={"Authorization": f"Bearer {page['access_token']}"},
                params=self._meta_proof_params(page["access_token"]),
                json={
                    "recipient": {"id": recipient},
                    "message": {"text": text},
                    "messaging_type": "RESPONSE",
                },
            )
        return str(result.get("message_id", ""))

    async def fetch_meta_history(self) -> list[dict[str, Any]]:
        """Recent Messenger and Instagram conversations, with their latest text messages."""
        meta = self._credentials("meta")
        if not meta or float(meta.get("expires_at", 0)) <= time.time():
            raise IntegrationError("Connect Facebook or Instagram under Channels & integrations first.")
        threads: list[dict[str, Any]] = []
        failures: list[str] = []
        attempted = 0
        async with httpx.AsyncClient(timeout=30) as client:
            for page in meta.get("pages", []):
                if not page.get("id") or not page.get("access_token"):
                    continue
                accounts = [("facebook", "messenger", str(page["id"]))]
                instagram_id = str(page.get("instagram_business_account", {}).get("id") or "")
                if instagram_id:
                    accounts.append(("instagram", "instagram", instagram_id))
                for channel, platform, account_id in accounts:
                    attempted += 1
                    try:
                        result = await self._json_request(
                            client,
                            "GET",
                            self._meta_url(f"{page['id']}/conversations"),
                            headers={"Authorization": f"Bearer {page['access_token']}"},
                            params={
                                **self._meta_proof_params(page["access_token"]),
                                "platform": platform,
                                "fields": "participants,messages.limit(20){id,message,from,created_time}",
                                "limit": 25,
                            },
                        )
                    except ProviderAPIError as exc:
                        failures.append(f"{page.get('name', page['id'])} ({channel}): {exc}")
                        continue
                    for item in result.get("data", []):
                        thread = self._meta_thread(item, channel, account_id)
                        if thread:
                            threads.append(thread)
        if failures and len(failures) == attempted:
            raise ProviderAPIError(failures[0])
        return threads

    @staticmethod
    def _meta_thread(item: dict[str, Any], channel: str, account_id: str) -> dict[str, Any] | None:
        people = item.get("participants", {}).get("data", [])
        customer = next((person for person in people if str(person.get("id")) != account_id), None)
        if not customer or not customer.get("id"):
            return None
        customer_id = str(customer["id"])
        messages = []
        for message in item.get("messages", {}).get("data", []):
            if not message.get("id"):
                continue
            try:
                created = datetime.fromisoformat(str(message.get("created_time", "")))
            except ValueError:
                continue
            messages.append(
                {
                    "provider_id": str(message["id"]),
                    "text": str(message.get("message") or "[Attachment]"),
                    # Anything not from the customer was sent by the business.
                    "author": "customer" if str(message.get("from", {}).get("id")) == customer_id else "agent",
                    "created_at": created.astimezone(timezone.utc).isoformat(),
                }
            )
        if not messages:
            return None
        return {
            "channel": channel,
            "account_id": account_id,
            "customer_id": customer_id,
            "name": str(customer.get("name") or customer.get("username") or customer_id),
            "messages": sorted(messages, key=lambda entry: entry["created_at"]),
        }

    def valid_meta_signature(self, raw_body: bytes, signature: str | None) -> bool:
        app_secret = os.getenv("META_APP_SECRET")
        if not app_secret or not signature or not signature.startswith("sha256="):
            return False
        digest = hmac.new(app_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(signature.removeprefix("sha256="), digest)

    def parse_meta_webhook(self, payload: dict[str, Any]) -> list[IncomingMessage]:
        messages: list[IncomingMessage] = []
        object_type = payload.get("object", "")
        for entry in payload.get("entry", []):
            if not isinstance(entry, dict):
                continue
            account_id = str(entry.get("id", ""))

            for change in entry.get("changes", []):
                if not isinstance(change, dict) or change.get("field") != "messages":
                    continue
                value = change.get("value", {})
                if not isinstance(value, dict):
                    continue
                phone_id = str(value.get("metadata", {}).get("phone_number_id", ""))
                contacts = {
                    str(contact.get("wa_id", "")): contact
                    for contact in value.get("contacts", [])
                    if isinstance(contact, dict)
                }
                for item in value.get("messages", []):
                    if not isinstance(item, dict):
                        continue
                    text = self._whatsapp_text(item)
                    sender = str(item.get("from", ""))
                    if not sender or not text:
                        continue
                    contact = contacts.get(sender, {})
                    messages.append(
                        IncomingMessage(
                            channel="whatsapp",
                            thread_id=f"whatsapp:{phone_id}:{sender}",
                            provider_message_id=str(item.get("id", "")),
                            sender_name=str(contact.get("profile", {}).get("name") or sender),
                            sender_address=sender,
                            text=text,
                            created_at=self._timestamp(item.get("timestamp")),
                            provider_account_id=phone_id,
                            provider_recipient_id=sender,
                        )
                    )

            for event in entry.get("messaging", []):
                if not isinstance(event, dict):
                    continue
                item = event.get("message", {})
                sender = event.get("sender", {})
                if not isinstance(item, dict) or not isinstance(sender, dict):
                    continue
                # Echoes are copies of messages the page itself sent, including the AI's own replies.
                if item.get("is_echo"):
                    continue
                text = item.get("text")
                recipient_id = str(sender.get("id", ""))
                if not isinstance(text, str) or not text or not recipient_id:
                    continue
                channel = "instagram" if object_type == "instagram" else "facebook"
                messages.append(
                    IncomingMessage(
                        channel=channel,
                        thread_id=f"{channel}:{account_id}:{recipient_id}",
                        provider_message_id=str(item.get("mid", "")),
                        sender_name=recipient_id,
                        sender_address=recipient_id,
                        text=text,
                        created_at=self._timestamp(event.get("timestamp")),
                        provider_account_id=account_id,
                        provider_recipient_id=recipient_id,
                    )
                )
        return messages

    @staticmethod
    def _whatsapp_text(message: dict[str, Any]) -> str:
        message_type = message.get("type")
        if message_type == "text":
            return str(message.get("text", {}).get("body", ""))
        if message_type in ("image", "audio", "video", "document", "sticker"):
            return f"[{message_type.capitalize()} message]"
        return ""

    @staticmethod
    def _timestamp(value: Any) -> str:
        try:
            timestamp = float(value)
            if timestamp > 10_000_000_000:
                timestamp /= 1000
            return datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat()
        except (OSError, TypeError, ValueError, OverflowError):
            return datetime.now(timezone.utc).isoformat()


integrations = IntegrationService()
_integration_services = {DEFAULT_COMPANY_ID: integrations}
_integration_services_lock = RLock()


def get_integration_service(company_id: str = DEFAULT_COMPANY_ID) -> IntegrationService:
    with _integration_services_lock:
        service = _integration_services.get(company_id)
        if service is None:
            service = IntegrationService(
                company_id=company_id,
                vault=integrations.vault,
                states=integrations.states,
            )
            _integration_services[company_id] = service
        return service
