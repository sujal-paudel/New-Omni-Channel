from __future__ import annotations

import json
import logging
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from ...dependencies import get_current_user
from ...core.permissions import is_super_admin
from ...modules.auth.models import UserRecord
from ...modules.email.repository import EmailRepository
from ...modules.email.schemas import (
    EmailHistoryResponse,
    EmailRecord,
    EmailSendResponse,
    SMTPTestResponse,
    SMTPValidationResponse,
)
from ...modules.email.service import (
    AttachmentValidationError,
    GmailSMTPService,
    MAX_TOTAL_ATTACHMENT_SIZE,
    SMTPConfigurationError,
    SMTPDeliveryError,
)

router = APIRouter(prefix="/email", tags=["email"])
logger = logging.getLogger("omnichannel.email.api")
_email_repository = EmailRepository()
_rate_windows: dict[str, deque[float]] = defaultdict(deque)


def _resolve_company_id(user: UserRecord, requested_company_id: str | None) -> str:
    if is_super_admin(user):
        if not requested_company_id:
            raise HTTPException(status_code=400, detail="A company_id is required for super administrators.")
        return requested_company_id
    return user.company_id


def _require_email_access(user: UserRecord) -> None:
    allowed = {"super_admin", "manager", "operator", "owner", "admin", "agent"}
    if str(user.role) not in allowed:
        raise HTTPException(status_code=403, detail="Email access is not available for this role.")


def _check_rate_limit(user: UserRecord) -> None:
    now = time.monotonic()
    window = _rate_windows[user.id]
    while window and now - window[0] > 60:
        window.popleft()
    if len(window) >= 10:
        raise HTTPException(status_code=429, detail="Email sending rate limit exceeded. Try again shortly.")
    window.append(now)


def _split_addresses(value: str | None) -> list[str]:
    if not value:
        return []
    stripped = value.strip()
    if stripped.startswith("["):
        try:
            parsed = json.loads(stripped)
            if isinstance(parsed, list):
                return [str(item).strip() for item in parsed if str(item).strip()]
        except json.JSONDecodeError:
            pass
    return [item.strip() for item in stripped.replace(";", ",").split(",") if item.strip()]


@router.get("/config")
def get_smtp_config(user: UserRecord = Depends(get_current_user)):
    _require_email_access(user)
    return GmailSMTPService().config_status()


@router.post("/config/validate", response_model=SMTPValidationResponse)
def validate_smtp_config(user: UserRecord = Depends(get_current_user)):
    _require_email_access(user)
    service = GmailSMTPService()
    valid = service.validate_config()
    return SMTPValidationResponse(
        valid=valid,
        connected=False,
        message="SMTP configuration is valid." if valid else "SMTP configuration is incomplete or invalid.",
    )


@router.post("/test", response_model=SMTPTestResponse)
async def test_smtp_connection(user: UserRecord = Depends(get_current_user)):
    _require_email_access(user)
    service = GmailSMTPService()
    try:
        await service.test_connection()
        return SMTPTestResponse(connected=True, message="Gmail SMTP connection succeeded.")
    except SMTPConfigurationError:
        raise HTTPException(status_code=400, detail="Gmail SMTP configuration is incomplete or invalid.")
    except SMTPDeliveryError:
        raise HTTPException(status_code=502, detail="Gmail SMTP connection failed. Verify the Gmail address and app password.")


