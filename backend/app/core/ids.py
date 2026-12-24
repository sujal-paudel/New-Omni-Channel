"""Identifiers for every record the app creates.

Ids are UUIDs, written in their canonical text form because RushDB and the JSON files have no uuid type.
Ids that other systems give us (Meta, Gmail) stay plain text: they are not ours to format.
"""

from __future__ import annotations

from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

_NAMESPACE = uuid5(NAMESPACE_URL, "https://omnichannel.local/ids")


def new_id() -> str:
    return str(uuid4())


def stable_id(name: str) -> str:
    """The same id every time for a name, for records that exist on every install (default companies, demo chats)."""
    return str(uuid5(_NAMESPACE, name))


def is_uuid(value: str) -> bool:
    try:
        return str(UUID(value)) == value.lower()
    except (ValueError, AttributeError, TypeError):
        return False


# Companies every install starts with, and the demo chats shown before real channels are connected.
BYTECODE_COMPANY_ID = stable_id("company:bytecode-developers")
BRANDCODE_COMPANY_ID = stable_id("company:brandcode-digital")
