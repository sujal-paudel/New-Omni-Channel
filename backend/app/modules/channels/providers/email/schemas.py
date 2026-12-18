from pydantic import BaseModel


class EmailProviderConfig(BaseModel):
    account: str
