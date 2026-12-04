from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, EmailStr, Field

from app.adapters.dependencies import (
    get_customer_merge_service,
    get_customer_use_case,
    get_tag_use_case,
)
from app.controllers.dependencies import require_current_user
from app.entities.customer import Customer, LiveChatVisitor
from app.entities.errors import EntityNotFoundError
from app.entities.tag import CustomerTag, Tag
from app.entities.user import User
from app.use_cases.customers import CustomerUseCase
from app.use_cases.tags import TagUseCase
from app.services.customer_merge_service import CustomerMergeService

router = APIRouter(prefix="/customers", tags=["customers"])


class CustomerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=32)
    external_ids: dict[str, str] = Field(default_factory=dict)


class CustomerUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=32)


class VisitorCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=32)


@router.get("", response_model=list[Customer])
async def list_customers(
    use_case: Annotated[CustomerUseCase, Depends(get_customer_use_case)],
    _: Annotated[User, Depends(require_current_user)],
    search: str | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Customer]:
    return await use_case.list(query=search, limit=limit, offset=offset)


@router.post("", response_model=Customer, status_code=status.HTTP_201_CREATED)
async def create_customer(
    payload: CustomerCreate,
    use_case: Annotated[CustomerUseCase, Depends(get_customer_use_case)],
    _: Annotated[User, Depends(require_current_user)],
) -> Customer:
    return await use_case.create(Customer(**payload.model_dump()))


@router.post(
    "/livechat-visitors",
    response_model=Customer,
    status_code=status.HTTP_201_CREATED,
)
async def create_live_chat_visitor(
    payload: VisitorCreate,
    use_case: Annotated[CustomerUseCase, Depends(get_customer_use_case)],
) -> Customer:
    visitor = LiveChatVisitor(**payload.model_dump())
    return await use_case.create_live_chat_visitor(visitor)


@router.get("/{customer_id}/tags", response_model=list[Tag])
async def list_customer_tags(
    customer_id: str,
    use_case: Annotated[TagUseCase, Depends(get_tag_use_case)],
    _: Annotated[User, Depends(require_current_user)],
) -> list[Tag]:
    try:
        return await use_case.list_for_customer(customer_id)
    except EntityNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@router.get("/{customer_id}", response_model=Customer)
async def get_customer(
    customer_id: str,
    use_case: Annotated[CustomerUseCase, Depends(get_customer_use_case)],
    _: Annotated[User, Depends(require_current_user)],
) -> Customer:
    try:
        return await use_case.get(customer_id)
    except EntityNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@router.patch("/{customer_id}", response_model=Customer)
async def update_customer(
    customer_id: str,
    payload: CustomerUpdate,
    use_case: Annotated[CustomerUseCase, Depends(get_customer_use_case)],
    _: Annotated[User, Depends(require_current_user)],
) -> Customer:
    changes = payload.model_dump(exclude_unset=True)
    try:
        return await use_case.update(customer_id, changes)
    except EntityNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@router.delete("/{customer_id}", status_code=status.HTTP_204_NO_CONTENT)
async def archive_customer(
    customer_id: str,
    use_case: Annotated[CustomerUseCase, Depends(get_customer_use_case)],
    _: Annotated[User, Depends(require_current_user)],
) -> Response:
    try:
        await use_case.archive(customer_id)
    except EntityNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put(
    "/{customer_id}/tags/{tag_id}",
    response_model=CustomerTag,
)
async def assign_tag(
    customer_id: str,
    tag_id: str,
    use_case: Annotated[TagUseCase, Depends(get_tag_use_case)],
    _: Annotated[User, Depends(require_current_user)],
) -> CustomerTag:
    try:
        return await use_case.assign(customer_id, tag_id)
    except EntityNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@router.delete(
    "/{customer_id}/tags/{tag_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_tag(
    customer_id: str,
    tag_id: str,
    use_case: Annotated[TagUseCase, Depends(get_tag_use_case)],
    _: Annotated[User, Depends(require_current_user)],
) -> Response:
    try:
        await use_case.remove(customer_id, tag_id)
    except EntityNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{primary_id}/merge/{duplicate_id}", response_model=Customer)
async def merge_customers(
    primary_id: str,
    duplicate_id: str,
    service: Annotated[
        CustomerMergeService, Depends(get_customer_merge_service)
    ],
    _: Annotated[User, Depends(require_current_user)],
) -> Customer:
    try:
        return await service.merge(primary_id, duplicate_id)
    except EntityNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error