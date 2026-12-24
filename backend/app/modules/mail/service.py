"""A company's Gmail mailbox over IMAP and SMTP, signed in with an app password.

Gmail remains the source of truth: nothing here stores mail locally. Conversations,
labels and search use Gmail's IMAP extensions (X-GM-*), so the hosts are fixed.
"""

from __future__ import annotations

import base64
import binascii
import imaplib
import re
import smtplib
import ssl
import time
from datetime import datetime
from email import message_from_bytes, policy
from email.message import EmailMessage
from html.parser import HTMLParser
from typing import Any
from urllib.parse import quote

from fastapi import HTTPException

from .schemas import ComposeInput

IMAP_HOST = "imap.gmail.com"
SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 587
PAGE_SIZE = 50
MAX_ATTACHMENT_BYTES = 25 * 1024 * 1024
MAX_INLINE_IMAGE_BYTES = 2 * 1024 * 1024
# A search over a large mailbox answers on one very long line.
imaplib._MAXLINE = max(imaplib._MAXLINE, 20_000_000)

SPECIAL_FOLDERS = {"\\All": "all", "\\Sent": "sent", "\\Drafts": "drafts", "\\Junk": "spam", "\\Trash": "trash"}
SEARCHES = {"INBOX": "in:inbox", "STARRED": "is:starred", "IMPORTANT": "is:important", "SENT": "in:sent", "DRAFT": "in:draft"}
SYSTEM_LABELS = {"\\Inbox": "INBOX", "\\Important": "IMPORTANT", "\\Sent": "SENT", "\\Starred": "STARRED", "\\Draft": "DRAFT"}
RESERVED = {*SEARCHES, "SPAM", "TRASH", "UNREAD"}
_NUMBER = re.compile(r"^\d{1,20}$")
_LABELS = re.compile(rb'X-GM-LABELS \(((?:"(?:\\.|[^"\\])*"|[^()"])*)\)')
_LABEL_TOKEN = re.compile(r'"((?:\\.|[^"\\])*)"|([^\s"]+)')


def _number(value: str) -> str:
    """Message and conversation IDs go into IMAP commands, so only digits are accepted."""
    if not _NUMBER.match(value):
        raise HTTPException(status_code=400, detail="Invalid mail identifier.")
    return value


def encode_mailbox(name: str) -> str:
    """Folder and label names use IMAP's modified UTF-7."""
    result: list[str] = []
    pending = ""

    def flush() -> None:
        nonlocal pending
        if pending:
            encoded = base64.b64encode(pending.encode("utf-16-be")).decode("ascii")
            result.append("&" + encoded.rstrip("=").replace("/", ",") + "-")
            pending = ""

    for char in name:
        if " " <= char <= "~":
            flush()
            result.append("&-" if char == "&" else char)
        else:
            pending += char
    flush()
    return "".join(result)


def decode_mailbox(name: str) -> str:
    def decode(match: re.Match[str]) -> str:
        data = match.group(1)
        if not data:
            return "&"
        data = data.replace(",", "/")
        try:
            return base64.b64decode(data + "=" * (-len(data) % 4)).decode("utf-16-be")
        except (ValueError, UnicodeError):
            return match.group(0)

    return re.sub(r"&([^-]*)-", decode, name)


def _quoted(name: str) -> str:
    if not name or any(ord(char) < 32 or ord(char) == 127 for char in name):
        raise HTTPException(status_code=400, detail="Invalid label name.")
    escaped = encode_mailbox(name).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _unescape(value: str) -> str:
    return re.sub(r"\\(.)", r"\1", value)


def _fetch_records(data: list[Any]) -> list[tuple[str, bytes | None]]:
    """Turn imaplib's fragmented FETCH response into (attributes, body) per message."""
    records: list[list[Any]] = []
    for item in data:
        head, literal = item if isinstance(item, tuple) else (item, None)
        if not isinstance(head, bytes):
            continue
        if re.match(rb"\d+ \(", head):
            records.append([b"", None])
        if not records:
            continue
        record = records[-1]
        if literal is None:
            record[0] += head
        elif re.search(rb"BODY\[[^\]]*\](<\d+>)? \{\d+\}$", head):
            record[0] += head
            record[1] = literal
        else:
            # A label with unusual characters arrives as a literal: put it back inline.
            escaped = literal.replace(b"\\", b"\\\\").replace(b'"', b'\\"')
            record[0] += re.sub(rb"\{\d+\}$", b"", head) + b'"' + escaped + b'"'
    return [(record[0].decode("utf-8", "replace"), record[1]) for record in records]


