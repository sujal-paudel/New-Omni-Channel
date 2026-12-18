from pydantic import BaseModel


class TelegramWebhookPayload(BaseModel):
    update_id: int
