from typing import Literal

from pydantic import EmailStr, Field

from app.entities.base import Entity


class User(Entity):
    email: EmailStr
    password_hash: str = Field(repr=False)
    full_name: str = Field(min_length=1, max_length=255)
    role: Literal["admin"] = "admin"
    is_active: bool = True
