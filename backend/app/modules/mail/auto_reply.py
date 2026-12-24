"""AI replies for a company's mailbox, so email behaves like the other chat channels.

Settings live beside the other local data. Gmail stays the source of truth for the mail itself.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from pathlib import Path
from threading import Lock, RLock
from typing import Any

import anyio
from fastapi import HTTPException

from .schemas import ComposeInput
from .service import GmailMailbox, html_to_text

logger = logging.getLogger("omnichannel.mail.auto_reply")

MAX_REPLIES_PER_RUN = 5
DEFAULT_DAILY_LIMIT = 50
DEFAULT_FOOTER = "This reply was written automatically by an AI assistant. Reply to this email if you need a person."
# Only mail that arrived recently is answered, so switching the feature on never answers old mail.
MAX_AGE_MS = 24 * 60 * 60 * 1000
# Mail from machines and lists is never answered automatically: it would loop or annoy.
AUTOMATED_SENDER = re.compile(
    r"(no[-_.]?reply|do[-_.]?not[-_.]?reply|mailer-daemon|postmaster|bounce|notifications?@|newsletter|alerts?@)", re.I
)
_QUOTE_START = re.compile(r"^(on .{5,200} wrote:|-{2,} ?original message ?-{2,}|from: .+)$", re.I)


def strip_quotes(text: str) -> str:
    """The new part of a message, without the history it quotes."""
    kept: list[str] = []
    for line in text.splitlines():
        if _QUOTE_START.match(line.strip()):
            break
        if not line.lstrip().startswith(">"):
            kept.append(line)
    return "\n".join(kept).strip()


def message_text(message: dict[str, Any]) -> str:
    return strip_quotes(message["text"] or html_to_text(message["html"]))[:4000]


class AutoReplyStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or Path(__file__).resolve().parents[3] / ".data" / "mail_auto_reply.json"
        self._lock = RLock()

    def _load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {}
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise RuntimeError(f"Unable to read mail auto-reply settings: {exc}") from exc

    def get(self, company_id: str) -> dict[str, Any]:
        record = self._load().get(company_id, {})
        return {
            "enabled": bool(record.get("enabled", False)),
            "since": int(record.get("since", 0)),
            "threads": dict(record.get("threads", {})),
            "replied": list(record.get("replied", [])),
            "daily": dict(record.get("daily", {})),
        }

    def _save(self, company_id: str, record: dict[str, Any]) -> None:
        data = self._load()
        data[company_id] = record
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(data, indent=2), encoding="utf-8")
        os.replace(temporary, self.path)

    def set_enabled(self, company_id: str, enabled: bool) -> dict[str, Any]:
        with self._lock:
            record = self.get(company_id)
            if enabled and not record["enabled"]:
                record["since"] = int(time.time() * 1000)
            record["enabled"] = enabled
            record["threads"] = {}  # the company-wide switch applies to every chat
            self._save(company_id, record)
            return record

    def set_thread(self, company_id: str, thread_id: str, enabled: bool) -> dict[str, Any]:
        with self._lock:
            record = self.get(company_id)
            if enabled and not record["since"]:
                record["since"] = int(time.time() * 1000)
            if enabled == record["enabled"]:
                record["threads"].pop(thread_id, None)
            else:
                record["threads"][thread_id] = enabled
            self._save(company_id, record)
            return record

    def replies_today(self, company_id: str) -> int:
        counts = self._load().get(company_id, {}).get("daily", {})
        return int(counts.get(time.strftime("%Y-%m-%d"), 0))

    def count_reply(self, company_id: str) -> None:
        with self._lock:
            record = self.get(company_id)
            today = time.strftime("%Y-%m-%d")
            record["daily"] = {today: self.replies_today(company_id) + 1}
            self._save(company_id, record)

    def claim(self, company_id: str, message_id: str) -> bool:
        """Remember a message as answered before replying, so a failure never causes a second reply."""
        with self._lock:
            record = self.get(company_id)
            if message_id in record["replied"]:
                return False
            record["replied"] = [*record["replied"], message_id][-500:]
            self._save(company_id, record)
            return True


store = AutoReplyStore()
_running: set[str] = set()
_running_lock = Lock()


def _own(message: dict[str, Any], address: str) -> bool:
    return message["from"]["email"].lower() == address.lower()


def generate_reply(company_id: str, mailbox: GmailMailbox, messages: list[dict[str, Any]]) -> str:
    """Draft a reply to the latest message with the same AI service the other channels use."""
    from ...legacy_main import Conversation, Message, _generate_ai_reply

    visible = [item for item in messages if "DRAFT" not in item["labels"]]
    if not visible:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    other = next(
        (item["from"] for item in reversed(visible) if not _own(item, mailbox.address)),
        visible[-1]["to"][0] if visible[-1]["to"] else {"name": "", "email": ""},
    )
    conversation_id = f"mail-{visible[0]['thread_id']}"
    conversation = Conversation(
        id=conversation_id,
        company_id=company_id,
        name=other["name"] or other["email"] or "Customer",
        email=other["email"],
        channel="email",
        avatar="",
        preview="",
        subject=visible[0]["subject"],
        messages=[
            Message(
                id=item["id"],
                conversation_id=conversation_id,
                text=message_text(item),
                author="agent" if _own(item, mailbox.address) else "customer",
                created_at="",
            )
            for item in visible[-12:]
        ],
    )
    return anyio.from_thread.run(_generate_ai_reply, conversation).text


def reply_recipients(messages: list[dict[str, Any]], address: str) -> tuple[str, dict[str, Any]]:
    """Who a reply goes to, and the message it answers."""
    target = messages[-1]
    if _own(target, address):
        return ", ".join(person["email"] for person in target["to"]), target
    people = target["reply_to"] or [target["from"]]
    return ", ".join(person["email"] for person in people), target


def _escape(value: str) -> str:
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def send_reply(mailbox: GmailMailbox, messages: list[dict[str, Any]], text: str) -> None:
    to, target = reply_recipients(messages, mailbox.address)
    subject = target["subject"]
    footer = os.getenv("MAIL_AUTO_REPLY_FOOTER", DEFAULT_FOOTER).strip()
    if footer:
        text = f"{text.rstrip()}\n\n--\n{footer}"
    mailbox.send(
        ComposeInput(
            to=to,
            subject=subject if subject.lower().startswith("re:") else f"Re: {subject}",
            html="<div>" + "<br>".join(_escape(text).splitlines()) + "</div>",
            reply_to_message_id=target["id"],
            automated=True,
        )
    )


def run(company_id: str, mailbox: GmailMailbox) -> int:
    """Answer new customer mail in the inbox. Returns how many replies were sent."""
    settings = store.get(company_id)
    if not settings["enabled"] and not any(settings["threads"].values()):
        return 0
    with _running_lock:
        if company_id in _running:
            return 0
        _running.add(company_id)
    sent = 0
    try:
        limit = int(os.getenv("MAIL_AUTO_REPLY_DAILY_LIMIT", DEFAULT_DAILY_LIMIT) or 0)
        cutoff = max(settings["since"], int(time.time() * 1000) - MAX_AGE_MS)
        for summary in mailbox.threads("INBOX", "", "")["threads"]:
            if sent >= MAX_REPLIES_PER_RUN or store.replies_today(company_id) >= limit:
                break
            if summary["date"] < cutoff or not settings["threads"].get(summary["id"], settings["enabled"]):
                continue
            messages = [m for m in mailbox.thread(summary["id"])["messages"] if "DRAFT" not in m["labels"]]
            if not messages:
                continue
            last = messages[-1]
            if (
                _own(last, mailbox.address)
                or last["date"] < cutoff
                or AUTOMATED_SENDER.search(last["from"]["email"])
                or last.get("automated")
                or "SPAM" in last["labels"]
                or not store.claim(company_id, last["id"])
            ):
                continue
            try:
                send_reply(mailbox, messages, generate_reply(company_id, mailbox, messages))
                store.count_reply(company_id)
                sent += 1
            except HTTPException as exc:
                logger.warning("Mail auto-reply failed for thread %s: %s", summary["id"], exc.detail)
        return sent
    finally:
        with _running_lock:
            _running.discard(company_id)
