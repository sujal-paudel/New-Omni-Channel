from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Annotated, Any, Literal
from uuid import uuid4

import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse
from pydantic import AnyHttpUrl, BaseModel, Field
from rushdb.common import RushDBError

from .integrations import (
    DEFAULT_COMPANY_ID,
    IntegrationError,
    ProviderAPIError,
    get_integration_service,
    integrations,
)
from .modules.auth.models import UserRecord
from .core.permissions import is_super_admin, require_manager, require_super_admin

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

logger = logging.getLogger(__name__)


class Company(BaseModel):
    id: str
    name: str
    website: str
    logo_url: str = ""


class CompanyInput(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    website: AnyHttpUrl
    logo_url: str = Field(min_length=1, max_length=2048)


class MerchantFeatures(BaseModel):
    """Per-merchant switches: the super admin allows a feature, the merchant enables it."""

    company_id: str
    ai_auto_reply_allowed: bool = False
    ai_auto_reply_enabled: bool = False
    # Chats switched differently from the company-wide switch above.
    ai_auto_reply_chats: dict[str, bool] = Field(default_factory=dict)
    shared_inbox_allowed: bool = False
    shared_inbox_enabled: bool = False


class FeaturePermissionsInput(BaseModel):
    ai_auto_reply_allowed: bool | None = None
    shared_inbox_allowed: bool | None = None


class FeatureSettingsInput(BaseModel):
    ai_auto_reply_enabled: bool | None = None
    shared_inbox_enabled: bool | None = None


class Workspace(BaseModel):
    """What the signed-in user's inbox looks like once the feature switches are applied."""

    shared_inbox_allowed: bool
    shared_inbox_enabled: bool
    ai_auto_reply_allowed: bool
    ai_auto_reply_enabled: bool
    ai_auto_reply_chats: dict[str, bool]
    active_company_id: str
    companies: list[Company]


class Message(BaseModel):
    id: str
    conversation_id: str
    text: str
    author: str
    created_at: str
    provider_id: str = ""
    reply_to_header: str = ""
    ip_address: str = ""
    country: str = ""
    city: str = ""
    location: str = ""


class ChatAutoReplyInput(BaseModel):
    enabled: bool


class Conversation(BaseModel):
    id: str
    company_id: str = DEFAULT_COMPANY_ID
    name: str
    email: str
    channel: str
    avatar: str
    preview: str
    time: str
    unread: int = 0
    status: str = "open"
    source: Literal["demo", "manual", "provider"] = "manual"
    company: str = ""
    provider_thread_id: str = ""
    provider_account_id: str = ""
    provider_recipient_id: str = ""
    subject: str = ""
    ip_address: str = ""
    country: str = ""
    city: str = ""
    location: str = ""
    messages: list[Message] = Field(default_factory=list)


class MessageInput(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class AIReplyResponse(BaseModel):
    text: str


class WhatsAppTemplateInput(BaseModel):
    conversation_ids: list[str] = Field(min_length=1, max_length=100)
    template_name: str = Field(min_length=1, max_length=512, pattern=r"^[a-z0-9_]+$")
    language_code: str = Field(
        min_length=2,
        max_length=12,
        pattern=r"^[a-z]{2,3}(_[A-Z]{2,4})?$",
    )
    body_parameters: list[Annotated[str, Field(max_length=1024)]] = Field(
        default_factory=list,
        max_length=10,
    )
    confirmed_opt_in: bool = False


class WhatsAppPhoneNumberInput(BaseModel):
    phone_number_id: str = Field(min_length=1, max_length=128)


class ConversationInput(BaseModel):
    company_id: str = DEFAULT_COMPANY_ID
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=320)
    channel: Literal["instagram", "email", "whatsapp", "facebook"]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",", 1)[0].strip()
    return request.client.host if request.client else ""


async def geolocate_ip(ip_address: str) -> dict[str, str]:
    if not ip_address or ip_address in {"127.0.0.1", "::1", "localhost"}:
        return {"country": "", "city": "", "location": ""}
    base_url = os.getenv("IP_GEOLOCATION_URL", "https://ipapi.co").rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{base_url}/{ip_address}/json/")
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, ValueError):
        logger.warning("IP geolocation failed for %s", ip_address)
        return {"country": "", "city": "", "location": ""}
    if payload.get("error"):
        return {"country": "", "city": "", "location": ""}
    latitude = payload.get("latitude")
    longitude = payload.get("longitude")
    location = (
        f"{latitude},{longitude}"
        if latitude not in (None, "") and longitude not in (None, "")
        else ""
    )
    return {
        "country": str(payload.get("country_name") or payload.get("country") or ""),
        "city": str(payload.get("city") or ""),
        "location": location,
    }


class CompanyStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or Path(__file__).resolve().parents[1] / ".data" / "companies.json"
        self._lock = RLock()

    @staticmethod
    def _defaults() -> list[Company]:
        return [
            Company(
                id="bytecode-developers",
                name="Bytecode Developers",
                website="https://bytecodedevelopers.com/",
                logo_url="/bytecode-developers-mark.png",
            ),
            Company(
                id="brandcode-digital",
                name="Brandcode Digital",
                website="https://brandcodedigital.com.np/",
                logo_url="/brandcode-digital-mark.svg",
            ),
        ]

    def list(self) -> list[Company]:
        with self._lock:
            if not self.path.exists():
                companies = self._defaults()
                self._save(companies)
                return companies
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                if not isinstance(data, list):
                    raise ValueError("Company registry must be a JSON list.")
                return [Company.model_validate(item) for item in data]
            except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
                raise RuntimeError(f"Unable to read the company registry: {exc}") from exc

    def get(self, company_id: str) -> Company | None:
        return next((company for company in self.list() if company.id == company_id), None)

    def create(self, name: str, website: str, logo_url: str) -> Company:
        with self._lock:
            companies = self.list()
            company_id = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
            if not company_id:
                company_id = f"company-{uuid4().hex[:8]}"
            if any(company.id == company_id for company in companies):
                raise ValueError("A company with this name already exists.")
            company = Company(
                id=company_id,
                name=name.strip(),
                website=website.strip().rstrip("/"),
                logo_url=logo_url.strip(),
            )
            companies.append(company)
            self._save(companies)
            return company

    def _save(self, companies: list[Company]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps([company.model_dump() for company in companies], indent=2),
            encoding="utf-8",
        )
        os.replace(temporary, self.path)


