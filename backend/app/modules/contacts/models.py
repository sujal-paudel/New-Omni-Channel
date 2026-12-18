from pydantic import BaseModel, Field


class Contact(BaseModel):
    name: str
    email: str
    conversation_id: str
