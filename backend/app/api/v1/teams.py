from fastapi import APIRouter, Depends, HTTPException

from ...dependencies import get_auth_service, get_current_user
from ...core.permissions import is_manager, is_super_admin
from ...modules.auth.models import UserRecord

router = APIRouter(prefix="/teams", tags=["teams"])


@router.get("/members")
def list_team_members(user: UserRecord = Depends(get_current_user)):
    if not is_manager(user):
        raise HTTPException(status_code=403, detail="Manager access required.")
    repository = get_auth_service().repository
    members = repository.list()
    if not is_super_admin(user):
        members = [member for member in members if member.company_id == user.company_id]
    return {
        "members": [
            get_auth_service().public_user(member).model_dump()
            for member in members
        ]
    }
