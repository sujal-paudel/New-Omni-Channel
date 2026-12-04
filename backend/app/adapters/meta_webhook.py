import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Mapping

from app.entities.message import MessageType

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProviderInboundMessage:
    sender_id: str
    message_id: str | None
    message_type: MessageType
    content: str | None
    attachment_url: str | None
    created_at: datetime | None


class MetaWebhookAdapter:
    expected_object: str

    def parse_payload(self, payload: object) -> list[ProviderInboundMessage]:
        root = self._mapping(payload, "webhook payload")
        if root.get("object") != self.expected_object:
            raise ValueError("Unexpected Meta webhook object type")
        entries = root.get("entry")
        if not isinstance(entries, list):
            raise ValueError("Meta webhook payload must contain an entry list")

        normalized: list[ProviderInboundMessage] = []
        for entry_value in entries:
            entry = self._mapping(entry_value, "webhook entry")
            events = entry.get("messaging", [])
            if not isinstance(events, list):
                raise ValueError("Meta messaging events must be a list")
            for event_value in events:
                event = self._mapping(event_value, "messaging event")
                message_value = event.get("message")
                if message_value is None:
                    continue
                provider_message = self._mapping(message_value, "message")
                if provider_message.get("is_echo") is True:
                    continue
                sender = self._mapping(event.get("sender"), "sender")
                sender_id = sender.get("id")
                if not isinstance(sender_id, str) or not sender_id:
                    raise ValueError("Meta message is missing the sender ID")

                text = provider_message.get("text")
                content = text if isinstance(text, str) and text.strip() else None
                message_type, attachment_url = self._attachment(
                    provider_message.get("attachments")
                )
                if message_type is None:
                    if content is None:
                        logger.warning("Ignoring Meta event without supported message content")
                        continue
                    message_type = MessageType.TEXT
                elif attachment_url is None:
                    logger.warning("Ignoring Meta attachment without a usable URL")
                    continue

                timestamp_value = event.get("timestamp")
                created_at = (
                    datetime.fromtimestamp(timestamp_value / 1000, UTC)
                    if isinstance(timestamp_value, (int, float))
                    else None
                )
                message_id = provider_message.get("mid")
                normalized.append(
                    ProviderInboundMessage(
                        sender_id=sender_id,
                        message_id=message_id if isinstance(message_id, str) else None,
                        message_type=message_type,
                        content=content,
                        attachment_url=attachment_url,
                        created_at=created_at,
                    )
                )
        return normalized

    @staticmethod
    def _attachment(
        value: object,
    ) -> tuple[MessageType | None, str | None]:
        if not isinstance(value, list) or not value:
            return None, None
        attachment = MetaWebhookAdapter._mapping(value[0], "attachment")
        raw_type = attachment.get("type")
        payload = attachment.get("payload")
        if not isinstance(raw_type, str):
            return None, None
        if raw_type == "audio":
            message_type = MessageType.FILE
        else:
            try:
                message_type = MessageType(raw_type)
            except ValueError:
                logger.warning("Ignoring unsupported Meta attachment type: %s", raw_type)
                return None, None
        payload_map = MetaWebhookAdapter._mapping(payload, "attachment payload")
        url = payload_map.get("url")
        return message_type, url if isinstance(url, str) else None

    @staticmethod
    def _mapping(value: object, description: str) -> Mapping[str, object]:
        if not isinstance(value, Mapping):
            raise ValueError(f"Meta {description} must be an object")
        return value
