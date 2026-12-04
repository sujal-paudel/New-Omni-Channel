from typing import Annotated

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field

from app.adapters.dependencies import get_tag_use_case
from app.controllers.dependencies import require_current_user
from app.entities.tag import Tag
from app.entities.user import User
from app.use_cases.tags import TagUseCase
    
router = APIRouter(prefix="/tags", tags=["tags"])


class TagCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    color: str = Field(default="#64748b", pattern=r"^#[0-9A-Fa-f]{6}$")


@router.get("", response_model=list[Tag])
async def list_tags(
    use_case: Annotated[TagUseCase, Depends(get_tag_use_case)],
    _: Annotated[User, Depends(require_current_user)],
) -> list[Tag]:
    return await use_case.list()


@router.post("", response_model=Tag, status_code=status.HTTP_201_CREATED)
async def create_tag(
    payload: TagCreate,
    use_case: Annotated[TagUseCase, Depends(get_tag_use_case)],
    _: Annotated[User, Depends(require_current_user)],
) -> Tag:
    return await use_case.create(Tag(**payload.model_dump()))
