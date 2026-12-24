from __future__ import annotations

import imaplib
from collections.abc import Iterator

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from ...core.permissions import is_super_admin
from ...core.permissions import require_manager
from ...dependencies import get_companies, get_current_user, get_feature_store
from ...modules.auth.models import UserRecord
from ...modules.mail import auto_reply
from ...modules.mail.config import mailbox_account
from ...modules.mail.schemas import AutoReplyInput, ComposeInput, LabelInput, ThreadActionInput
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
    account = mailbox_account(company_id)
    if account is None:
        raise HTTPException(status_code=409, detail="No mailbox is set up for this company.")
    return account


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


def _auto_reply_state(company_id: str) -> dict:
    record = auto_reply.store.get(company_id)
    return {
        "allowed": get_feature_store().get(company_id).ai_auto_reply_allowed,
        "enabled": record["enabled"],
        "threads": record["threads"],
    }


@router.post("/threads/{thread_id}/ai-reply")
def ai_reply(thread_id: str, company_id: str = Depends(require_mailbox_access), mailbox: GmailMailbox = Depends(get_mailbox)):
    return {"text": auto_reply.generate_reply(company_id, mailbox, mailbox.thread(thread_id)["messages"])}


@router.get("/auto-reply")
def get_auto_reply(company_id: str = Depends(require_mailbox_access)):
    return _auto_reply_state(company_id)


@router.put("/auto-reply")
def set_auto_reply(
    body: AutoReplyInput,
    company_id: str = Depends(require_mailbox_access),
    user: UserRecord = Depends(get_current_user),
):
    require_manager(user)
    if body.enabled and not get_feature_store().get(company_id).ai_auto_reply_allowed:
        raise HTTPException(status_code=403, detail="The super administrator has not enabled this feature for your company.")
    if body.thread_id:
        auto_reply.store.set_thread(company_id, body.thread_id, body.enabled)
    else:
        auto_reply.store.set_enabled(company_id, body.enabled)
    return _auto_reply_state(company_id)


@router.post("/auto-reply/run")
def run_auto_reply(company_id: str = Depends(require_mailbox_access), mailbox: GmailMailbox = Depends(get_mailbox)):
    if not get_feature_store().get(company_id).ai_auto_reply_allowed:
        return {"sent": 0}
    return {"sent": auto_reply.run(company_id, mailbox)}
