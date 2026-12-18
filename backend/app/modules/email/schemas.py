from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field


EmailStatus = Literal["queued", "sent", "failed"]


class AttachmentMetadata(BaseModel):
    filename: str
    content_type: str
    size: int = Field(ge=0)


class EmailSendResponse(BaseModel):
    id: str
    status: EmailStatus
    recipients: list[EmailStr]
    cc: list[EmailStr] = Field(default_factory=list)
    bcc: list[EmailStr] = Field(default_factory=list)
    subject: str
    created_at: datetime
    sent_at: datetime | None = None
    failure_reason: str | None = None


class EmailRecord(EmailSendResponse):
    organization_id: str
    sender: EmailStr
    attachments: list[AttachmentMetadata] = Field(default_factory=list)


class EmailHistoryResponse(BaseModel):
    items: list[EmailRecord]
    total: int


class SMTPConfigResponse(BaseModel):
    host: str
    port: int
    use_starttls: bool
    username_configured: bool
    username: str | None = None
    mail_from: str | None = None
    mail_from_name: str | None = None
    password_configured: bool
    configured: bool


class SMTPValidationResponse(BaseModel):
    valid: bool
    connected: bool
    message: str


class SMTPTestResponse(BaseModel):
    connected: bool
    message: str
