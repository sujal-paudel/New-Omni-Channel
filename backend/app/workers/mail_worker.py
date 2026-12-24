"""Answers new customer mail in the background, so auto-reply does not depend on an open browser tab."""

from __future__ import annotations

import asyncio
import logging
import os

import anyio

from ..modules.mail import auto_reply
from ..modules.mail.config import mailbox_account
from ..modules.mail.service import GmailMailbox

logger = logging.getLogger("omnichannel.mail.worker")
DEFAULT_INTERVAL = 60


def _check(company_id: str) -> None:
    account = mailbox_account(company_id)
    if account is None:
        return
    mailbox = GmailMailbox(*account)
    try:
        auto_reply.run(company_id, mailbox)
    finally:
        mailbox.close()


async def run_forever(company_ids, feature_store) -> None:
    """Check each company's mailbox every interval; MAIL_WORKER_INTERVAL=0 turns this off."""
    interval = int(os.getenv("MAIL_WORKER_INTERVAL", DEFAULT_INTERVAL) or 0)
    if interval <= 0:
        return
    while True:
        await asyncio.sleep(interval)
        for company_id in company_ids():
            settings = auto_reply.store.get(company_id)
            if not (settings["enabled"] or any(settings["threads"].values())):
                continue
            if not feature_store.get(company_id).ai_auto_reply_allowed:
                continue
            try:
                await anyio.to_thread.run_sync(_check, company_id)
            except Exception:  # one failing mailbox must not stop the loop
                logger.exception("Mail auto-reply check failed for %s", company_id)
