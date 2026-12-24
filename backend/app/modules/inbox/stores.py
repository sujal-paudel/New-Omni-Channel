from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path
from threading import RLock
from ...core.ids import BRANDCODE_COMPANY_ID, BYTECODE_COMPANY_ID, new_id

from .models import Company, Conversation, MerchantFeatures, Message

logger = logging.getLogger("app.legacy_main")


class CompanyStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or Path(__file__).resolve().parents[3] / ".data" / "companies.json"
        self._lock = RLock()

    @staticmethod
    def _defaults() -> list[Company]:
        return [
            Company(
                id=BYTECODE_COMPANY_ID,
                name="Bytecode Developers",
                website="https://bytecodedevelopers.com/",
                logo_url="/bytecode-developers-mark.png",
            ),
            Company(
                id=BRANDCODE_COMPANY_ID,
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
            if not re.sub(r"[^a-z0-9]+", "", name.lower()):
                raise ValueError("Company names need letters or numbers.")
            if any(company.name.strip().lower() == name.strip().lower() for company in companies):
                raise ValueError("A company with this name already exists.")
            company_id = new_id()
            company = Company(
                id=company_id,
                name=name.strip(),
                website=website.strip().rstrip("/"),
                logo_url=logo_url.strip(),
            )
            companies.append(company)
            self._save(companies)
            return company

    def update(self, company_id: str, name: str, website: str, logo_url: str) -> Company:
        with self._lock:
            companies = self.list()
            for index, company in enumerate(companies):
                if company.id == company_id:
                    updated = Company(id=company.id, name=name.strip(), website=website.strip().rstrip("/"), logo_url=logo_url.strip())
                    companies[index] = updated
                    self._save(companies)
                    return updated
            raise KeyError(company_id)

    def delete(self, company_id: str) -> None:
        with self._lock:
            companies = self.list()
            remaining = [company for company in companies if company.id != company_id]
            if len(remaining) == len(companies):
                raise KeyError(company_id)
            self._save(remaining)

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
        self.path = path or Path(__file__).resolve().parents[3] / ".data" / "features.json"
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
        self.path = path or Path(__file__).resolve().parents[3] / ".data" / "hidden.json"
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
