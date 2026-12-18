from pydantic import BaseModel


class FacebookWebhookPayload(BaseModel):
    object: str