class FeatureStore:
    FEATURES = ("ai_auto_reply", "shared_inbox")

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or Path(__file__).resolve().parents[1] / ".data" / "features.json"
        self._lock = RLock()

    def _load(self) -> dict[str, MerchantFeatures]:
        if not self.path.exists():
            return {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return {item["company_id"]: MerchantFeatures.model_validate(item) for item in data}
        except (OSError, UnicodeError, ValueError, KeyError, TypeError) as exc:
            raise RuntimeError(f"Unable to read merchant features: {exc}") from exc

    def get(self, company_id: str) -> MerchantFeatures:
        with self._lock:
            return self._load().get(company_id) or MerchantFeatures(company_id=company_id)

    def update(self, company_id: str, changes: dict[str, bool]) -> MerchantFeatures:
        with self._lock:
            records = self._load()
            values = (records.get(company_id) or MerchantFeatures(company_id=company_id)).model_dump()
            values.update(changes)
            # The company-wide switch applies to every chat.
            if "ai_auto_reply_enabled" in changes:
                values["ai_auto_reply_chats"] = {}
            # Withdrawing permission also switches the feature off, so that granting it
            # again never resumes automatic sending or data sharing by itself.
            for feature in self.FEATURES:
                if not values[f"{feature}_allowed"]:
                    values[f"{feature}_enabled"] = False
            if not values["ai_auto_reply_allowed"]:
                values["ai_auto_reply_chats"] = {}
            records[company_id] = MerchantFeatures.model_validate(values)
            self._save(records)
            return records[company_id]

    def set_chat_auto_reply(self, company_id: str, conversation_id: str, enabled: bool) -> MerchantFeatures:
        with self._lock:
            records = self._load()
            record = records.get(company_id) or MerchantFeatures(company_id=company_id)
            if enabled == record.ai_auto_reply_enabled:
                record.ai_auto_reply_chats.pop(conversation_id, None)
            else:
                record.ai_auto_reply_chats[conversation_id] = enabled
            records[company_id] = record
            self._save(records)
            return record

    def _save(self, records: dict[str, MerchantFeatures]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps([item.model_dump() for item in records.values()], indent=2),
            encoding="utf-8",
        )
        os.replace(temporary, self.path)


class HiddenStore:
    """What users deleted from the inbox.

    Meta offers no way to unsend for the customer, and history can be loaded again,
    so deletion is remembered here and applied whenever conversations are shown.
    """

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or Path(__file__).resolve().parents[1] / ".data" / "hidden.json"
        self._lock = RLock()

    def _load(self) -> dict[str, set[str]]:
        if not self.path.exists():
            return {"messages": set(), "conversations": set()}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return {"messages": set(data["messages"]), "conversations": set(data["conversations"])}
        except (OSError, UnicodeError, ValueError, KeyError, TypeError) as exc:
            raise RuntimeError(f"Unable to read deleted messages: {exc}") from exc

    @staticmethod
    def key(message: Message) -> str:
        # The provider's ID survives a fresh import; local messages only have their own.
        return message.provider_id or message.id

    def hide(self, messages: list[Message], conversation_id: str = "") -> None:
        with self._lock:
            data = self._load()
            data["messages"].update(self.key(message) for message in messages)
            if conversation_id:
                data["conversations"].add(conversation_id)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps({name: sorted(values) for name, values in data.items()}), encoding="utf-8")
            os.replace(temporary, self.path)

    def apply(self, conversations: list[Conversation]) -> list[Conversation]:
        """Copies without deleted content; a deleted chat returns when a new message arrives."""
        with self._lock:
            data = self._load()
        result = []
        for conversation in conversations:
            messages = [message for message in conversation.messages if self.key(message) not in data["messages"]]
            if len(messages) != len(conversation.messages):
                preview = messages[-1].text if messages else "No messages"
                conversation = conversation.model_copy(update={"messages": messages, "preview": preview})
            if messages or conversation.id not in data["conversations"]:
                result.append(conversation)
        return result


def seed_conversations() -> list[Conversation]:
    return [
        Conversation(
            id="conv-1",
            company_id="bytecode-developers",
            name="Olivia Rhye",
            email="olivia@untitledui.com",
            channel="instagram",
            avatar="OR",
            preview="That sounds perfect, thank you!",
            time="2m",
            unread=2,
            company="Untitled UI",
            source="demo",
            ip_address="203.0.113.10",
            country="Nepal",
            city="Kathmandu",
            location="27.7172,85.324",
            messages=[
                Message(id="m-1", conversation_id="conv-1", text="Hi! I saw your new collection and had a question about the sizing.", author="customer", created_at="10:24", ip_address="203.0.113.10", country="Nepal", city="Kathmandu", location="27.7172,85.324"),
                Message(id="m-2", conversation_id="conv-1", text="Hey Olivia! Happy to help. Which piece are you looking at?", author="agent", created_at="10:26", ip_address="203.0.113.10", country="Nepal", city="Kathmandu", location="27.7172,85.324"),
                Message(id="m-3", conversation_id="conv-1", text="The linen blazer in sand — is it true to size?", author="customer", created_at="10:27", ip_address="203.0.113.10", country="Nepal", city="Kathmandu", location="27.7172,85.324"),
                Message(id="m-4", conversation_id="conv-1", text="It is! If you're between sizes, we'd suggest sizing up for a more relaxed fit.", author="agent", created_at="10:29", ip_address="203.0.113.10", country="Nepal", city="Kathmandu", location="27.7172,85.324"),
                Message(id="m-5", conversation_id="conv-1", text="That sounds perfect, thank you!", author="customer", created_at="10:31", ip_address="203.0.113.10", country="Nepal", city="Kathmandu", location="27.7172,85.324"),
            ],
        ),
        Conversation(
            id="conv-2", company_id="bytecode-developers", name="Phoenix Baker", email="phoenix@acmecorp.com", channel="email",
            avatar="PB", preview="I've sent over the updated invoice.", time="18m",
            source="demo",
            ip_address="198.51.100.20",
            country="United Kingdom",
            city="London",
            location="51.5074,-0.1278",
            messages=[Message(id="m-6", conversation_id="conv-2", text="I've sent over the updated invoice.", author="customer", created_at="10:14", ip_address="198.51.100.20", country="United Kingdom", city="London", location="51.5074,-0.1278")],
        ),
        Conversation(
            id="conv-3", company_id="bytecode-developers", name="Lana Steiner", email="lana@velocity.io", channel="whatsapp",
            avatar="LS", preview="Can we move our call to tomorrow?", time="42m", unread=1,
            source="demo",
            ip_address="192.0.2.30",
            country="Singapore",
            city="Singapore",
            location="1.3521,103.8198",
            messages=[Message(id="m-7", conversation_id="conv-3", text="Can we move our call to tomorrow?", author="customer", created_at="09:50", ip_address="192.0.2.30", country="Singapore", city="Singapore", location="1.3521,103.8198")],
        ),
        Conversation(
            id="conv-4", company_id="brandcode-digital", name="Demi Wilkinson", email="demi@client.io", channel="facebook",
            avatar="DW", preview="Love the new designs ✨", time="1h",
            source="demo",
            ip_address="192.0.2.40",
            country="Australia",
            city="Sydney",
            location="-33.8688,151.2093",
            messages=[Message(id="m-8", conversation_id="conv-4", text="Love the new designs ✨", author="customer", created_at="09:32", ip_address="192.0.2.40", country="Australia", city="Sydney", location="-33.8688,151.2093")],
        ),
        Conversation(
            id="conv-5", company_id="brandcode-digital", name="Candice Wu", email="candice@tech.co", channel="instagram",
            avatar="CW", preview="Do you ship internationally?", time="2h",
            source="demo",
            ip_address="198.51.100.50",
            country="Canada",
            city="Toronto",
            location="43.6532,-79.3832",
            messages=[Message(id="m-9", conversation_id="conv-5", text="Do you ship internationally?", author="customer", created_at="08:41", ip_address="198.51.100.50", country="Canada", city="Toronto", location="43.6532,-79.3832")],
        ),
        Conversation(
            id="conv-6", company_id="brandcode-digital", name="Natali Craig", email="natali@smith.com", channel="email",
            avatar="NC", preview="Thanks for getting back to me.", time="3h",
            source="demo",
            ip_address="203.0.113.60",
            country="Nepal",
            city="Pokhara",
            location="28.2096,83.9856",
            messages=[Message(id="m-10", conversation_id="conv-6", text="Thanks for getting back to me.", author="customer", created_at="08:05", ip_address="203.0.113.60", country="Nepal", city="Pokhara", location="28.2096,83.9856")],
        ),
    ]


