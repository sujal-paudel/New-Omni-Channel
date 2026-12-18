from pydantic import BaseModel


class FacebookProviderConfig(BaseModel):
    page_id: str
