from pydantic import BaseModel


class InstagramWebhookPayload(BaseModel):
    object: str