class ConversationStore:
    def __init__(self) -> None:
        self._conversations = seed_conversations()
        self._db: Any | None = None
        self._rushdb_error: str | None = None
        api_key = os.getenv("RUSHDB_API_KEY")
        engine_url = os.getenv("RUSHDB_ENGINE_URL")

        if api_key or engine_url:
            try:
                from rushdb import RushDB

                if api_key:
                    self._db = RushDB(api_key)
                else:
                    options: dict[str, Any] = {
                        "direct": True,
                        "engine_url": engine_url,
                    }
                    scope = os.getenv("RUSHDB_SCOPE")
                    if scope:
                        options["scope"] = scope
                    self._db = RushDB(os.getenv("RUSHDB_ENGINE_TOKEN", "local-token"), **options)
            except Exception as exc:
                self._rushdb_error = str(exc)
                raise RuntimeError(f"Unable to initialize RushDB: {exc}") from exc

    @property
    def mode(self) -> str:
        return "rushdb" if self._db is not None else "demo"

    def list(self, company_id: str | None = None) -> list[Conversation]:
        if self._db is None:
            conversations = self._conversations
            return [
                conversation
                for conversation in conversations
                if company_id is None or conversation.company_id == company_id
            ]

        items = self._find_all("CONVERSATION", 100)
        if not items:
            seeded = seed_conversations()
            for conversation in seeded:
                self._db.records.create(
                    label="CONVERSATION",
                    data=self._rushdb_data(conversation.model_dump(exclude={"messages"})),
                )
                for message in conversation.messages:
                    self._db.records.create(
                        label="MESSAGE",
                        data=self._rushdb_data(message.model_dump()),
                    )
            return [
                conversation
                for conversation in seeded
                if company_id is None or conversation.company_id == company_id
            ]

        conversations = [self._as_conversation(item) for item in items]
        messages = [self._as_message(item) for item in self._find_all("MESSAGE", 1000)]
        for conversation in conversations:
            conversation.messages = sorted(
                [message for message in messages if message.conversation_id == conversation.id],
                key=lambda message: message.created_at,
            )
            if conversation.messages:
                conversation.preview = conversation.messages[-1].text
        return [
            conversation
            for conversation in conversations
            if company_id is None or conversation.company_id == company_id
        ]

    def _find_all(self, label: str, page_size: int) -> list[Any]:
        items: list[Any] = []
        while True:
            result = self._db.records.find({"labels": [label], "limit": page_size, "skip": len(items)})
            page = list(getattr(result, "data", result) or [])
            items.extend(page)
            if len(page) < page_size:
                return items

    def import_history(self, company_id: str, threads: list[dict[str, Any]]) -> int:
        """Add provider messages that are not stored yet, reading the store only once."""
        existing = {item.provider_thread_id: item for item in self.list(company_id) if item.provider_thread_id}
        added = 0
        for thread in threads:
            thread_id = f"{thread['channel']}:{thread['account_id']}:{thread['customer_id']}"
            conversation = existing.get(thread_id)
            if conversation is None:
                conversation = self.create(
                    name=thread["name"],
                    email=thread["customer_id"],
                    channel=thread["channel"],
                    company_id=company_id,
                    provider_thread_id=thread_id,
                    provider_account_id=thread["account_id"],
                    provider_recipient_id=thread["customer_id"],
                    source="provider",
                )
                existing[thread_id] = conversation
            known = {message.provider_id for message in conversation.messages}
            for item in thread["messages"]:
                if item["provider_id"] in known:
                    continue
                message = Message(id=f"msg-{uuid4().hex[:12]}", conversation_id=conversation.id, **item)
                if self._db is not None:
                    self._db.records.create(label="MESSAGE", data=self._rushdb_data(message.model_dump()))
                conversation.messages.append(message)
                known.add(item["provider_id"])
                added += 1
            conversation.messages.sort(key=lambda message: message.created_at)
            if conversation.messages:
                conversation.preview = conversation.messages[-1].text
                conversation.time = conversation.messages[-1].created_at
        return added

    def add_message(
        self,
        conversation_id: str,
        text: str,
        provider_id: str = "",
    ) -> Conversation:
        conversation = self.get(conversation_id)
        if conversation is None:
            raise KeyError(conversation_id)
        message = Message(
            id=f"msg-{uuid4().hex[:12]}",
            conversation_id=conversation_id,
            text=text,
            author="agent",
            created_at=now_iso(),
            provider_id=provider_id,
        )
        if self._db is not None:
            self._db.records.create(
                label="MESSAGE",
                data=self._rushdb_data(message.model_dump()),
            )
        conversation.messages.append(message)
        conversation.preview = text
        conversation.time = "now"
        return conversation

    def create(
        self,
        name: str,
        email: str,
        channel: str,
        provider_thread_id: str = "",
        provider_account_id: str = "",
        provider_recipient_id: str = "",
        subject: str = "",
        source: Literal["demo", "manual", "provider"] = "manual",
        company_id: str = DEFAULT_COMPANY_ID,
        ip_address: str = "",
        country: str = "",
        city: str = "",
        location: str = "",
    ) -> Conversation:
        initials = "".join(part[0] for part in name.split()[:2]).upper()
        conversation = Conversation(
            id=f"conv-{uuid4().hex[:12]}",
            company_id=company_id,
            name=name,
            email=email,
            channel=channel,
            avatar=initials,
            preview="New conversation",
            time="now",
            provider_thread_id=provider_thread_id,
            provider_account_id=provider_account_id,
            provider_recipient_id=provider_recipient_id,
            subject=subject,
            source=source,
            ip_address=ip_address,
            country=country,
            city=city,
            location=location,
        )
        if self._db is not None:
            self._db.records.create(
                label="CONVERSATION",
                data=self._rushdb_data(conversation.model_dump(exclude={"messages"})),
            )
        self._conversations.insert(0, conversation)
        return conversation

    def receive_external_message(
        self,
        channel: str,
        thread_id: str,
        provider_message_id: str,
        sender_name: str,
        sender_address: str,
        text: str,
        created_at: str,
        provider_account_id: str = "",
        provider_recipient_id: str = "",
        subject: str = "",
        reply_to_header: str = "",
        company_id: str = DEFAULT_COMPANY_ID,
    ) -> Conversation | None:
        conversations = self.list(company_id)
        conversation = next(
            (
                item
                for item in conversations
                if item.company_id == company_id
                and item.channel == channel
                and item.provider_thread_id == thread_id
            ),
            None,
        )
        if conversation is not None and any(
            message.provider_id == provider_message_id
            for message in conversation.messages
        ):
            return None
        if conversation is None:
            conversation = self.create(
                name=sender_name or sender_address,
                email=sender_address,
                channel=channel,
                company_id=company_id,
                provider_thread_id=thread_id,
                provider_account_id=provider_account_id,
                provider_recipient_id=provider_recipient_id,
                subject=subject,
                source="provider",
            )
        message = Message(
            id=f"msg-{uuid4().hex[:12]}",
            conversation_id=conversation.id,
            text=text,
            author="customer",
            created_at=created_at,
            provider_id=provider_message_id,
            reply_to_header=reply_to_header,
            ip_address=conversation.ip_address,
            country=conversation.country,
            city=conversation.city,
            location=conversation.location,
        )
        if self._db is not None:
            self._db.records.create(
                label="MESSAGE",
                data=self._rushdb_data(message.model_dump()),
            )
        conversation.messages.append(message)
        conversation.preview = text
        conversation.time = created_at
        return conversation

    def get(self, conversation_id: str) -> Conversation | None:
        return next((item for item in self.list() if item.id == conversation_id), None)

    @staticmethod
    def _value(record: Any, key: str, default: Any = "") -> Any:
        getter = getattr(record, "get", None)
        if callable(getter):
            return getter(key, default)
        return getattr(record, key, default)

    @staticmethod
    def _rushdb_data(data: dict[str, Any]) -> dict[str, Any]:
        result = dict(data)
        result["app_id"] = str(result.pop("id"))
        return result

    @classmethod
    def _as_conversation(cls, record: Any) -> Conversation:
        props = cls._properties(record)
        props["id"] = str(props.get("app_id") or props.get("id") or cls._value(record, "id") or uuid4())
        if "source" not in props:
            props["source"] = "demo" if props["id"] in {
                "conv-1", "conv-2", "conv-3", "conv-4", "conv-5", "conv-6"
            } else "manual"
        props.setdefault("messages", [])
        return Conversation.model_validate(props)

    @classmethod
    def _as_message(cls, record: Any) -> Message:
        props = cls._properties(record)
        props["id"] = str(props.get("app_id") or props.get("id") or cls._value(record, "id") or uuid4())
        return Message.model_validate(props)

    @classmethod
    def _properties(cls, record: Any) -> dict[str, Any]:
        if isinstance(record, dict):
            return dict(record)
        properties = getattr(record, "properties", None)
        if isinstance(properties, dict):
            return dict(properties)
        keys = (
            "app_id", "id", "conversation_id", "company_id", "name", "email", "channel", "avatar",
            "preview", "time", "unread", "status", "company", "provider_thread_id",
            "provider_account_id", "provider_recipient_id", "subject", "source", "text", "author",
            "created_at", "provider_id", "reply_to_header", "ip_address", "country", "city", "location",
        )
        return {key: cls._value(record, key) for key in keys if cls._value(record, key, None) is not None}


