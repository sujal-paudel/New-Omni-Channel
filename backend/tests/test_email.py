from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException

from app.modules.email.repository import EmailRepository
from app.modules.email.schemas import AttachmentMetadata, EmailRecord
from app.modules.email.service import (
    AttachmentValidationError,
    GmailSMTPService,
    SMTPConfigurationError,
)
from app.core.ids import BYTECODE_COMPANY_ID, BRANDCODE_COMPANY_ID


class GmailSMTPServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.environment = {
            "SMTP_HOST": "smtp.gmail.com",
            "SMTP_PORT": "587",
            "SMTP_USERNAME": "sender@gmail.com",
            "SMTP_PASSWORD": "app-password",
            "MAIL_FROM": "sender@gmail.com",
            "MAIL_FROM_NAME": "Support",
        }

    def test_configuration_validation(self) -> None:
        with patch.dict(os.environ, self.environment, clear=False):
            service = GmailSMTPService()
            self.assertTrue(service.validate_config())

        with patch.dict(os.environ, {**self.environment, "SMTP_HOST": "evil.example"}, clear=False):
            service = GmailSMTPService()
            with self.assertRaises(SMTPConfigurationError):
                service.validate_configuration_or_raise()

    def test_invalid_recipient_is_rejected(self) -> None:
        with patch.dict(os.environ, self.environment, clear=False):
            service = GmailSMTPService()
            with self.assertRaises(ValueError):
                service.validate_addresses(["not-an-email"])

    def test_attachment_validation_rejects_executable_and_large_files(self) -> None:
        with self.assertRaises(AttachmentValidationError):
            GmailSMTPService.validate_attachment("malware.exe", "application/octet-stream", b"bad")
        with self.assertRaises(AttachmentValidationError):
            GmailSMTPService.validate_attachment("large.pdf", "application/pdf", b"x" * (10 * 1024 * 1024 + 1))

    async def test_successful_email_sending_is_mocked(self) -> None:
        smtp = AsyncMock()
        smtp.connect = AsyncMock()
        smtp.login = AsyncMock()
        smtp.send_message = AsyncMock()
        smtp.quit = AsyncMock()
        with patch.dict(os.environ, self.environment, clear=False), patch(
            "app.modules.email.service.aiosmtplib.SMTP", return_value=smtp
        ):
            service = GmailSMTPService()
            await service.send(
                ["customer@example.com"],
                [],
                [],
                "Welcome",
                "Hello",
                "<p>Hello</p>",
                [("welcome.pdf", "application/pdf", b"pdf")],
            )
        smtp.login.assert_awaited_once_with("sender@gmail.com", "app-password")
        smtp.send_message.assert_awaited_once()

    async def test_smtp_authentication_failure_is_wrapped(self) -> None:
        smtp = AsyncMock()
        smtp.connect = AsyncMock()
        smtp.login = AsyncMock(side_effect=TimeoutError())
        smtp.quit = AsyncMock()
        with patch.dict(os.environ, self.environment, clear=False), patch(
            "app.modules.email.service.aiosmtplib.SMTP", return_value=smtp
        ):
            service = GmailSMTPService()
            from app.modules.email.service import SMTPDeliveryError
            with self.assertRaises(SMTPDeliveryError):
                await service.send(["customer@example.com"], [], [], "Subject", "Text", None, [])


class EmailRepositoryTests(unittest.TestCase):
    def test_history_is_isolated_by_organization(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "email_history.json"
            repository = EmailRepository(path)
            repository.create(EmailRecord(
                id="email-one",
                organization_id=BYTECODE_COMPANY_ID,
                sender="sender@gmail.com",
                recipients=["customer@example.com"],
                cc=[],
                bcc=[],
                subject="First",
                status="sent",
                created_at="2026-12-18T10:00:00Z",
                sent_at="2026-12-18T10:01:00Z",
                failure_reason=None,
                attachments=[AttachmentMetadata(filename="a.pdf", content_type="application/pdf", size=10)],
            ))
            repository.create(EmailRecord(
                id="email-two",
                organization_id=BRANDCODE_COMPANY_ID,
                sender="sender@gmail.com",
                recipients=["other@example.com"],
                cc=[],
                bcc=[],
                subject="Second",
                status="failed",
                created_at="2026-12-18T11:00:00Z",
                sent_at=None,
                failure_reason="SMTP failed",
                attachments=[],
            ))

            bytecode = repository.list(BYTECODE_COMPANY_ID)
            brandcode = repository.list(BRANDCODE_COMPANY_ID)
            self.assertEqual([item.id for item in bytecode], ["email-one"])
            self.assertEqual([item.id for item in brandcode], ["email-two"])


class EmailAuthorizationTests(unittest.TestCase):
    def test_unauthorized_role_is_rejected(self) -> None:
        from app.api.v1.email import _require_email_access
        from app.modules.auth.models import UserRecord, UserRole
        from datetime import datetime, timezone

        user = UserRecord(id="user-1", name="Guest", email="guest@example.com", password_hash="hash", role=UserRole.OPERATOR, company_id=BYTECODE_COMPANY_ID, created_at=datetime.now(timezone.utc))
        self.assertIsNone(_require_email_access(user))

        user.role = "unknown"
        with self.assertRaises(HTTPException) as caught:
            _require_email_access(user)
        self.assertEqual(caught.exception.status_code, 403)
