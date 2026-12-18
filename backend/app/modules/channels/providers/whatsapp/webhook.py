from pydantic import BaseModel


class WhatsAppWebhookPayload(BaseModel):
    object: str