store = ConversationStore()
companies = CompanyStore()
feature_store = FeatureStore()
hidden_store = HiddenStore()
app = FastAPI(title="Omni Channel Desk API", version="1.0.0")


@app.exception_handler(RushDBError)
async def handle_rushdb_error(request: Request, exc: RushDBError) -> JSONResponse:
    logger.warning(
        "RushDB request failed for %s %s (status=%s, code=%s)",
        request.method,
        request.url.path,
        exc.status,
        exc.code,
    )
    return JSONResponse(
        status_code=503,
        content={"detail": "Conversation storage is temporarily unavailable. Please retry shortly."},
    )


origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000",
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "database": store.mode}


def require_company(company_id: str) -> Company:
    company = companies.get(company_id)
    if company is None:
        raise HTTPException(status_code=404, detail="Company not found.")
    return company


def _authenticated_user(authorization: str | None = Header(default=None)) -> UserRecord:
    # Import lazily because dependencies also imports the legacy stores above.
    from .dependencies import get_current_user

    return get_current_user(authorization)


def _require_company_scope(company_id: str, user: UserRecord) -> None:
    if not is_super_admin(user) and company_id != user.company_id:
        raise HTTPException(status_code=403, detail="You cannot access another merchant's company.")


def visible_company_ids(user: UserRecord) -> set[str]:
    """Companies whose inbox the user may work in."""
    if is_super_admin(user):
        return {company.id for company in companies.list()}
    visible = {user.company_id}
    # Sharing is mutual: a merchant sees other inboxes only while sharing its own.
    if feature_store.get(user.company_id).shared_inbox_enabled:
        visible.update(
            company.id
            for company in companies.list()
            if feature_store.get(company.id).shared_inbox_enabled
        )
    return visible


