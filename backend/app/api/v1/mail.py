from __future__ import annotations

import imaplib
import os
from collections.abc import Iterator

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from ...core.permissions import is_super_admin
from ...dependencies import get_companies, get_current_user
from ...modules.auth.models import UserRecord
from ...modules.mail.schemas import ComposeInput, LabelInput, ThreadActionInput
from ...modules.mail.service import GmailMailbox, content_disposition

# Handlers are plain functions: IMAP and SMTP block, so FastAPI runs them in worker threads.
router = APIRouter(prefix="/mail/{company_id}", tags=["mail"])


def require_mailbox_access(company_id: str, user: UserRecord = Depends(get_current_user)) -> str:
    # A mailbox holds far more than support threads, so the shared workspace
    # setting deliberately does not open it to other merchants.
    if not is_super_admin(user) and company_id != user.company_id:
        raise HTTPException(status_code=403, detail="You can only open your own company's mail.")
    if get_companies().get(company_id) is None:
        raise HTTPException(status_code=404, detail="Company not found.")
    return company_id


def _account(company_id: str) -> tuple[str, str]:
    """The one mailbox configured in backend/.env, open only to the company named there."""
    address = os.getenv("SMTP_USERNAME", "").strip()
    # Google shows app passwords in groups separated by spaces.
    password = "".join(os.getenv("SMTP_PASSWORD", "").split())
    if company_id != os.getenv("MAIL_COMPANY_ID", "").strip() or not address or not password:
        raise HTTPException(status_code=409, detail="No mailbox is set up for this company.")
    return address, password


def get_mailbox(company_id: str = Depends(require_mailbox_access)) -> Iterator[GmailMailbox]:
    mailbox = GmailMailbox(*_account(company_id))
    try:
        yield mailbox
    except (imaplib.IMAP4.error, OSError) as exc:
        raise HTTPException(status_code=502, detail="Gmail did not complete the request. Try again.") from exc
    finally:
        mailbox.close()


@router.get("/profile")
def profile(company_id: str = Depends(require_mailbox_access)):
    return {"email": _account(company_id)[0]}


@router.get("/labels")
def labels(mailbox: GmailMailbox = Depends(get_mailbox)):
    return mailbox.labels()


@router.post("/labels", status_code=204)
def create_label(body: LabelInput, mailbox: GmailMailbox = Depends(get_mailbox)):
    mailbox.create_label(body.name.strip())


@router.patch("/labels/{label_id:path}", status_code=204)
def rename_label(label_id: str, body: LabelInput, mailbox: GmailMailbox = Depends(get_mailbox)):
    mailbox.rename_label(label_id, body.name.strip())


@router.delete("/labels/{label_id:path}", status_code=204)
def delete_label(label_id: str, mailbox: GmailMailbox = Depends(get_mailbox)):
    mailbox.delete_label(label_id)


@router.get("/threads")
def threads(
    label: str = Query(default="", max_length=225),
    q: str = Query(default="", max_length=1000),
    page_token: str = Query(default="", max_length=20),
    mailbox: GmailMailbox = Depends(get_mailbox),
):
    return mailbox.threads(label, q, page_token)


@router.get("/threads/{thread_id}")
def thread(thread_id: str, mailbox: GmailMailbox = Depends(get_mailbox)):
    return mailbox.thread(thread_id)


@router.post("/threads/modify", status_code=204)
def modify_threads(body: ThreadActionInput, mailbox: GmailMailbox = Depends(get_mailbox)):
    mailbox.modify(body.thread_ids, body.add_labels, body.remove_labels)


@router.post("/threads/trash", status_code=204)
def trash_threads(body: ThreadActionInput, mailbox: GmailMailbox = Depends(get_mailbox)):
    mailbox.trash(body.thread_ids)


@router.post("/threads/untrash", status_code=204)
def untrash_threads(body: ThreadActionInput, mailbox: GmailMailbox = Depends(get_mailbox)):
    mailbox.trash(body.thread_ids, restore=True)


@router.get("/messages/{message_id}/attachments/{part_id}")
def attachment(message_id: str, part_id: str, mailbox: GmailMailbox = Depends(get_mailbox)):
    filename, _, content = mailbox.attachment(message_id, part_id)
    # Always a download: an HTML attachment must never render on this origin.
    return Response(
        content,
        media_type="application/octet-stream",
        headers={"Content-Disposition": content_disposition(filename), "X-Content-Type-Options": "nosniff"},
    )


@router.post("/send")
def send(body: ComposeInput, mailbox: GmailMailbox = Depends(get_mailbox)):
    return mailbox.send(body)


@router.post("/drafts")
def save_draft(body: ComposeInput, mailbox: GmailMailbox = Depends(get_mailbox)):
    return mailbox.save_draft(body)


@router.get("/drafts/by-message/{message_id}")
def draft_for_message(message_id: str, mailbox: GmailMailbox = Depends(get_mailbox)):
    return mailbox.draft_for_message(message_id)


@router.delete("/drafts/{draft_id}", status_code=204)
def delete_draft(draft_id: str, mailbox: GmailMailbox = Depends(get_mailbox)):
    mailbox.delete_draft(draft_id)
