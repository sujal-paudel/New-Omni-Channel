from pydantic import BaseModel


class ChannelStatus(BaseModel):
    channel: str
    connected: bool