def resolve_company_scope(company_id: str | None, user: UserRecord) -> set[str]:
    visible = visible_company_ids(user)
    if company_id is None:
        return visible
    if company_id not in visible:
        raise HTTPException(status_code=403, detail="You cannot access another merchant's company.")
    require_company(company_id)
    return {company_id}


def get_visible_conversation(conversation_id: str, user: UserRecord) -> Conversation:
    conversation = store.get(conversation_id)
    # Hidden conversations are reported as missing so their IDs are not confirmed.
    if (
        conversation is None
        or conversation.company_id not in visible_company_ids(user)
        or not hidden_store.apply([conversation])
    ):
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conversation


@app.get("/api/companies", response_model=list[Company])
def list_companies(user: UserRecord = Depends(_authenticated_user)) -> list[Company]:
    if is_super_admin(user):
        return companies.list()
    company = companies.get(user.company_id)
    return [company] if company is not None else []


@app.post("/api/companies", response_model=Company, status_code=201)
def create_company(body: CompanyInput, user: UserRecord = Depends(_authenticated_user)) -> Company:
    require_super_admin(user)
    try:
        return companies.create(body.name, str(body.website), body.logo_url)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.get("/api/workspace", response_model=Workspace)
def get_workspace(user: UserRecord = Depends(_authenticated_user)) -> Workspace:
    visible = visible_company_ids(user)
    return Workspace(
        **feature_store.get(user.company_id).model_dump(exclude={"company_id"}),
        active_company_id=user.company_id,
        companies=[company for company in companies.list() if company.id in visible],
    )


@app.get("/api/features", response_model=list[MerchantFeatures])
def list_features(user: UserRecord = Depends(_authenticated_user)) -> list[MerchantFeatures]:
    if is_super_admin(user):
        return [feature_store.get(company.id) for company in companies.list()]
    return [feature_store.get(user.company_id)]


@app.put("/api/features/{company_id}/permissions", response_model=MerchantFeatures)
def update_feature_permissions(
    company_id: str,
    body: FeaturePermissionsInput,
    user: UserRecord = Depends(_authenticated_user),
) -> MerchantFeatures:
    require_super_admin(user)
    require_company(company_id)
    return feature_store.update(company_id, body.model_dump(exclude_none=True))


@app.put("/api/features/{company_id}", response_model=MerchantFeatures)
def update_feature_settings(
    company_id: str,
    body: FeatureSettingsInput,
    user: UserRecord = Depends(_authenticated_user),
) -> MerchantFeatures:
    require_manager(user)
    _require_company_scope(company_id, user)
    require_company(company_id)
    changes = body.model_dump(exclude_none=True)
    current = feature_store.get(company_id).model_dump()
    for name, enabled in changes.items():
        if enabled and not current[name.replace("_enabled", "_allowed")]:
            raise HTTPException(
                status_code=403,
                detail="The super administrator has not enabled this feature for your company.",
            )
    return feature_store.update(company_id, changes)


@app.put("/api/conversations/{conversation_id}/auto-reply", response_model=MerchantFeatures)
def update_chat_auto_reply(
    conversation_id: str,
    body: ChatAutoReplyInput,
    user: UserRecord = Depends(_authenticated_user),
) -> MerchantFeatures:
    require_manager(user)
    conversation = get_visible_conversation(conversation_id, user)
    _require_company_scope(conversation.company_id, user)
    if body.enabled and not feature_store.get(conversation.company_id).ai_auto_reply_allowed:
        raise HTTPException(
            status_code=403,
            detail="The super administrator has not enabled this feature for your company.",
        )
    return feature_store.set_chat_auto_reply(conversation.company_id, conversation.id, body.enabled)


@app.get("/api/conversations", response_model=list[Conversation])
def list_conversations(
    company_id: str | None = Query(default=None),
    user: UserRecord = Depends(_authenticated_user),
) -> list[Conversation]:
    selected_ids = resolve_company_scope(company_id, user)
    return hidden_store.apply([item for item in store.list() if item.company_id in selected_ids])


@app.get("/api/dashboard")
def dashboard_report(
    company_id: str | None = Query(default=None),
    user: UserRecord = Depends(_authenticated_user),
) -> dict[str, Any]:
    selected_ids = resolve_company_scope(company_id, user)
    selected_companies = [company for company in companies.list() if company.id in selected_ids]
    conversations = hidden_store.apply([
        conversation
        for conversation in store.list()
        if conversation.company_id in selected_ids
    ])
    channel_counts = {
        channel: sum(
            conversation.channel == channel
            for conversation in conversations
            for message in conversation.messages
        )
        for channel in ("email", "instagram", "whatsapp", "facebook")
    }
    message_items = [
        {
            "id": message.id,
            "conversation_id": conversation.id,
            "company_id": conversation.company_id,
            "company_name": next(
                (company.name for company in selected_companies if company.id == conversation.company_id),
                "Company",
            ),
            "contact_name": conversation.name,
            "channel": conversation.channel,
            "author": message.author,
            "text": message.text,
            "created_at": message.created_at,
            "ip_address": message.ip_address,
            "country": message.country,
            "city": message.city,
            "location": message.location,
        }
        for conversation in conversations
        for message in conversation.messages
    ]
    message_items.sort(
        key=lambda item: item["created_at"],
        reverse=True,
    )
    company_reports = []
    for company in selected_companies:
        company_conversations = [
            conversation
            for conversation in conversations
            if conversation.company_id == company.id
        ]
        status = get_integration_service(company.id).status()
        company_reports.append(
            {
                "id": company.id,
                "name": company.name,
                "logo_url": company.logo_url,
                "conversation_count": len(company_conversations),
                "message_count": sum(
                    len(conversation.messages) for conversation in company_conversations
                ),
                "unread_count": sum(conversation.unread for conversation in company_conversations),
                "channels": {
                    channel: sum(
                        conversation.channel == channel
                        for conversation in company_conversations
                        for message in conversation.messages
                    )
                    for channel in ("email", "instagram", "whatsapp", "facebook")
                },
                "integrations": {
                    "gmail": status["gmail"]["connected"],
                    "facebook": bool(status["meta"]["facebook_pages"]),
                    "instagram": bool(status["meta"]["instagram_accounts"]),
                    "whatsapp": status["meta"]["whatsapp_configured"],
                },
                "locations": {
                    "countries": sorted({
                        message.country
                        for conversation in company_conversations
                        for message in conversation.messages
                        if message.country
                    }),
                    "cities": sorted({
                        message.city
                        for conversation in company_conversations
                        for message in conversation.messages
                        if message.city
                    }),
                    "locations": sorted({
                        message.location
                        for conversation in company_conversations
                        for message in conversation.messages
                        if message.location
                    }),
                    "ip_addresses": sorted({
                        message.ip_address
                        for conversation in company_conversations
                        for message in conversation.messages
                        if message.ip_address
                    }),
                },
            }
        )

    return {
        "scope": company_id,
        "totals": {
            "companies": len(selected_companies),
            "conversations": len(conversations),
            "messages": sum(len(conversation.messages) for conversation in conversations),
            "unread": sum(conversation.unread for conversation in conversations),
        },
        "channels": channel_counts,
        "companies": company_reports,
        "latest_messages": message_items[:10],
    }


