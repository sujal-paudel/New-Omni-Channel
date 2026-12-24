"""Which mailbox, if any, a company has: the one account configured in backend/.env."""

from __future__ import annotations

import os


def mailbox_account(company_id: str) -> tuple[str, str] | None:
    """The address and app password of the company's mailbox, or None when it has none."""
    address = os.getenv("SMTP_USERNAME", "").strip()
    # Google shows app passwords in groups separated by spaces.
    password = "".join(os.getenv("SMTP_PASSWORD", "").split())
    if company_id != os.getenv("MAIL_COMPANY_ID", "").strip() or not address or not password:
        return None
    return address, password