def _attributes(text: str) -> dict[str, Any]:
    def first(pattern: str) -> str:
        match = re.search(pattern, text)
        return match.group(1) if match else ""

    labels = _LABELS.search(text.encode())
    names: list[str] = []
    if labels:
        for quoted, atom in _LABEL_TOKEN.findall(labels.group(1).decode()):
            names.append(decode_mailbox(_unescape(quoted) if quoted else atom))
    date = 0
    stamp = re.search(r'INTERNALDATE "([^"]+)"', text)
    if stamp:
        try:
            date = int(datetime.strptime(stamp.group(1).strip(), "%d-%b-%Y %H:%M:%S %z").timestamp() * 1000)
        except ValueError:
            pass
    return {
        "uid": first(r"\bUID (\d+)"),
        "thread": first(r"X-GM-THRID (\d+)"),
        "id": first(r"X-GM-MSGID (\d+)"),
        "flags": first(r"FLAGS \(([^)]*)\)").split(),
        "labels": names,
        "date": date,
    }


def _label_ids(attributes: dict[str, Any], folder: str) -> set[str]:
    ids = {SYSTEM_LABELS.get(name, name) for name in attributes["labels"]}
    flags = attributes["flags"]
    if "\\Seen" not in flags:
        ids.add("UNREAD")
    if "\\Flagged" in flags:
        ids.add("STARRED")
    if "\\Draft" in flags:
        ids.add("DRAFT")
    if folder in ("spam", "trash"):
        ids.add(folder.upper())
    return ids


def _header(message: EmailMessage, name: str) -> str:
    try:
        return str(message.get(name, "") or "")
    except (ValueError, TypeError, IndexError, AttributeError):
        return ""


def _automated(message: EmailMessage) -> bool:
    """Mail sent by a machine or a list; answering it automatically would loop or annoy."""
    return (
        _header(message, "auto-submitted").strip().lower() not in ("", "no")
        or _header(message, "precedence").strip().lower() in ("bulk", "list", "junk", "auto_reply")
        or bool(_header(message, "list-unsubscribe") or _header(message, "x-autoreply") or _header(message, "x-autorespond"))
    )


def _addresses(message: EmailMessage, name: str) -> list[dict[str, str]]:
    try:
        header = message.get(name)
        return [
            {"name": item.display_name, "email": item.addr_spec}
            for item in getattr(header, "addresses", ())
            if item.username
        ]
    except (ValueError, TypeError, IndexError, AttributeError):
        return []


def _content(part: EmailMessage) -> bytes:
    payload = part.get_payload(decode=True)
    if payload is None and part.get_content_type() == "message/rfc822":
        payload = part.get_payload(0).as_bytes()
    return payload or b""


def _text(part: EmailMessage) -> str:
    charset = part.get_content_charset() or "utf-8"
    try:
        return _content(part).decode(charset, "replace")
    except LookupError:
        return _content(part).decode("utf-8", "replace")


def _parts(message: EmailMessage):
    """Leaf parts with a stable number. An attached email is one part, not opened up."""
    index = 0
    stack = [message]
    while stack:
        part = stack.pop(0)
        if part.is_multipart() and part.get_content_type() != "message/rfc822":
            stack[0:0] = part.get_payload()
            continue
        yield str(index), part
        index += 1


def _filename(part: EmailMessage) -> str:
    try:
        name = part.get_filename() or ""
    except (ValueError, TypeError, IndexError, LookupError):
        name = ""
    if not name and part.get_content_type() == "message/rfc822":
        return "attached-message.eml"
    if not name and part.get_content_disposition() == "attachment":
        return "attachment"
    return name