@app.post("/api/conversations", response_model=Conversation)
async def create_conversation(
    request: Request,
    body: ConversationInput,
    user: UserRecord = Depends(_authenticated_user),
) -> Conversation:
    resolve_company_scope(body.company_id, user)
    ip_address = client_ip(request)
    geo = await geolocate_ip(ip_address)
    return store.create(
        body.name.strip(),
        body.email.strip(),
        body.channel,
        company_id=body.company_id,
        ip_address=ip_address,
        **geo,
    )


@app.post("/api/conversations/{conversation_id}/messages", response_model=Conversation)
async def send_message(
    conversation_id: str,
    body: MessageInput,
    user: UserRecord = Depends(_authenticated_user),
) -> Conversation:
    conversation = get_visible_conversation(conversation_id, user)
    try:
        if (
            conversation.channel == "whatsapp"
            and conversation.source == "provider"
            and not integrations.whatsapp_service_window_open(conversation.model_dump())
        ):
            raise HTTPException(
                status_code=422,
                detail="WhatsApp free-form replies are only available within 24 hours of the customer's last message. Send an approved template instead.",
            )
        provider_id = ""
        integration_service = get_integration_service(conversation.company_id)
        if conversation.source == "provider" and integration_service.connected_for(
            conversation.channel,
            conversation.model_dump(),
        ):
            try:
                provider_id = await integration_service.send_message(
                    conversation.model_dump(),
                    body.text.strip(),
                )
            except IntegrationError as exc:
                raise HTTPException(status_code=502, detail=str(exc)) from exc
        elif conversation.source == "provider":
            raise HTTPException(
                status_code=503,
                detail=f"The {conversation.channel} account for this company is not connected.",
            )
        return hidden_store.apply([store.add_message(conversation_id, body.text.strip(), provider_id)])[0]
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Conversation not found") from exc


@app.post("/api/conversations/{conversation_id}/ai-reply", response_model=AIReplyResponse)
async def generate_ai_reply(
    conversation_id: str,
    user: UserRecord = Depends(_authenticated_user),
) -> AIReplyResponse:
    conversation = get_visible_conversation(conversation_id, user)
    return await _generate_ai_reply(conversation)


