"""Data shapes shared by the inbox routes and stores."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import AnyHttpUrl, BaseModel, Field, field_validator, model_validator

from ...integrations import DEFAULT_COMPANY_ID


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


def parse_timestamp(value: object) -> datetime:
    """Any stored or provider timestamp as an aware UTC datetime.

    Older records hold free text such as "now" or "10:24"; those carry no date, so they become the
    epoch rather than failing to load.
    """
    if isinstance(value, datetime):
        parsed = value
    else:
        try:
            parsed = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        except ValueError:
            parsed = datetime.fromtimestamp(0, tz=timezone.utc)
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)


class Message(BaseModel):
    id: str
    conversation_id: str
    text: str
    author: str
    created_at: datetime

    @field_validator("created_at", mode="before")
    @classmethod
    def _utc(cls, value: object) -> datetime:
        return parse_timestamp(value)
    provider_id: str = ""
    reply_to_header: str = ""
    # True for replies written and sent by the AI, so a human takeover can be told apart from them.
    ai_generated: bool = False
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
    # When the newest message arrived; derived from the messages when not given.
    last_message_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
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

    @field_validator("last_message_at", mode="before")
    @classmethod
    def _utc(cls, value: object) -> datetime:
        return parse_timestamp(value)

    @model_validator(mode="after")
    def _latest_message(self) -> "Conversation":
        if "last_message_at" not in self.model_fields_set and self.messages:
            self.last_message_at = max(message.created_at for message in self.messages)
        return self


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
