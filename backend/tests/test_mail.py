from __future__ import annotations

import imaplib
import os
import re
import unittest
from datetime import datetime, timezone
from email import message_from_bytes, policy
from email.message import EmailMessage
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import dependencies
from app.api.v1 import mail
from app.main import app
from app.modules.auth.models import UserRecord, UserRole
from app.modules.mail import service
from app.modules.mail.service import decode_mailbox, encode_mailbox
from app.core.ids import BRANDCODE_COMPANY_ID, BYTECODE_COMPANY_ID


def raw_message() -> bytes:
    message = EmailMessage(policy=policy.SMTP)
    message["From"] = "Ada <ada@example.com>"
    message["To"] = "shop@example.com"
    message["Subject"] = "Order"
    message["Message-ID"] = "<abc@example.com>"
    message.set_content("Hello there")
    message.add_alternative("<p>Hello there</p>", subtype="html")
    message.add_attachment(b"<script>1</script>", maintype="text", subtype="html", filename="page one.html")
    return message.as_bytes()


class FakeImap:
    """Answers in the shapes imaplib produces for one conversation in All Mail."""

    def __init__(self) -> None:
        self.commands: list[tuple] = []
        self.literal = None
        self.folder = ""

    def list(self):
        return "OK", [
            b'(\\HasNoChildren) "/" "INBOX"',
            b'(\\HasNoChildren) "/" "Clients"',
            b'(\\All \\HasNoChildren) "/" "[Gmail]/All Mail"',
            b'(\\Drafts \\HasNoChildren) "/" "[Gmail]/Drafts"',
            b'(\\HasNoChildren \\Junk) "/" "[Gmail]/Spam"',
            b'(\\HasNoChildren \\Trash) "/" "[Gmail]/Trash"',
        ]

    def select(self, name, readonly=False):
        self.folder = name
        return "OK", [b"1"]

    def uid(self, command, *args):
        literal, self.literal = self.literal, None
        self.commands.append((command, self.folder, args, literal))
        if command == "SEARCH":
            return "OK", [b"7"]
        if command != "FETCH":
            return "OK", [b""]
        items = args[1]
        attributes = 'X-GM-THRID 11 X-GM-MSGID 22 X-GM-LABELS ("\\\\Inbox" "\\\\Important" Clients) UID 7 FLAGS () INTERNALDATE "17-Nov-2026 10:00:00 +0000"'
        if "BODY" not in items:
            return "OK", [f"1 ({attributes})".encode()]
        body = raw_message()
        if "HEADER" in items:
            body = body.split(b"\r\n\r\n")[0] + b"\r\n\r\n"
        return "OK", [(f"1 ({attributes} BODY[] {{{len(body)}}}".encode(), body), b")"]

    def logout(self):
        return "BYE", []


class FakeSmtp:
    sent: list[EmailMessage] = []

    def __init__(self, *args, **kwargs) -> None:
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def starttls(self, context=None):
        pass

    def login(self, address, password):
        pass

    def send_message(self, message):
        FakeSmtp.sent.append(message)