async def _generate_ai_reply(conversation: Conversation) -> AIReplyResponse:
    # Deleted messages are not sent to the AI.
    conversation = next(iter(hidden_store.apply([conversation])), conversation)

    base_url = os.getenv("OMNI_ROUTER_BASE_URL", "https://api.omnirouter.ai/v1").rstrip("/")
    model = os.getenv("OMNI_ROUTER_MODEL", "free")
    api_key = os.getenv("OMNI_ROUTER_API_KEY", "").strip()
    messages = [
        {
            "role": "system",
            "content": (
                "You are a helpful customer support agent. Reply concisely and professionally "
                "to the customer's latest message. Use only the supplied conversation context. "
                "Do not invent policies, prices, account details, or commitments. "
                "Return only the reply text, without labels or quotation marks."
            ),
        },
        {
            "role": "system",
            "content": (
                f"Customer: {conversation.name}. Channel: {conversation.channel}. "
                f"Inbox owner: {conversation.company_id}."
            ),
        },
        *[
            {
                "role": "assistant" if message.author == "agent" else "user",
                "content": message.text,
            }
            for message in conversation.messages[-20:]
        ],
    ]
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{base_url}/chat/completions",
                headers=headers,
                json={
                    "model": model,
                    "messages": messages,
                    "temperature": 0.3,
                    "max_tokens": 500,
                },
            )
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        logger.exception("Omni Router reply generation failed")
        raise HTTPException(
            status_code=502,
            detail="AI reply generation failed. Check the Omni Router configuration and try again.",
        ) from exc

    try:
        text = payload["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, TypeError, AttributeError) as exc:
        raise HTTPException(
            status_code=502,
            detail="Omni Router returned an invalid response.",
        ) from exc
    if not text:
        raise HTTPException(status_code=502, detail="Omni Router returned an empty reply.")
    return AIReplyResponse(text=text)


async def auto_reply_to_conversation(conversation: Conversation) -> bool:
    features = feature_store.get(conversation.company_id)
    if not features.ai_auto_reply_chats.get(conversation.id, features.ai_auto_reply_enabled):
        return False
    integration_service = get_integration_service(conversation.company_id)
    if not integration_service.connected_for(conversation.channel, conversation.model_dump()):
        logger.warning(
            "Skipping AI auto-reply for %s because its channel is not connected.",
            conversation.id,
        )
        return False
    try:
        reply = await _generate_ai_reply(conversation)
        provider_id = await integration_service.send_message(
            conversation.model_dump(),
            reply.text,
        )
        store.add_message(conversation.id, reply.text, provider_id)
        return True
    except (HTTPException, IntegrationError) as exc:
        logger.warning("AI auto-reply failed for %s: %s", conversation.id, exc)
        return False


CHAT_CHANNELS = ("facebook", "instagram")


def _own_chat(conversation_id: str, user: UserRecord) -> Conversation:
    conversation = get_visible_conversation(conversation_id, user)
    if conversation.channel not in CHAT_CHANNELS:
        raise HTTPException(status_code=400, detail="Only Facebook and Instagram chats can be deleted.")
    # A shared inbox lets other companies read and reply, not delete.
    _require_company_scope(conversation.company_id, user)
    return conversation


@app.delete("/api/conversations/{conversation_id}/messages/{message_id}", status_code=204)
def delete_message(
    conversation_id: str,
    message_id: str,
    user: UserRecord = Depends(_authenticated_user),
) -> None:
    conversation = _own_chat(conversation_id, user)
    message = next((item for item in conversation.messages if item.id == message_id), None)
    if message is None:
        raise HTTPException(status_code=404, detail="Message not found.")
    hidden_store.hide([message])


@app.delete("/api/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: str, user: UserRecord = Depends(_authenticated_user)) -> None:
    conversation = _own_chat(conversation_id, user)
    hidden_store.hide(conversation.messages, conversation.id)


@app.post("/api/meta/history")
async def load_meta_history(
    company_id: str = Query(),
    user: UserRecord = Depends(_authenticated_user),
) -> dict[str, int]:
    _require_company_scope(company_id, user)
    require_company(company_id)
    try:
        threads = await get_integration_service(company_id).fetch_meta_history()
    except IntegrationError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"conversations": len(threads), "new_messages": store.import_history(company_id, threads)}


@app.post("/api/whatsapp/templates/send")
async def send_whatsapp_template(
    body: WhatsAppTemplateInput,
    user: UserRecord = Depends(_authenticated_user),
) -> dict[str, Any]:
    if not body.confirmed_opt_in:
        raise HTTPException(
            status_code=422,
            detail="Confirm that every selected recipient has opted in to WhatsApp messages.",
        )
    conversations: list[Conversation] = []
    for conversation_id in dict.fromkeys(body.conversation_ids):
        conversation = store.get(conversation_id)
        integration_service = (
            get_integration_service(conversation.company_id)
            if conversation is not None
            else None
        )
        if (
            conversation is None
            # Bulk campaigns stay within the sender's own company, even in a shared inbox.
            or (not is_super_admin(user) and conversation.company_id != user.company_id)
            or conversation.channel != "whatsapp"
            or conversation.source != "provider"
            or not conversation.provider_recipient_id
            or integration_service is None
            or not integration_service.connected_for("whatsapp", conversation.model_dump())
        ):
            raise HTTPException(
                status_code=422,
                detail="Recipients must be existing provider-linked WhatsApp conversations on the connected phone number.",
            )
        conversations.append(conversation)

    results: list[dict[str, Any]] = []
    for conversation in conversations:
        integration_service = get_integration_service(conversation.company_id)
        try:
            provider_id = await integration_service.send_whatsapp_template(
                conversation.model_dump(),
                body.template_name,
                body.language_code,
                body.body_parameters,
            )
        except IntegrationError as exc:
            results.append({
                "conversation_id": conversation.id,
                "name": conversation.name,
                "sent": False,
                "error": str(exc),
            })
            continue
        updated = store.add_message(
            conversation.id,
            f"[WhatsApp template: {body.template_name}]",
            provider_id,
        )
        results.append({
            "conversation_id": conversation.id,
            "name": conversation.name,
            "sent": True,
            "conversation": hidden_store.apply([updated])[0].model_dump(),
        })

    sent = sum(1 for result in results if result["sent"])
    return {"sent": sent, "failed": len(results) - sent, "results": results}


def _oauth_redirect(
    provider: Literal["gmail", "meta"],
    request: Request,
    company_id: str,
) -> RedirectResponse:
    require_company(company_id)
    integration_service = get_integration_service(company_id)
    try:
        if provider == "gmail":
            authorization_url, state = integration_service.gmail_authorization_url()
        else:
            authorization_url, state = integration_service.meta_authorization_url()
    except IntegrationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    response = RedirectResponse(authorization_url, status_code=303)
    response.set_cookie(
        key=_oauth_cookie_name(provider, state),
        value=state,
        max_age=600,
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="lax",
    )
    return response


def _oauth_authorization_response(
    provider: Literal["gmail", "meta"],
    request: Request,
    company_id: str,
) -> JSONResponse:
    require_company(company_id)
    integration_service = get_integration_service(company_id)
    try:
        if provider == "gmail":
            authorization_url, state = integration_service.gmail_authorization_url()
        else:
            authorization_url, state = integration_service.meta_authorization_url()
    except IntegrationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    response = JSONResponse({"authorization_url": authorization_url})
    response.set_cookie(
        key=_oauth_cookie_name(provider, state),
        value=state,
        max_age=600,
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="lax",
    )
    return response


def _oauth_cookie_name(provider: str, state: str) -> str:
    digest = hashlib.sha256(state.encode("utf-8")).hexdigest()
    return f"oauth_state_{provider}_{digest}"


def _validate_oauth_state(
    provider: Literal["gmail", "meta"],
    request: Request,
    state: str,
) -> str:
    cookie = request.cookies.get(_oauth_cookie_name(provider, state), "")
    if not cookie or not hmac.compare_digest(cookie, state):
        raise HTTPException(status_code=400, detail="OAuth state is invalid or expired. Please reconnect.")
    company_id = integrations.states.consume_company(state, provider)
    if company_id is None:
        raise HTTPException(status_code=400, detail="OAuth state is invalid or expired. Please reconnect.")
    if companies.get(company_id) is None:
        raise HTTPException(status_code=400, detail="OAuth state belongs to an unknown company.")
    return company_id


@app.get("/api/integrations/status")
def integration_status(
    company_id: str = Query(default=DEFAULT_COMPANY_ID),
    user: UserRecord = Depends(_authenticated_user),
) -> dict[str, Any]:
    _require_company_scope(company_id, user)
    require_company(company_id)
    try:
        return get_integration_service(company_id).status()
    except IntegrationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.put("/api/integrations/whatsapp/phone-number")
async def select_whatsapp_phone_number(
    body: WhatsAppPhoneNumberInput,
    company_id: str = Query(default=DEFAULT_COMPANY_ID),
    user: UserRecord = Depends(_authenticated_user),
) -> dict[str, Any]:
    require_super_admin(user)
    require_company(company_id)
    integration_service = get_integration_service(company_id)
    try:
        await integration_service.select_whatsapp_phone_number(body.phone_number_id)
        return integration_service.status()["meta"]
    except ProviderAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except IntegrationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/integrations/gmail/connect")
def connect_gmail(
    request: Request,
    company_id: str = Query(default=DEFAULT_COMPANY_ID),
    user: UserRecord = Depends(_authenticated_user),
) -> RedirectResponse:
    require_super_admin(user)
    return _oauth_redirect("gmail", request, company_id)


@app.post("/api/integrations/{provider}/authorize")
def authorize_integration(
    provider: Literal["gmail", "meta"],
    request: Request,
    company_id: str = Query(default=DEFAULT_COMPANY_ID),
    user: UserRecord = Depends(_authenticated_user),
) -> JSONResponse:
    require_super_admin(user)
    return _oauth_authorization_response(provider, request, company_id)


@app.get("/api/integrations/gmail/callback")
async def gmail_callback(
    request: Request,
    code: str | None = None,
    state: str = Query(min_length=16),
    error: str | None = None,
) -> RedirectResponse:
    company_id = _validate_oauth_state("gmail", request, state)
    if error:
        return RedirectResponse(
            f"{integrations.frontend_url}/settings/integrations?company_id={company_id}&error=gmail",
            status_code=303,
        )
    if not code:
        raise HTTPException(status_code=400, detail="Google did not return an authorization code.")
    integration_service = get_integration_service(company_id)
    try:
        await integration_service.complete_gmail_oauth(code)
    except IntegrationError as exc:
        logger.warning("Gmail OAuth completion failed: %s", exc)
        return RedirectResponse(
            f"{integrations.frontend_url}/settings/integrations?company_id={company_id}&error=gmail",
            status_code=303,
        )
    response = RedirectResponse(
        f"{integrations.frontend_url}/settings/integrations?company_id={company_id}&connected=gmail",
        status_code=303,
    )
    response.delete_cookie(_oauth_cookie_name("gmail", state))
    return response


@app.get("/api/integrations/meta/connect")
def connect_meta(
    request: Request,
    company_id: str = Query(default=DEFAULT_COMPANY_ID),
    user: UserRecord = Depends(_authenticated_user),
) -> RedirectResponse:
    require_super_admin(user)
    return _oauth_redirect("meta", request, company_id)


@app.get("/api/integrations/meta/callback")
async def meta_callback(
    request: Request,
    code: str | None = None,
    state: str = Query(min_length=16),
    error: str | None = None,
) -> RedirectResponse:
    company_id = _validate_oauth_state("meta", request, state)
    if error:
        return RedirectResponse(
            f"{integrations.frontend_url}/settings/integrations?company_id={company_id}&error=meta",
            status_code=303,
        )
    if not code:
        raise HTTPException(status_code=400, detail="Meta did not return an authorization code.")
    integration_service = get_integration_service(company_id)
    try:
        await integration_service.complete_meta_oauth(code)
    except IntegrationError as exc:
        logger.warning("Meta OAuth completion failed: %s", exc)
        return RedirectResponse(
            f"{integrations.frontend_url}/settings/integrations?company_id={company_id}&error=meta",
            status_code=303,
        )
    response = RedirectResponse(
        f"{integrations.frontend_url}/settings/integrations?company_id={company_id}&connected=meta",
        status_code=303,
    )
    response.delete_cookie(_oauth_cookie_name("meta", state))
    return response


@app.delete("/api/integrations/{provider}")
def disconnect_integration(
    provider: Literal["gmail", "meta"],
    company_id: str = Query(default=DEFAULT_COMPANY_ID),
    user: UserRecord = Depends(_authenticated_user),
) -> dict[str, str]:
    require_super_admin(user)
    require_company(company_id)
    integration_service = get_integration_service(company_id)
    try:
        integration_service.disconnect(provider)
    except IntegrationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"status": "disconnected", "provider": provider}


