from __future__ import annotations

import logging
import os
from email.message import EmailMessage
from email.utils import formataddr
from typing import Iterable

import aiosmtplib
from email_validator import EmailNotValidError, validate_email

from .schemas import AttachmentMetadata, SMTPConfigResponse


logger = logging.getLogger("omnichannel.email")

MAX_ATTACHMENT_SIZE = 10 * 1024 * 1024
MAX_TOTAL_ATTACHMENT_SIZE = 25 * 1024 * 1024
ALLOWED_ATTACHMENT_TYPES = {
    "application/pdf",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.ms-powerpoint",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "text/plain",
    "text/csv",
    "image/jpeg",
    "image/png",
    "image/gif",
    "image/webp",
}


class SMTPConfigurationError(ValueError):
    pass


class SMTPDeliveryError(RuntimeError):
    pass


class AttachmentValidationError(ValueError):
    pass


class GmailSMTPService:
    def __init__(self) -> None:
        self.host = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
        self.port = int(os.getenv("SMTP_PORT", "587").strip() or "587")
        self.username = os.getenv("SMTP_USERNAME", "").strip()
        self.password = os.getenv("SMTP_PASSWORD", "")
        self.mail_from = os.getenv("MAIL_FROM", self.username).strip()
        self.mail_from_name = os.getenv("MAIL_FROM_NAME", "").strip()

    def config_status(self) -> SMTPConfigResponse:
        valid = self.validate_config()
        return SMTPConfigResponse(
            host=self.host,
            port=self.port,
            use_starttls=True,
            username_configured=bool(self.username),
            username=self.username or None,
            mail_from=self.mail_from or None,
            mail_from_name=self.mail_from_name or None,
            password_configured=bool(self.password),
            configured=valid,
        )

    def validate_config(self) -> bool:
        return (
            self.host.lower() == "smtp.gmail.com"
            and self.port == 587
            and bool(self.username)
            and bool(self.password)
            and bool(self.mail_from)
        )

    def validate_configuration_or_raise(self) -> None:
        if self.host.lower() != "smtp.gmail.com":
            raise SMTPConfigurationError("SMTP host must be smtp.gmail.com.")
        if self.port != 587:
            raise SMTPConfigurationError("Gmail SMTP must use port 587 with STARTTLS.")
        if not self.username or not self.password or not self.mail_from:
            raise SMTPConfigurationError("Gmail SMTP credentials and sender address are not configured.")
        self.validate_address(self.username)
        self.validate_address(self.mail_from)

    @staticmethod
    def validate_address(address: str) -> str:
        try:
            result = validate_email(address.strip(), check_deliverability=False)
        except EmailNotValidError as exc:
            raise ValueError("One or more recipient email addresses are invalid.") from exc
        return result.normalized

    def validate_addresses(self, addresses: Iterable[str]) -> list[str]:
        normalized: list[str] = []
        for address in addresses:
            value = str(address).strip()
            if value:
                normalized.append(self.validate_address(value))
        if not normalized:
            raise ValueError("At least one recipient is required.")
        return normalized

    @staticmethod
    def validate_attachment(filename: str, content_type: str, content: bytes) -> AttachmentMetadata:
        if not filename:
            raise AttachmentValidationError("Attachment filename is required.")
        if len(content) > MAX_ATTACHMENT_SIZE:
            raise AttachmentValidationError("Each attachment must be 10 MB or smaller.")
        if content_type.lower() not in ALLOWED_ATTACHMENT_TYPES:
            raise AttachmentValidationError("This attachment file type is not allowed.")
        return AttachmentMetadata(filename=filename, content_type=content_type, size=len(content))

    def build_message(
        self,
        recipients: list[str],
        cc: list[str],
        bcc: list[str],
        subject: str,
        text: str,
        html: str | None,
        attachments: list[tuple[str, str, bytes]],
    ) -> EmailMessage:
        message = EmailMessage()
        message["From"] = formataddr((self.mail_from_name, self.mail_from)) if self.mail_from_name else self.mail_from
        message["To"] = ", ".join(recipients)
        if cc:
            message["Cc"] = ", ".join(cc)
        if subject:
            message["Subject"] = subject
        message.set_content(text or "")
        if html:
            message.add_alternative(html, subtype="html")
        for filename, content_type, content in attachments:
            maintype, subtype = content_type.split("/", 1)
            message.add_attachment(content, maintype=maintype, subtype=subtype, filename=filename)
        return message

    async def test_connection(self) -> bool:
        self.validate_configuration_or_raise()
        try:
            smtp = aiosmtplib.SMTP(hostname=self.host, port=self.port, start_tls=True, timeout=15)
            await smtp.connect()
            await smtp.login(self.username, self.password)
            await smtp.quit()
            return True
        except (aiosmtplib.SMTPException, OSError, TimeoutError) as exc:
            logger.warning("Gmail SMTP connection test failed: %s", type(exc).__name__)
            raise SMTPDeliveryError("SMTP connection failed. Check the Gmail SMTP credentials and network connection.") from exc

    async def send(
        self,
        recipients: list[str],
        cc: list[str],
        bcc: list[str],
        subject: str,
        text: str,
        html: str | None,
        attachments: list[tuple[str, str, bytes]],
    ) -> None:
        self.validate_configuration_or_raise()
        message = self.build_message(recipients, cc, bcc, subject, text, html, attachments)
        envelope_recipients = list(dict.fromkeys([*recipients, *cc, *bcc]))
        try:
            smtp = aiosmtplib.SMTP(hostname=self.host, port=self.port, start_tls=True, timeout=30)
            await smtp.connect()
            await smtp.login(self.username, self.password)
            await smtp.send_message(message, sender=self.mail_from, recipients=envelope_recipients)
            await smtp.quit()
        except (aiosmtplib.SMTPException, OSError, TimeoutError) as exc:
            logger.warning("Gmail SMTP delivery failed for organization email: %s", type(exc).__name__)
            raise SMTPDeliveryError("The email could not be delivered.") from exc
