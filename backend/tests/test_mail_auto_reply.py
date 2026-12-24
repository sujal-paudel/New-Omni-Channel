import tempfile
import time
from pathlib import Path

import pytest

from app.modules.mail import auto_reply as ar
from app.modules.mail.config import mailbox_account
from app.modules.mail.schemas import ComposeInput

NOW = int(time.time() * 1000)


def message(message_id, sender, date=NOW + 60_000, labels=()):
    return {
        "id": message_id, "thread_id": "1", "from": {"name": "", "email": sender},
        "to": [{"name": "", "email": "me@x.com"}], "reply_to": [], "subject": "Help", "date": date,
        "labels": list(labels), "text": "hi\n> old", "html": "",
    }


class FakeMailbox:
    address = "me@x.com"

    def __init__(self, messages):
        self.messages = messages
        self.sent: list[ComposeInput] = []

    def threads(self, *_):
        return {"threads": [{"id": "1", "date": self.messages[-1]["date"]}]}

    def thread(self, _):
        return {"messages": self.messages}

    def send(self, body):
        self.sent.append(body)


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.setattr(ar, "store", ar.AutoReplyStore(Path(tempfile.mkdtemp()) / "settings.json"))
    monkeypatch.setattr(ar, "generate_reply", lambda *_: "Thanks!")


def run(*messages):
    mailbox = FakeMailbox(list(messages))
    return ar.run("c", mailbox), mailbox


def test_quoted_history_is_removed():
    assert ar.strip_quotes("hi\n> quoted\nOn Mon, X wrote:\nold") == "hi"


def test_nothing_is_sent_while_switched_off():
    assert run(message("a", "cust@y.com"))[0] == 0


def test_replies_once_to_new_customer_mail():
    ar.store.set_enabled("c", True)
    sent, mailbox = run(message("b", "cust@y.com"))
    assert sent == 1
    reply = mailbox.sent[0]
    assert (reply.to, reply.subject, reply.reply_to_message_id) == ("cust@y.com", "Re: Help", "b")
    assert run(message("b", "cust@y.com"))[0] == 0


@pytest.mark.parametrize("sender", ["noreply@y.com", "mailer-daemon@y.com", "me@x.com"])
def test_automated_and_own_mail_is_never_answered(sender):
    ar.store.set_enabled("c", True)
    assert run(message("a", sender))[0] == 0


def test_mail_from_before_it_was_switched_on_is_ignored():
    ar.store.set_enabled("c", True)
    assert run(message("a", "cust@y.com", NOW - 2 * 24 * 3600 * 1000))[0] == 0


def test_one_chat_can_differ_from_the_company_switch():
    ar.store.set_enabled("c", True)
    ar.store.set_thread("c", "1", False)
    assert run(message("a", "cust@y.com"))[0] == 0


def test_a_single_chat_can_be_switched_on():
    ar.store.set_thread("c", "1", True)
    assert run(message("a", "cust@y.com"))[0] == 1


def test_mailbox_is_only_for_the_configured_company(monkeypatch):
    monkeypatch.setenv("SMTP_USERNAME", "me@x.com")
    monkeypatch.setenv("SMTP_PASSWORD", "abcd efgh")
    monkeypatch.setenv("MAIL_COMPANY_ID", "c")
    assert mailbox_account("c") == ("me@x.com", "abcdefgh")
    assert mailbox_account("other") is None


def test_machine_generated_mail_is_not_answered():
    ar.store.set_enabled("c", True)
    assert run({**message("a", "cust@y.com"), "automated": True})[0] == 0


def test_replies_are_labelled_and_marked_automated():
    ar.store.set_enabled("c", True)
    _, mailbox = run(message("a", "cust@y.com"))
    assert mailbox.sent[0].automated is True
    assert ar.DEFAULT_FOOTER in mailbox.sent[0].html


def test_daily_limit_stops_replies(monkeypatch):
    monkeypatch.setenv("MAIL_AUTO_REPLY_DAILY_LIMIT", "1")
    ar.store.set_enabled("c", True)
    assert run(message("a", "cust@y.com"))[0] == 1
    assert run(message("b", "cust@y.com"))[0] == 0