class _TextExtractor(HTMLParser):
    BLOCKS = {"br", "div", "p", "li", "tr", "blockquote", "h1", "h2", "h3"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.chunks: list[str] = []
        self.hidden = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("style", "script", "title"):
            self.hidden += 1
        if tag in self.BLOCKS:
            self.chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("style", "script", "title") and self.hidden:
            self.hidden -= 1

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.chunks.append(data)


def html_to_text(html: str) -> str:
    parser = _TextExtractor()
    parser.feed(html)
    parser.close()
    return "".join(parser.chunks).strip()


def _snippet(raw: bytes) -> str:
    message = message_from_bytes(raw, policy=policy.default)
    plain = html = ""
    for _, part in _parts(message):
        if _filename(part):
            continue
        if part.get_content_type() == "text/plain" and not plain:
            plain = _text(part)
        elif part.get_content_type() == "text/html" and not html:
            html = _text(part)
    return " ".join((plain or html_to_text(html)).split())[:160]


def sign_in(address: str, password: str) -> imaplib.IMAP4_SSL:
    try:
        connection = imaplib.IMAP4_SSL(IMAP_HOST, 993, ssl_context=ssl.create_default_context(), timeout=30)
        connection.login(address, password)
    except imaplib.IMAP4.error as exc:
        raise HTTPException(
            status_code=409,
            detail="Gmail rejected the address or app password. Connect the mailbox again.",
        ) from exc
    except OSError as exc:
        raise HTTPException(status_code=502, detail="Could not reach Gmail.") from exc
    return connection


class GmailMailbox:
    def __init__(self, address: str, password: str) -> None:
        self.address = address
        self.password = password
        self._imap: imaplib.IMAP4 | None = None
        self._folders: dict[str, str] = {}
        self._custom: list[str] = []
        self._selected: tuple[str, bool] | None = None

    def close(self) -> None:
        if self._imap is not None:
            try:
                self._imap.logout()
            except (imaplib.IMAP4.error, OSError):
                pass
            self._imap = None

    # IMAP plumbing

    @property
    def imap(self) -> imaplib.IMAP4:
        if self._imap is None:
            self._imap = sign_in(self.address, self.password)
        return self._imap

    def _check(self, result: tuple[str, list[Any]]) -> list[Any]:
        status, data = result
        if status != "OK":
            detail = data[0].decode("utf-8", "replace") if data and isinstance(data[0], bytes) else "Request failed."
            raise HTTPException(status_code=502, detail=f"Gmail: {detail}")
        return data

    def _uid(self, command: str, *args: str) -> list[Any]:
        return self._check(self.imap.uid(command, *args))

    def _load_folders(self) -> None:
        if self._folders:
            return
        for line in self._check(self.imap.list()):
            if isinstance(line, tuple):
                line = re.sub(rb"\{\d+\}$", b"", line[0]) + b'"' + line[1] + b'"'
            match = re.match(r'\((?P<flags>[^)]*)\) (?:"(?:\\.|[^"])*"|NIL) (?P<name>.+)$', line.decode("utf-8", "replace"))
            if not match:
                continue
            name = match["name"]
            if name.startswith('"'):
                name = _unescape(name[1:-1])
            name = decode_mailbox(name)
            flags = match["flags"].split()
            special = next((SPECIAL_FOLDERS[flag] for flag in flags if flag in SPECIAL_FOLDERS), "")
            if special:
                self._folders[special] = name
            elif (
                "\\Noselect" not in flags
                and "\\Flagged" not in flags
                and "\\Important" not in flags
                and name.upper() != "INBOX"
                and name.upper() not in RESERVED
            ):
                self._custom.append(name)
        if "all" not in self._folders:
            raise HTTPException(
                status_code=409,
                detail='Turn on "Show in IMAP" for All Mail, Spam and Trash in Gmail\'s label settings.',
            )

    def _folder(self, key: str) -> str:
        self._load_folders()
        if key not in self._folders:
            raise HTTPException(status_code=409, detail=f'Turn on "Show in IMAP" for {key.title()} in Gmail settings.')
        return self._folders[key]

    def _select(self, name: str, readonly: bool = True) -> None:
        if self._selected == (name, readonly):
            return
        status, _ = self.imap.select(_quoted(name), readonly)
        if status != "OK":
            self._selected = None
            raise HTTPException(status_code=404, detail="That folder or label no longer exists.")
        self._selected = (name, readonly)

    def _search(self, *criteria: str, query: str = "") -> list[str]:
        if query:
            # Sent as a literal, so nothing typed by the user can become an IMAP command.
            self.imap.literal = query.encode("utf-8")
            data = self._uid("SEARCH", "CHARSET", "UTF-8", *criteria, "X-GM-RAW")
        else:
            data = self._uid("SEARCH", *(criteria or ("ALL",)))
        return data[0].decode().split() if data and data[0] else []

    def _fetch(self, uids: list[str], items: str) -> list[tuple[dict[str, Any], bytes | None]]:
        records: list[tuple[dict[str, Any], bytes | None]] = []
        for start in range(0, len(uids), 500):
            data = self._uid("FETCH", ",".join(uids[start : start + 500]), items)
            for text, body in _fetch_records(data):
                attributes = _attributes(text)
                if attributes["uid"]:
                    records.append((attributes, body))
        return records

    def _thread_search(self, thread_ids: list[str]) -> list[str]:
        ids = [_number(item) for item in thread_ids]
        criteria: list[str] = []
        for item in ids[:-1]:
            criteria += ["OR", "X-GM-THRID", item]
        return self._search(*criteria, "X-GM-THRID", ids[-1])

    # Labels

    def labels(self) -> list[dict[str, Any]]:
        self._load_folders()
        folders = [("INBOX", "INBOX", "system"), ("DRAFT", self._folders.get("drafts", ""), "system")]
        folders.append(("SPAM", self._folders.get("spam", ""), "system"))
        folders += [(name, name, "user") for name in self._custom]
        result = []
        for label_id, folder, kind in folders:
            if not folder:
                continue
            status, data = self.imap.status(_quoted(folder), "(MESSAGES UNSEEN)")
            if status != "OK":
                continue
            line = data[0].decode("utf-8", "replace") if isinstance(data[0], bytes) else ""
            total = re.search(r"MESSAGES (\d+)", line)
            unread = re.search(r"UNSEEN (\d+)", line)
            result.append(
                {
                    "id": label_id,
                    "name": label_id,
                    "type": kind,
                    "unread": int(unread.group(1)) if unread else 0,
                    "total": int(total.group(1)) if total else 0,
                }
            )
        return result

    def _user_label(self, label_id: str) -> str:
        self._load_folders()
        if label_id not in self._custom:
            raise HTTPException(status_code=404, detail="Label not found.")
        return label_id

    def create_label(self, name: str) -> None:
        if name.upper() in RESERVED or name.startswith("["):
            raise HTTPException(status_code=400, detail="That name is reserved by Gmail.")
        self._check(self.imap.create(_quoted(name)))

    def rename_label(self, label_id: str, name: str) -> None:
        if name.upper() in RESERVED or name.startswith("["):
            raise HTTPException(status_code=400, detail="That name is reserved by Gmail.")
        self._check(self.imap.rename(_quoted(self._user_label(label_id)), _quoted(name)))

    def delete_label(self, label_id: str) -> None:
        self._check(self.imap.delete(_quoted(self._user_label(label_id))))

    # Reading

    def threads(self, label: str, query: str, page_token: str) -> dict[str, Any]:
        offset = int(_number(page_token)) if page_token else 0
        source = "all"
        search = query
        if label in ("SPAM", "TRASH"):
            source = label.lower()
            self._select(self._folder(source))
        elif label and label not in SEARCHES:
            self._select(self._user_label(label))
        else:
            self._select(self._folder("all"))
            search = " ".join(item for item in (SEARCHES.get(label, ""), query) if item)
        uids = self._search(query=search)

        # Newest first: read back only far enough to fill this page of conversations.
        ordered: dict[str, None] = {}
        end = len(uids)
        while end > 0 and len(ordered) <= offset + PAGE_SIZE:
            start = max(0, end - 500)
            fetched = self._fetch(uids[start:end], "(UID X-GM-THRID)")
            for attributes, _ in sorted(fetched, key=lambda item: int(item[0]["uid"]), reverse=True):
                ordered.setdefault(attributes["thread"])
            end = start
        wanted = list(ordered)[offset : offset + PAGE_SIZE]
        more = len(ordered) > offset + PAGE_SIZE
        return {
            "threads": self._summaries(wanted, source),
            "next_page_token": str(offset + PAGE_SIZE) if more else "",
        }

    def _summaries(self, thread_ids: list[str], source: str) -> list[dict[str, Any]]:
        if not thread_ids:
            return []
        self._select(self._folder(source))
        headers = self._fetch(
            self._thread_search(thread_ids),
            "(UID FLAGS INTERNALDATE X-GM-THRID X-GM-LABELS BODY.PEEK[HEADER.FIELDS (FROM TO SUBJECT)])",
        )
        grouped: dict[str, list[tuple[dict[str, Any], EmailMessage]]] = {}
        for attributes, raw in sorted(headers, key=lambda item: (item[0]["date"], int(item[0]["uid"]))):
            message = message_from_bytes(raw or b"", policy=policy.default)
            grouped.setdefault(attributes["thread"], []).append((attributes, message))
        latest = [items[-1][0]["uid"] for items in grouped.values()]
        snippets = {
            attributes["thread"]: _snippet(raw or b"")
            for attributes, raw in self._fetch(latest, "(UID X-GM-THRID BODY.PEEK[]<0.16384>)")
        }

        result = []
        for thread_id in thread_ids:
            items = grouped.get(thread_id)
            if not items:
                continue
            participants: list[str] = []
            labels: set[str] = set()
            for attributes, message in items:
                labels |= _label_ids(attributes, source)
                for person in _addresses(message, "from"):
                    own = person["email"].lower() == self.address.lower()
                    name = "me" if own else person["name"] or person["email"]
                    if name not in participants:
                        participants.append(name)
            first = items[0][1]
            result.append(
                {
                    "id": thread_id,
                    "subject": _header(first, "subject"),
                    "participants": participants,
                    "to": [person["name"] or person["email"] for person in _addresses(first, "to")],
                    "snippet": snippets.get(thread_id, ""),
                    "date": items[-1][0]["date"],
                    "count": len(items),
                    "labels": sorted(labels),
                }
            )
        return result

    def thread(self, thread_id: str) -> dict[str, Any]:
        _number(thread_id)
        for source in ("all", "trash", "spam"):
            self._load_folders()
            if source not in self._folders:
                continue
            self._select(self._folders[source])
            uids = self._search("X-GM-THRID", thread_id)
            if not uids:
                continue
            fetched = self._fetch(uids, "(UID FLAGS INTERNALDATE X-GM-THRID X-GM-MSGID X-GM-LABELS BODY.PEEK[])")
            fetched.sort(key=lambda item: (item[0]["date"], int(item[0]["uid"])))
            return {"id": thread_id, "messages": [self._message(attributes, raw or b"", source) for attributes, raw in fetched]}
        raise HTTPException(status_code=404, detail="Conversation not found.")

    def _message(self, attributes: dict[str, Any], raw: bytes, source: str) -> dict[str, Any]:
        message = message_from_bytes(raw, policy=policy.default)
        html = plain = ""
        attachments: list[dict[str, Any]] = []
        inline: list[tuple[str, str, bytes]] = []
        for part_id, part in _parts(message):
            mime = part.get_content_type()
            content_id = _header(part, "content-id").strip().strip("<>")
            if content_id and mime.startswith("image/"):
                content = _content(part)
                if len(content) <= MAX_INLINE_IMAGE_BYTES:
                    inline.append((content_id, mime, content))
            filename = _filename(part)
            if filename:
                attachments.append(
                    {"part_id": part_id, "filename": filename, "mime_type": mime, "size": len(_content(part))}
                )
            elif mime == "text/html" and not html:
                html = _text(part)
            elif mime == "text/plain" and not plain:
                plain = _text(part)
        for content_id, mime, content in inline:
            html = html.replace(f"cid:{content_id}", f"data:{mime};base64,{base64.b64encode(content).decode('ascii')}")
        return {
            "id": attributes["id"],
            "thread_id": attributes["thread"],
            "from": next(iter(_addresses(message, "from")), {"name": "", "email": ""}),
            "to": _addresses(message, "to"),
            "cc": _addresses(message, "cc"),
            "bcc": _addresses(message, "bcc"),
            "reply_to": _addresses(message, "reply-to"),
            "subject": _header(message, "subject"),
            "date": attributes["date"],
            "snippet": " ".join((plain or html_to_text(html)).split())[:160],
            "labels": sorted(_label_ids(attributes, source)),
            "html": html,
            "text": plain,
            "attachments": attachments,
            "automated": _automated(message),
        }

    def _raw(self, message_id: str) -> bytes:
        _number(message_id)
        for source in ("all", "trash", "spam"):
            self._load_folders()
            if source not in self._folders:
                continue
            self._select(self._folders[source])
            uids = self._search("X-GM-MSGID", message_id)
            if uids:
                fetched = self._fetch(uids[:1], "(UID BODY.PEEK[])")
                if fetched and fetched[0][1] is not None:
                    return fetched[0][1]
        raise HTTPException(status_code=404, detail="Message not found.")

    def attachment(self, message_id: str, part_id: str) -> tuple[str, str, bytes]:
        message = message_from_bytes(self._raw(message_id), policy=policy.default)
        for current, part in _parts(message):
            if current == part_id and _filename(part):
                return _filename(part), part.get_content_type(), _content(part)
        raise HTTPException(status_code=404, detail="Attachment not found.")

    # Organising

    def _move(self, source: str, thread_ids: list[str], destination: str) -> None:
        self._select(source, readonly=False)
        uids = self._thread_search(thread_ids)
        if uids:
            self._uid("MOVE", ",".join(uids), _quoted(destination))

    def modify(self, thread_ids: list[str], add: list[str], remove: list[str]) -> None:
        for item in thread_ids:
            _number(item)
        changes: list[tuple[str, str]] = []
        for label_ids, sign, opposite in ((add, "+", "-"), (remove, "-", "+")):
            for label in label_ids:
                if label == "UNREAD":
                    changes.append((f"{opposite}FLAGS", "(\\Seen)"))
                elif label == "STARRED":
                    changes.append((f"{sign}FLAGS", "(\\Flagged)"))
                elif label == "IMPORTANT":
                    changes.append((f"{sign}X-GM-LABELS", "(\\Important)"))
                elif label == "INBOX":
                    changes.append((f"{sign}X-GM-LABELS", "(\\Inbox)"))
                elif label != "SPAM":
                    changes.append((f"{sign}X-GM-LABELS", f"({_quoted(self._user_label(label))})"))
        # Leaving spam has to happen first: only then are the messages in All Mail again.
        if "SPAM" in remove:
            self._move(self._folder("spam"), thread_ids, "INBOX")
        if changes:
            self._select(self._folder("all"), readonly=False)
            uids = self._thread_search(thread_ids)
            if uids:
                for command, value in changes:
                    self._uid("STORE", ",".join(uids), command, value)
        if "SPAM" in add:
            self._move(self._folder("all"), thread_ids, self._folder("spam"))

    def trash(self, thread_ids: list[str], restore: bool = False) -> None:
        if restore:
            self._move(self._folder("trash"), thread_ids, "INBOX")
            return
        self._move(self._folder("all"), thread_ids, self._folder("trash"))
        if "spam" in self._folders:
            self._move(self._folders["spam"], thread_ids, self._folder("trash"))

    # Writing

    def _build(self, body: ComposeInput) -> EmailMessage:
        message = EmailMessage(policy=policy.SMTP)
        try:
            message["From"] = self.address
            for header, value in (("To", body.to), ("Cc", body.cc), ("Bcc", body.bcc)):
                if value.strip():
                    message[header] = value.strip().rstrip(",")
            message["Subject"] = body.subject
            if body.automated:
                message["Auto-Submitted"] = "auto-replied"
            if body.reply_to_message_id:
                original = message_from_bytes(self._raw(body.reply_to_message_id), policy=policy.default)
                original_id = _header(original, "message-id").strip()
                if original_id:
                    message["In-Reply-To"] = original_id
                    message["References"] = f"{_header(original, 'references')} {original_id}".strip()
            message.set_content(html_to_text(body.html))
            message.add_alternative(body.html or "<div></div>", subtype="html")

            total = 0
            files: list[tuple[str, str, bytes]] = [
                (item.filename, item.content_type, base64.b64decode(item.data, validate=True))
                for item in body.attachments
            ]
            for item in body.existing_attachments:
                files.append(self.attachment(item.message_id, item.part_id))
            for filename, content_type, content in files:
                total += len(content)
                if total > MAX_ATTACHMENT_BYTES:
                    raise HTTPException(status_code=413, detail="Attachments are limited to 25 MB in total.")
                main, _, sub = content_type.partition("/")
                # message/* and multipart/* parts cannot be built from raw bytes.
                if not sub or main in ("message", "multipart"):
                    main, sub = "application", "octet-stream"
                message.add_attachment(content, maintype=main, subtype=sub, filename=filename)
        except (ValueError, IndexError, binascii.Error) as exc:
            raise HTTPException(status_code=422, detail="Check the recipients, subject and attachments.") from exc
        return message

    def send(self, body: ComposeInput) -> dict[str, str]:
        if not (body.to.strip() or body.cc.strip() or body.bcc.strip()):
            raise HTTPException(status_code=422, detail="Add at least one recipient.")
        message = self._build(body)
        try:
            with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=60) as smtp:
                smtp.starttls(context=ssl.create_default_context())
                smtp.login(self.address, self.password)
                # send_message delivers to Bcc recipients and removes the Bcc header.
                smtp.send_message(message)
        except smtplib.SMTPAuthenticationError as exc:
            raise HTTPException(status_code=409, detail="Gmail rejected the app password. Connect the mailbox again.") from exc
        except (smtplib.SMTPRecipientsRefused, ValueError) as exc:
            raise HTTPException(status_code=422, detail="Gmail refused the recipient addresses.") from exc
        except (smtplib.SMTPException, OSError) as exc:
            raise HTTPException(
                status_code=502, detail="Gmail did not confirm the message. Check Sent before sending it again."
            ) from exc
        if body.draft_id:
            try:
                self.delete_draft(body.draft_id)
            except (HTTPException, imaplib.IMAP4.error, OSError):
                pass  # The message has gone; a leftover draft must not report the send as failed.
        return {"id": "", "thread_id": ""}

    def save_draft(self, body: ComposeInput) -> dict[str, Any]:
        message = self._build(body)
        drafts = self._folder("drafts")
        data = self._check(
            self.imap.append(
                _quoted(drafts), "(\\Draft \\Seen)", imaplib.Time2Internaldate(time.time()), message.as_bytes()
            )
        )
        appended = re.search(rb"APPENDUID \d+ (\d+)", data[0] or b"")
        if not appended:
            raise HTTPException(status_code=502, detail="Gmail did not confirm the saved draft.")
        self._selected = None
        self._select(drafts)
        fetched = self._fetch([appended.group(1).decode()], "(UID X-GM-MSGID)")
        if not fetched:
            raise HTTPException(status_code=502, detail="Gmail did not return the saved draft.")
        draft_id = fetched[0][0]["id"]
        # The new version is stored, so the one it replaces can go.
        if body.draft_id and body.draft_id != draft_id:
            try:
                self.delete_draft(body.draft_id)
            except HTTPException:
                pass
        return self.draft_for_message(draft_id)

    def draft_for_message(self, message_id: str) -> dict[str, Any]:
        _number(message_id)
        self._select(self._folder("drafts"))
        uids = self._search("X-GM-MSGID", message_id)
        if not uids:
            raise HTTPException(status_code=404, detail="Draft not found.")
        attributes, raw = self._fetch(
            uids[:1], "(UID FLAGS INTERNALDATE X-GM-THRID X-GM-MSGID X-GM-LABELS BODY.PEEK[])"
        )[0]
        return {"draft_id": message_id, "message": self._message(attributes, raw or b"", "drafts")}

    def delete_draft(self, draft_id: str) -> None:
        _number(draft_id)
        self._select(self._folder("drafts"), readonly=False)
        uids = self._search("X-GM-MSGID", draft_id)
        if not uids:
            return
        # In Gmail only deleting from Trash removes a message for good.
        self._uid("MOVE", ",".join(uids), _quoted(self._folder("trash")))
        self._select(self._folder("trash"), readonly=False)
        uids = self._search("X-GM-MSGID", draft_id)
        if uids:
            self._uid("STORE", ",".join(uids), "+FLAGS", "(\\Deleted)")
            self._uid("EXPUNGE", ",".join(uids))


def content_disposition(filename: str) -> str:
    return f"attachment; filename*=UTF-8''{quote(filename, safe='')}"
