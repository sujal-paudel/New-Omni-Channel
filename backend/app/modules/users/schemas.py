from pydantic import BaseModel, Field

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
    company_id: str = "bytecode-developers"


class MerchantCreate(BaseModel):
    company_name: str = Field(min_length=2, max_length=120)
    website: str = Field(min_length=3, max_length=2048)
    logo_url: str = Field(default="", max_length=2048)
    manager_name: str = Field(min_length=2, max_length=120)
    manager_email: str = Field(min_length=3, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    manager_password: str = Field(min_length=8, max_length=128)


class Merchant(BaseModel):
    id: str
    name: str
    website: str
    logo_url: str
