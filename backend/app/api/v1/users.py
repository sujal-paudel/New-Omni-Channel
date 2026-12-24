from ...core.ids import new_id

from fastapi import APIRouter, Depends, HTTPException

from ...dependencies import get_auth_service, get_current_user
from ...core.permissions import is_super_admin, is_manager
from ...modules.auth.models import UserRecord, UserRole
from ...modules.auth.schemas import AuthUser
from ...modules.users.schemas import Merchant, MerchantCreate, MerchantUpdate, UserCreate, UserUpdate
from ...legacy_main import companies

router = APIRouter(prefix="/users", tags=["users"])


def _require_super_admin(user: UserRecord) -> None:
    if not is_super_admin(user):
        raise HTTPException(status_code=403, detail="Super administrator access required.")


def _require_manager(user: UserRecord) -> None:
    if not is_manager(user):
        raise HTTPException(status_code=403, detail="Manager access required.")


@router.get("", response_model=list[AuthUser])
def list_users(user: UserRecord = Depends(get_current_user)):
    _require_manager(user)
    repository = get_auth_service().repository
    if is_super_admin(user):
        users = repository.list()
    else:
        users = [item for item in repository.list() if item.company_id == user.company_id]
    return [get_auth_service().public_user(item) for item in users]


@router.post("", response_model=AuthUser, status_code=201)
def create_user(body: UserCreate, user: UserRecord = Depends(get_current_user)):
    _require_manager(user)
    if body.role == UserRole.SUPER_ADMIN:
        raise HTTPException(status_code=403, detail="Only the existing super administrator can create super-admin accounts.")
    if body.role == UserRole.MANAGER and not is_super_admin(user):
        raise HTTPException(status_code=403, detail="Only a super administrator can create managers.")
    if not is_super_admin(user) and body.role != UserRole.OPERATOR:
        raise HTTPException(status_code=403, detail="Merchant administrators can only create operator accounts.")

    repository = get_auth_service().repository
    if repository.get_by_email(body.email):
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    company_id = body.company_id
    if not is_super_admin(user):
        company_id = user.company_id

    created = repository.create(
        user_id=new_id(),
        name=body.name,
        email=body.email.lower(),
        password_hash=get_auth_service()._password_hash(body.password),
        role=body.role,
        company_id=company_id,
    )
    return get_auth_service().public_user(created)


@router.patch("/{user_id}", response_model=AuthUser)
def update_user(user_id: str, body: UserUpdate, user: UserRecord = Depends(get_current_user)):
    _require_manager(user)
    repository = get_auth_service().repository
    existing = repository.get_by_id(user_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="User not found.")
    if not is_super_admin(user) and existing.company_id != user.company_id:
        raise HTTPException(status_code=403, detail="You cannot modify users outside your merchant.")

    changes = body.model_dump(exclude_unset=True)
    if not is_super_admin(user):
        if existing.id != user.id and existing.role not in (UserRole.OPERATOR, UserRole.AGENT):
            raise HTTPException(status_code=403, detail="Merchant administrators can only manage operator accounts.")
        if "company_id" in changes:
            raise HTTPException(status_code=403, detail="Merchant administrators cannot move users between companies.")
        if body.role is not None and body.role not in (UserRole.OPERATOR, UserRole.AGENT):
            raise HTTPException(status_code=403, detail="Merchant administrators cannot assign administrative roles.")
        if existing.id == user.id and set(changes) - {"name"}:
            raise HTTPException(status_code=403, detail="You can only update your own name.")
    if body.role == UserRole.SUPER_ADMIN:
        _require_super_admin(user)
    try:
        updated = repository.update(user_id, **changes)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="User not found.") from exc
    return get_auth_service().public_user(updated)


@router.delete("/{user_id}", status_code=204)
def delete_user(user_id: str, user: UserRecord = Depends(get_current_user)):
    _require_super_admin(user)
    if user_id == user.id:
        raise HTTPException(status_code=400, detail="You cannot delete your own account.")
    repository = get_auth_service().repository
    existing = repository.get_by_id(user_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="User not found.")
    if existing.role == UserRole.SUPER_ADMIN:
        raise HTTPException(status_code=403, detail="Super administrator accounts cannot be deleted.")
    repository.delete(user_id)


@router.get("/merchants", response_model=list[Merchant])
def list_merchants(user: UserRecord = Depends(get_current_user)):
    _require_super_admin(user)
    return [Merchant(id=item.id, name=item.name, website=str(item.website), logo_url=item.logo_url) for item in companies.list()]


@router.post("/merchants", status_code=201)
def create_merchant(body: MerchantCreate, user: UserRecord = Depends(get_current_user)):
    _require_super_admin(user)
    repository = get_auth_service().repository
    if repository.get_by_email(body.manager_email):
        raise HTTPException(status_code=409, detail="A user with this manager email already exists.")
    try:
        merchant = companies.create(body.company_name, body.website, body.logo_url)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    manager = repository.create(
        user_id=new_id(),
        name=body.manager_name,
        email=body.manager_email.lower(),
        password_hash=get_auth_service()._password_hash(body.manager_password),
        role=UserRole.MANAGER,
        company_id=merchant.id,
    )
    return {
        "merchant": Merchant(id=merchant.id, name=merchant.name, website=str(merchant.website), logo_url=merchant.logo_url).model_dump(),
        "manager": get_auth_service().public_user(manager).model_dump(),
    }


@router.put("/merchants/{company_id}", response_model=Merchant)
def update_merchant(company_id: str, body: MerchantUpdate, user: UserRecord = Depends(get_current_user)):
    _require_super_admin(user)
    try:
        item = companies.update(company_id, body.name, body.website, body.logo_url)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Merchant not found.") from exc
    return Merchant(id=item.id, name=item.name, website=str(item.website), logo_url=item.logo_url)


@router.delete("/merchants/{company_id}", status_code=204)
def delete_merchant(company_id: str, user: UserRecord = Depends(get_current_user)):
    _require_super_admin(user)
    if user.company_id == company_id:
        raise HTTPException(status_code=400, detail="You cannot delete your own merchant.")
    try:
        companies.delete(company_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Merchant not found.") from exc
    get_auth_service().repository.delete_by_company(company_id)
