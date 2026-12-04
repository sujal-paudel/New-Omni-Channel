from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field

from app.adapters.dependencies import get_message_use_case
from app.controllers.dependencies import require_current_user
from app.entities.errors import EntityNotFoundError
from app.entities.message import Message, MessageType
from app.entities.user import User
from app.use_cases.ports import MessageDeliveryError
from app.use_cases.messages import MessageUseCase

router = APIRouter(tags=["messages"])


class CreateMessageRequest(BaseModel):
    type: MessageType = MessageType.TEXT
    content: str | None = Field(default=None, max_length=10000)
    attachment_url: str | None = Field(default=None, max_length=2048)


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=list[Message],
)
async def list_messages(
    conversation_id: str,
    use_case: Annotated[MessageUseCase, Depends(get_message_use_case)],
    _: Annotated[User, Depends(require_current_user)],
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Message]:
    try:
        return await use_case.list_for_conversation(
            conversation_id, limit=limit, offset=offset
        )
    except EntityNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@router.get("/messages/search", response_model=list[Message])
async def search_messages(
    query: Annotated[str, Query(min_length=1, max_length=256)],
    use_case: Annotated[MessageUseCase, Depends(get_message_use_case)],
    _: Annotated[User, Depends(require_current_user)],
    conversation_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Message]:
    return await use_case.search(
        query,
        conversation_id=conversation_id,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=Message,
    status_code=status.HTTP_201_CREATED,
)
async def create_message(
    conversation_id: str,
    payload: CreateMessageRequest,
    use_case: Annotated[MessageUseCase, Depends(get_message_use_case)],
    _: Annotated[User, Depends(require_current_user)],
) -> Message:
    try:
        return await use_case.create(
            conversation_id,
            content=payload.content,
            message_type=payload.type,
            attachment_url=payload.attachment_url,
        )
    except EntityNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except MessageDeliveryError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post(
    "/conversations/{conversation_id}/read",
    response_model=list[Message],
)
async def mark_conversation_read(
    conversation_id: str,
    use_case: Annotated[MessageUseCase, Depends(get_message_use_case)],
    _: Annotated[User, Depends(require_current_user)],
) -> list[Message]:
    try:
        return await use_case.mark_read(conversation_id)
    except EntityNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@router.delete(
    "/messages/{message_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_message(
    message_id: str,
    use_case: Annotated[MessageUseCase, Depends(get_message_use_case)],
    _: Annotated[User, Depends(require_current_user)],
) -> Response:
    try:
        await use_case.soft_delete(message_id)
    except EntityNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)