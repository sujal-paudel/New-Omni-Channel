import re

from pydantic import BaseModel, Field, field_validator

from ...core.ids import BYTECODE_COMPANY_ID
from ..auth.models import UserRole


class UserUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    role: UserRole | None = None
    company_id: str | None = None
    active: bool | None = None


class UserCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=3, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=8, max_length=128)
    role: UserRole = UserRole.OPERATOR
    company_id: str = BYTECODE_COMPANY_ID


class MerchantCreate(BaseModel):
    company_name: str = Field(min_length=2, max_length=120)
    website: str = Field(min_length=3, max_length=2048)
    logo_url: str = Field(default="", max_length=2048)
    manager_name: str = Field(min_length=2, max_length=120)
    manager_email: str = Field(min_length=3, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    manager_password: str = Field(min_length=8, max_length=128)

    @field_validator("logo_url")
    @classmethod
    def _valid_logo_url(cls, value: str) -> str:
        value = value.strip()
        if value and not re.match(r"^https?://[^\s/]+\.[^\s/]+", value, re.I):
            raise ValueError("Logo URL must be a valid http(s) link")
        return value


class MerchantUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    website: str = Field(min_length=3, max_length=2048)
    logo_url: str = Field(default="", max_length=2048)

    @field_validator("logo_url")
    @classmethod
    def _valid_logo_url(cls, value: str) -> str:
        value = value.strip()
        if value and not re.match(r"^https?://[^\s/]+\.[^\s/]+", value, re.I):
            raise ValueError("Logo URL must be a valid http(s) link")
        return value


class Merchant(BaseModel):
    id: str
    name: str
    website: str
    logo_url: str
