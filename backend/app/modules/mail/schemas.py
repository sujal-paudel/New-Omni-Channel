from __future__ import annotations

from pydantic import BaseModel, Field


class NewAttachment(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(default="application/octet-stream", max_length=200)
    data: str  # standard base64


class ExistingAttachment(BaseModel):
    """An attachment already in the mailbox, reused when forwarding or re-saving a draft."""

    message_id: str = Field(min_length=1, max_length=128)
    part_id: str = Field(min_length=1, max_length=64)


class ComposeInput(BaseModel):
    to: str = Field(default="", max_length=8000)
    cc: str = Field(default="", max_length=8000)
    bcc: str = Field(default="", max_length=8000)
    subject: str = Field(default="", max_length=998)
    html: str = Field(default="", max_length=2_000_000)
    draft_id: str | None = Field(default=None, max_length=128)
    reply_to_message_id: str | None = Field(default=None, max_length=128)
    attachments: list[NewAttachment] = Field(default_factory=list, max_length=20)
    existing_attachments: list[ExistingAttachment] = Field(default_factory=list, max_length=20)


class ThreadActionInput(BaseModel):
    thread_ids: list[str] = Field(min_length=1, max_length=100)
    add_labels: list[str] = Field(default_factory=list, max_length=20)
    remove_labels: list[str] = Field(default_factory=list, max_length=20)


class LabelInput(BaseModel):
    name: str = Field(min_length=1, max_length=225)