class MailTests(unittest.TestCase):
    def setUp(self) -> None:
        self.imap = FakeImap()
        FakeSmtp.sent = []
        self.patches = [
            patch.dict(
                os.environ,
                {
                    "SMTP_USERNAME": "shop@example.com",
                    "SMTP_PASSWORD": "abcd efgh ijkl mnop",
                    "MAIL_COMPANY_ID": BYTECODE_COMPANY_ID,
                },
            ),
            patch.object(service, "sign_in", return_value=self.imap),
            patch.object(service.smtplib, "SMTP", FakeSmtp),
        ]
        for item in self.patches:
            item.start()
        self.previous_overrides = app.dependency_overrides.copy()
        self.sign_in_as(UserRole.MANAGER)
        self.client = TestClient(app)
        self.base = f"/api/mail/{BYTECODE_COMPANY_ID}"

    def tearDown(self) -> None:
        for item in self.patches:
            item.stop()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self.previous_overrides)

    def sign_in_as(self, role: UserRole) -> None:
        app.dependency_overrides[dependencies.get_current_user] = lambda: UserRecord(
            id="u",
            name="User",
            email="user@example.com",
            password_hash="unused",
            role=role,
            company_id=BYTECODE_COMPANY_ID,
            created_at=datetime.now(timezone.utc),
        )

    def stores(self) -> list[tuple]:
        return [(folder, args[1], args[2]) for command, folder, args, _ in self.imap.commands if command == "STORE"]

    def moves(self) -> list[tuple]:
        return [(folder, args[1]) for command, folder, args, _ in self.imap.commands if command == "MOVE"]

    def test_another_companys_mail_is_refused(self) -> None:
        response = self.client.get(f"/api/mail/{BRANDCODE_COMPANY_ID}/threads")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.imap.commands, [])

    def test_env_mailbox_is_open_only_to_the_named_company(self) -> None:
        self.assertEqual(self.client.get(f"{self.base}/profile").json(), {"email": "shop@example.com"})

        for value in ("sherpa-treks", ""):
            with patch.dict(os.environ, {"MAIL_COMPANY_ID": value}):
                self.assertEqual(self.client.get(f"{self.base}/profile").status_code, 409)
                self.assertEqual(self.client.get(f"{self.base}/threads").status_code, 409)

        self.assertEqual(self.imap.commands, [])

    def test_lists_and_opens_conversations(self) -> None:
        listed = self.client.get(f"{self.base}/threads?label=INBOX").json()
        opened = self.client.get(f"{self.base}/threads/11").json()

        summary = listed["threads"][0]
        self.assertEqual((summary["id"], summary["subject"], summary["participants"]), ("11", "Order", ["Ada"]))
        self.assertEqual(summary["labels"], ["Clients", "IMPORTANT", "INBOX", "UNREAD"])
        self.assertEqual(summary["snippet"], "Hello there")
        message = opened["messages"][0]
        self.assertEqual(message["id"], "22")
        self.assertIn("<p>Hello there</p>", message["html"])
        self.assertEqual(message["attachments"][0]["filename"], "page one.html")

    def test_search_text_is_sent_as_a_literal(self) -> None:
        response = self.client.get(f"{self.base}/threads", params={"q": 'x" DELETE y\r\n'})

        self.assertEqual(response.status_code, 200)
        command, _, args, literal = self.imap.commands[0]
        self.assertEqual((command, args), ("SEARCH", ("CHARSET", "UTF-8", "X-GM-RAW")))
        self.assertEqual(literal, b'x" DELETE y\r\n')

    def test_actions_map_to_gmail_flags_labels_and_folders(self) -> None:
        def modify(add, remove):
            body = {"thread_ids": ["11"], "add_labels": add, "remove_labels": remove}
            self.assertEqual(self.client.post(f"{self.base}/threads/modify", json=body).status_code, 204)

        modify(["Clients"], ["UNREAD", "INBOX"])
        self.assertEqual(
            [(command, value) for _, command, value in self.stores()],
            [("+X-GM-LABELS", '("Clients")'), ("+FLAGS", "(\\Seen)"), ("-X-GM-LABELS", "(\\Inbox)")],
        )

        modify(["SPAM"], ["INBOX"])
        self.client.post(f"{self.base}/threads/trash", json={"thread_ids": ["11"]})
        self.assertEqual(
            self.moves()[:2],
            [('"[Gmail]/All Mail"', '"[Gmail]/Spam"'), ('"[Gmail]/All Mail"', '"[Gmail]/Trash"')],
        )

    def test_reply_is_threaded_sent_over_smtp_and_attachments_download(self) -> None:
        response = self.client.post(
            f"{self.base}/send",
            json={
                "to": "ada@example.com",
                "subject": "Re: Order",
                "html": "<div>On its way</div>",
                "reply_to_message_id": "22",
                "existing_attachments": [{"message_id": "22", "part_id": "2"}],
            },
        )
        download = self.client.get(f"{self.base}/messages/22/attachments/2")

        self.assertEqual(response.status_code, 200)
        sent = message_from_bytes(FakeSmtp.sent[0].as_bytes(), policy=policy.default)
        self.assertEqual(sent["From"], "shop@example.com")
        self.assertEqual(sent["In-Reply-To"], "<abc@example.com>")
        self.assertEqual([item.get_filename() for item in sent.iter_attachments()], ["page one.html"])
        self.assertEqual(download.headers["content-type"], "application/octet-stream")
        self.assertIn("page%20one.html", download.headers["content-disposition"])

    def test_header_injection_and_bad_ids_are_rejected(self) -> None:
        injected = self.client.post(
            f"{self.base}/send", json={"to": "a@example.com", "subject": "x\nBcc: other@example.com"}
        )
        bad_id = self.client.get(f"{self.base}/threads/1%20OR%201")

        self.assertEqual(injected.status_code, 422)
        self.assertEqual(bad_id.status_code, 400)
        self.assertEqual(FakeSmtp.sent, [])
        self.assertEqual(self.imap.commands, [])

    def test_rejected_password_asks_to_reconnect(self) -> None:
        with patch.object(service.imaplib, "IMAP4_SSL") as connection:
            connection.return_value.login.side_effect = imaplib.IMAP4.error("AUTHENTICATIONFAILED")
            self.patches[1].stop()
            response = self.client.get(f"{self.base}/labels")
            self.patches[1].start()

        self.assertEqual(response.status_code, 409)

    def test_label_names_survive_imap_encoding(self) -> None:
        for name in ("Clients & Co", "नमस्ते", "Café/2026"):
            self.assertTrue(re.fullmatch(r"[ -~]+", encode_mailbox(name)))
            self.assertEqual(decode_mailbox(encode_mailbox(name)), name)


if __name__ == "__main__":
    unittest.main()
