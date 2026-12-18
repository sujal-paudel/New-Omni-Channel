from pydantic import BaseModel


class InstagramProviderConfig(BaseModel):
    account_id: str
