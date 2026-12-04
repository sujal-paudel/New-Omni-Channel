from pydantic import Field

from app.entities.base import Entity


class Attachment(Entity):
    file_name: str = Field(min_length=1, max_length=255)
    file_url: str = Field(min_length=1)
    mime_type: str = Field(min_length=1, max_length=255)
    size: int = Field(ge=0)
    cloudinary_public_id: str = Field(min_length=1)