@router.post("/send", response_model=EmailSendResponse, status_code=status.HTTP_201_CREATED)
async def send_email(
    to: str = Form(...),
    subject: str = Form(...),
    text: str = Form(""),
    html: str | None = Form(None),
    cc: str | None = Form(None),
    bcc: str | None = Form(None),
    company_id: str | None = Form(None),
    attachments: list[UploadFile] = File(default=[]),
    user: UserRecord = Depends(get_current_user),
):
    _require_email_access(user)
    organization_id = _resolve_company_id(user, company_id)
    _check_rate_limit(user)

    service = GmailSMTPService()
    try:
        recipients = service.validate_addresses(_split_addresses(to))
        cc_addresses = service.validate_addresses(_split_addresses(cc)) if cc else []
        bcc_addresses = service.validate_addresses(_split_addresses(bcc)) if bcc else []
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if len(recipients) + len(cc_addresses) + len(bcc_addresses) > 100:
        raise HTTPException(status_code=422, detail="No more than 100 recipients are allowed per email.")

    clean_subject = subject.strip()
    if not clean_subject:
        raise HTTPException(status_code=422, detail="Email subject is required.")
    if len(clean_subject) > 998:
        raise HTTPException(status_code=422, detail="Email subject is too long.")

    attachment_payload: list[tuple[str, str, bytes]] = []
    attachment_metadata = []
    total_size = 0
    for upload in attachments:
        content = await upload.read()
        total_size += len(content)
        if total_size > MAX_TOTAL_ATTACHMENT_SIZE:
            raise HTTPException(status_code=413, detail="Total attachment size must not exceed 25 MB.")
        try:
            metadata = service.validate_attachment(upload.filename or "attachment", upload.content_type or "application/octet-stream", content)
        except AttachmentValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        attachment_metadata.append(metadata)
        attachment_payload.append((upload.filename or "attachment", upload.content_type or "application/octet-stream", content))

    record = EmailRecord(
        id=f"email-{uuid4().hex[:12]}",
        organization_id=organization_id,
        sender=service.mail_from or service.username,
        recipients=recipients,
        cc=cc_addresses,
        bcc=bcc_addresses,
        subject=clean_subject,
        status="queued",
        created_at=datetime.now(timezone.utc),
        sent_at=None,
        failure_reason=None,
        attachments=attachment_metadata,
    )

    try:
        _email_repository.create(record)
    except Exception:
        logger.exception("Could not persist email %s", record.id)
        raise HTTPException(status_code=500, detail="Email delivery could not be recorded.")

    try:
        await service.send(recipients, cc_addresses, bcc_addresses, clean_subject, text, html, attachment_payload)
        record = record.model_copy(update={"status": "sent", "sent_at": datetime.now(timezone.utc)})
        try:
            _email_repository.update(record)
        except Exception:
            logger.exception("Could not update sent status for email %s", record.id)
        logger.info("Email %s sent for organization %s", record.id, organization_id)
    except SMTPConfigurationError:
        record = record.model_copy(update={"status": "failed", "failure_reason": "SMTP configuration is incomplete."})
        try:
            _email_repository.update(record)
        except Exception:
            logger.exception("Could not persist failed status for email %s", record.id)
        raise HTTPException(status_code=400, detail="Gmail SMTP configuration is incomplete or invalid.")
    except SMTPDeliveryError:
        record = record.model_copy(update={"status": "failed", "failure_reason": "SMTP delivery failed."})
        try:
            _email_repository.update(record)
        except Exception:
            logger.exception("Could not persist failed status for email %s", record.id)
        raise HTTPException(status_code=502, detail="The email could not be delivered.")
    except Exception:
        record = record.model_copy(update={"status": "failed", "failure_reason": "Unexpected delivery failure."})
        try:
            _email_repository.update(record)
        except Exception:
            logger.exception("Could not persist failed status for email %s", record.id)
        logger.exception("Unexpected email delivery failure for %s", record.id)
        raise HTTPException(status_code=500, detail="The email could not be delivered.")

    return EmailSendResponse(**record.model_dump())


@router.get("/{email_id}", response_model=EmailRecord)
def get_email_status(email_id: str, company_id: str | None = None, user: UserRecord = Depends(get_current_user)):
    _require_email_access(user)
    organization_id = _resolve_company_id(user, company_id)
    record = _email_repository.get(email_id, organization_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Email not found.")
    return record


@router.get("", response_model=EmailHistoryResponse)
def get_email_history(
    company_id: str | None = None,
    status_filter: str | None = None,
    search: str | None = None,
    limit: int = 100,
    user: UserRecord = Depends(get_current_user),
):
    _require_email_access(user)
    organization_id = _resolve_company_id(user, company_id)
    if status_filter not in (None, "queued", "sent", "failed"):
        raise HTTPException(status_code=422, detail="Invalid email status filter.")
    records = _email_repository.list(
        organization_id,
        status=status_filter,
        search=search,
        limit=max(1, min(limit, 500)),
    )
    return EmailHistoryResponse(items=records, total=len(records))
