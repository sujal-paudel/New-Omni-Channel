from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel

from ...core.ids import BYTECODE_COMPANY_ID


class UserRole(StrEnum):
    SUPER_ADMIN = "super_admin"
    MANAGER = "manager"
    OPERATOR = "operator"

    # Compatibility with users created before RBAC was introduced.
    OWNER = "owner"
    ADMIN = "admin"
    AGENT = "agent"


class UserRecord(BaseModel):
    id: str
    name: str
    email: str
    password_hash: str
    role: UserRole = UserRole.OPERATOR
    company_id: str = BYTECODE_COMPANY_ID
    active: bool = True
    created_at: datetime


__all__ = ["UserRole", "UserRecord"]
