from pydantic import BaseModel


class WhatsAppProviderConfig(BaseModel):
    phone_number_id: str
