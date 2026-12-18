from pydantic import BaseModel, Field

from .models import UserRole


class LoginInput(BaseModel):
    email: str = Field(min_length=3, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=1, max_length=128)


class ForgotPasswordInput(BaseModel):
    email: str = Field(min_length=3, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class AuthUser(BaseModel):
    id: str
    name: str
    email: str
    role: UserRole
    company_id: str


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: AuthUser


class AuthState(BaseModel):
    provider: str = ""
    company_id: str = ""
