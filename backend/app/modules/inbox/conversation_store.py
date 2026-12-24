from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Literal
from ...core.ids import BRANDCODE_COMPANY_ID, BYTECODE_COMPANY_ID, new_id, stable_id

from .models import Conversation, Message, now_iso
from ...integrations import DEFAULT_COMPANY_ID

logger = logging.getLogger("app.legacy_main")


DEMO_CHAT = {number: stable_id(f"demo-conversation-{number}") for number in range(1, 7)}


def ago(minutes: int) -> datetime:
    return datetime.now(timezone.utc) - timedelta(minutes=minutes)


def seed_conversations() -> list[Conversation]:
    return [
        Conversation(
            id=DEMO_CHAT[1],
            company_id=BYTECODE_COMPANY_ID,
            name="Olivia Rhye",
            email="olivia@untitledui.com",
            channel="instagram",
            avatar="OR",
            preview="That sounds perfect, thank you!",
            unread=2,
            company="Untitled UI",
            source="demo",
            ip_address="203.0.113.10",
            country="Nepal",
            city="Kathmandu",
            location="27.7172,85.324",
            messages=[
                Message(id=stable_id("demo-message-1"), conversation_id=DEMO_CHAT[1], text="Hi! I saw your new collection and had a question about the sizing.", author="customer", created_at=ago(9), ip_address="203.0.113.10", country="Nepal", city="Kathmandu", location="27.7172,85.324"),
                Message(id=stable_id("demo-message-2"), conversation_id=DEMO_CHAT[1], text="Hey Olivia! Happy to help. Which piece are you looking at?", author="agent", created_at=ago(7), ip_address="203.0.113.10", country="Nepal", city="Kathmandu", location="27.7172,85.324"),
                Message(id=stable_id("demo-message-3"), conversation_id=DEMO_CHAT[1], text="The linen blazer in sand — is it true to size?", author="customer", created_at=ago(6), ip_address="203.0.113.10", country="Nepal", city="Kathmandu", location="27.7172,85.324"),
                Message(id=stable_id("demo-message-4"), conversation_id=DEMO_CHAT[1], text="It is! If you're between sizes, we'd suggest sizing up for a more relaxed fit.", author="agent", created_at=ago(4), ip_address="203.0.113.10", country="Nepal", city="Kathmandu", location="27.7172,85.324"),
                Message(id=stable_id("demo-message-5"), conversation_id=DEMO_CHAT[1], text="That sounds perfect, thank you!", author="customer", created_at=ago(2), ip_address="203.0.113.10", country="Nepal", city="Kathmandu", location="27.7172,85.324"),
            ],
        ),
        Conversation(
            id=DEMO_CHAT[2], company_id=BYTECODE_COMPANY_ID, name="Phoenix Baker", email="phoenix@acmecorp.com", channel="email",
            avatar="PB", preview="I've sent over the updated invoice.",
            source="demo",
            ip_address="198.51.100.20",
            country="United Kingdom",
            city="London",
            location="51.5074,-0.1278",
            messages=[Message(id=stable_id("demo-message-6"), conversation_id=DEMO_CHAT[2], text="I've sent over the updated invoice.", author="customer", created_at=ago(18), ip_address="198.51.100.20", country="United Kingdom", city="London", location="51.5074,-0.1278")],
        ),
        Conversation(
            id=DEMO_CHAT[3], company_id=BYTECODE_COMPANY_ID, name="Lana Steiner", email="lana@velocity.io", channel="whatsapp",
            avatar="LS", preview="Can we move our call to tomorrow?", unread=1,
            source="demo",
            ip_address="192.0.2.30",
            country="Singapore",
            city="Singapore",
            location="1.3521,103.8198",
            messages=[Message(id=stable_id("demo-message-7"), conversation_id=DEMO_CHAT[3], text="Can we move our call to tomorrow?", author="customer", created_at=ago(42), ip_address="192.0.2.30", country="Singapore", city="Singapore", location="1.3521,103.8198")],
        ),
        Conversation(
            id=DEMO_CHAT[4], company_id=BRANDCODE_COMPANY_ID, name="Demi Wilkinson", email="demi@client.io", channel="facebook",
            avatar="DW", preview="Love the new designs ✨",
            source="demo",
            ip_address="192.0.2.40",
            country="Australia",
            city="Sydney",
            location="-33.8688,151.2093",
            messages=[Message(id=stable_id("demo-message-8"), conversation_id=DEMO_CHAT[4], text="Love the new designs ✨", author="customer", created_at=ago(60), ip_address="192.0.2.40", country="Australia", city="Sydney", location="-33.8688,151.2093")],
        ),
        Conversation(
            id=DEMO_CHAT[5], company_id=BRANDCODE_COMPANY_ID, name="Candice Wu", email="candice@tech.co", channel="instagram",
            avatar="CW", preview="Do you ship internationally?",
            source="demo",
            ip_address="198.51.100.50",
            country="Canada",
            city="Toronto",
            location="43.6532,-79.3832",
            messages=[Message(id=stable_id("demo-message-9"), conversation_id=DEMO_CHAT[5], text="Do you ship internationally?", author="customer", created_at=ago(120), ip_address="198.51.100.50", country="Canada", city="Toronto", location="43.6532,-79.3832")],
        ),
        Conversation(
            id=DEMO_CHAT[6], company_id=BRANDCODE_COMPANY_ID, name="Natali Craig", email="natali@smith.com", channel="email",
            avatar="NC", preview="Thanks for getting back to me.",
            source="demo",
            ip_address="203.0.113.60",
            country="Nepal",
            city="Pokhara",
            location="28.2096,83.9856",
            messages=[Message(id=stable_id("demo-message-10"), conversation_id=DEMO_CHAT[6], text="Thanks for getting back to me.", author="customer", created_at=ago(180), ip_address="203.0.113.60", country="Nepal", city="Pokhara", location="28.2096,83.9856")],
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
                message = Message(id=new_id(), conversation_id=conversation.id, **item)
                if self._db is not None:
                    self._db.records.create(label="MESSAGE", data=self._rushdb_data(message.model_dump()))
                conversation.messages.append(message)
                known.add(item["provider_id"])
                added += 1
            conversation.messages.sort(key=lambda message: message.created_at)
            if conversation.messages:
                conversation.preview = conversation.messages[-1].text
                conversation.last_message_at = conversation.messages[-1].created_at
        return added

    def add_message(
        self,
        conversation_id: str,
        text: str,
        provider_id: str = "",
        ai_generated: bool = False,
    ) -> Conversation:
        conversation = self.get(conversation_id)
        if conversation is None:
            raise KeyError(conversation_id)
        message = Message(
            id=new_id(),
            conversation_id=conversation_id,
            text=text,
            author="agent",
            created_at=now_iso(),
            provider_id=provider_id,
            ai_generated=ai_generated,
        )
        if self._db is not None:
            self._db.records.create(
                label="MESSAGE",
                data=self._rushdb_data(message.model_dump()),
            )
        conversation.messages.append(message)
        conversation.preview = text
        conversation.last_message_at = message.created_at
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
            id=new_id(),
            company_id=company_id,
            name=name,
            email=email,
            channel=channel,
            avatar=initials,
            preview="New conversation",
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
        created_at: str | datetime,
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
            id=new_id(),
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
        conversation.last_message_at = message.created_at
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
        result = {
            key: value.isoformat() if isinstance(value, datetime) else value
            for key, value in data.items()
        }
        result["app_id"] = str(result.pop("id"))
        return result

    @classmethod
    def _as_conversation(cls, record: Any) -> Conversation:
        props = cls._properties(record)
        props["id"] = str(props.get("app_id") or props.get("id") or cls._value(record, "id") or new_id())
        if "source" not in props:
            props["source"] = "demo" if props["id"] in DEMO_CHAT.values() else "manual"
        props.setdefault("messages", [])
        return Conversation.model_validate(props)

    @classmethod
    def _as_message(cls, record: Any) -> Message:
        props = cls._properties(record)
        props["id"] = str(props.get("app_id") or props.get("id") or cls._value(record, "id") or new_id())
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
            "preview", "last_message_at", "unread", "status", "company", "provider_thread_id",
            "provider_account_id", "provider_recipient_id", "subject", "source", "text", "author",
            "created_at", "provider_id", "reply_to_header", "ai_generated", "ip_address", "country", "city", "location",
        )
        return {key: cls._value(record, key) for key in keys if cls._value(record, key, None) is not None}
