import httpx

from app.config import Settings
from app.entities.message import Message, MessageType


class InstagramService:
    def __init__(self, settings: Settings, timeout_seconds: float = 10.0) -> None:
        self._settings = settings
        self._timeout_seconds = timeout_seconds

    async def send_message(
        self, recipient_id: str, message: Message
    ) -> str | None:
        token = self._settings.instagram_access_token
        account_id = self._settings.instagram_account_id
        version = self._settings.meta_graph_api_version
        if token is None or account_id is None or version is None:
            raise RuntimeError(
                "Instagram access token, account ID, and Meta API version are required"
            )
        if message.type == MessageType.FILE:
            raise ValueError("Instagram does not support file attachments")
        url = f"https://graph.facebook.com/{version}/{account_id}/messages"
        message_payload: dict[str, object]
        if message.type == MessageType.TEXT:
            if not message.content or not message.content.strip():
                raise ValueError("Instagram message text must not be empty")
            message_payload = {"text": message.content}
        else:
            if message.attachment_url is None:
                raise ValueError("Instagram media messages require an attachment URL")
            message_payload = {
                "attachment": {
                    "type": message.type.value,
                    "payload": {
                        "url": message.attachment_url,
                        "is_reusable": True,
                    },
                }
            }
        async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
            response = await client.post(
                url,
                headers={
                    "Authorization": f"Bearer {token.get_secret_value()}",
                    "Content-Type": "application/json",
                },
                json={
                    "recipient": {"id": recipient_id},
                    "message": message_payload,
                },
            )
            response.raise_for_status()
            payload = response.json()
            provider_id = payload.get("message_id")
            return provider_id if isinstance(provider_id, str) else None