@app.post("/api/integrations/sync")
async def sync_integrations(
    company_id: str | None = Query(default=None),
    user: UserRecord = Depends(_authenticated_user),
) -> dict[str, int]:
    require_super_admin(user)
    if company_id is not None:
        require_company(company_id)
        selected_companies = [company_id]
    else:
        selected_companies = [company.id for company in companies.list()]
    try:
        for selected_company in selected_companies:
            await get_integration_service(selected_company).sync_gmail(
                store,
                on_message=auto_reply_to_conversation,
            )
    except IntegrationError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"synced": sum(len(store.list(item)) for item in selected_companies)}


@app.get("/api/webhooks/meta")
def verify_meta_webhook(request: Request) -> PlainTextResponse:
    verify_token = os.getenv("META_WEBHOOK_VERIFY_TOKEN")
    if not verify_token:
        raise HTTPException(status_code=503, detail="META_WEBHOOK_VERIFY_TOKEN is not configured.")
    if (
        request.query_params.get("hub.mode") != "subscribe"
        or not hmac.compare_digest(
            request.query_params.get("hub.verify_token", ""),
            verify_token,
        )
    ):
        raise HTTPException(status_code=403, detail="Meta webhook verification failed.")
    challenge = request.query_params.get("hub.challenge", "")
    return PlainTextResponse(challenge)


@app.post("/api/webhooks/meta")
async def receive_meta_webhook(request: Request) -> dict[str, bool]:
    raw_body = await request.body()
    if not integrations.valid_meta_signature(raw_body, request.headers.get("x-hub-signature-256")):
        raise HTTPException(status_code=403, detail="Invalid Meta webhook signature.")
    try:
        payload = json.loads(raw_body)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="Webhook body must be valid JSON.") from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Webhook body must be a JSON object.")
    for message in integrations.parse_meta_webhook(payload):
        matching_companies = [
            company
            for company in companies.list()
            if get_integration_service(company.id).connected_for(
                message.channel,
                {"provider_account_id": message.provider_account_id},
            )
        ]
        if len(matching_companies) > 1:
            raise HTTPException(
                status_code=409,
                detail="This Meta account is connected to multiple companies; disconnect the duplicate integration.",
            )
        if not matching_companies:
            logger.warning(
                "Ignoring Meta webhook message for an unlinked %s account %s",
                message.channel,
                message.provider_account_id,
            )
            continue
        conversation = store.receive_external_message(
            channel=message.channel,
            thread_id=message.thread_id,
            provider_message_id=message.provider_message_id,
            sender_name=message.sender_name,
            sender_address=message.sender_address,
            text=message.text,
            created_at=message.created_at,
            company_id=matching_companies[0].id,
            provider_account_id=message.provider_account_id,
            provider_recipient_id=message.provider_recipient_id,
            subject=message.subject,
            reply_to_header=message.reply_to_header,
        )
        if conversation is not None:
            await auto_reply_to_conversation(conversation)
    return {"received": True}
