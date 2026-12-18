from fastapi import HTTPException

from ..modules.auth.models import UserRecord, UserRole


def normalize_role(role: str) -> str:
    return {
        "owner": "manager",
        "admin": "manager",
        "agent": "operator",
    }.get(role, role)


def is_super_admin(user: UserRecord) -> bool:
    return user.role in (UserRole.SUPER_ADMIN, UserRole.OWNER)


def is_manager(user: UserRecord) -> bool:
    return user.role in (UserRole.SUPER_ADMIN, UserRole.MANAGER, UserRole.OWNER, UserRole.ADMIN)


def is_operator(user: UserRecord) -> bool:
    return normalize_role(str(user.role)) in ("super_admin", "manager", "operator")


def require_super_admin(user: UserRecord) -> None:
    if not is_super_admin(user):
        raise HTTPException(status_code=403, detail="Super administrator access required.")


def require_manager(user: UserRecord) -> None:
    if not is_manager(user):
        raise HTTPException(status_code=403, detail="Manager access required.")


def require_company_access(company_id: str | None, active_company_id: str, shared: bool) -> str | None:
    if shared:
        return company_id
    if company_id is not None and company_id != active_company_id:
        raise HTTPException(status_code=403, detail="Shared workspace access is disabled for this company.")
    return active_company_id
