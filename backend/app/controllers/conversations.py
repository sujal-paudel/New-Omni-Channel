from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from app.adapters.dependencies import get_conversation_use_case
from app.controllers.dependencies import require_current_user
from app.entities.conversation import Channel, Conversation, ConversationStatus
from app.entities.errors import EntityNotFoundError
from app.entities.user import User
from app.use_cases.conversations import ConversationUseCase

router = APIRouter(prefix="/conversations", tags=["conversations"])


class ConversationCreate(BaseModel):
    customer_id: str
    channel: Channel


class ConversationStatusUpdate(BaseModel):
    status: ConversationStatus


@router.get("", response_model=list[Conversation])
async def list_conversations(
    use_case: Annotated[ConversationUseCase, Depends(get_conversation_use_case)],
    _: Annotated[User, Depends(require_current_user)],
    status_filter: Annotated[ConversationStatus | None, Query(alias="status")] = None,
    channel: Channel | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Conversation]:
    return await use_case.list(
        status=status_filter, channel=channel, limit=limit, offset=offset
    )


@router.post(
    "",
    response_model=Conversation,
    status_code=status.HTTP_201_CREATED,
)
async def create_conversation(
    payload: ConversationCreate,
    use_case: Annotated[ConversationUseCase, Depends(get_conversation_use_case)],
    _: Annotated[User, Depends(require_current_user)],
) -> Conversation:
    try:
        return await use_case.create(payload.customer_id, payload.channel)
    except EntityNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@router.patch("/{conversation_id}/status", response_model=Conversation)
async def update_conversation_status(
    conversation_id: str,
    payload: ConversationStatusUpdate,
    use_case: Annotated[ConversationUseCase, Depends(get_conversation_use_case)],
    _: Annotated[User, Depends(require_current_user)],
) -> Conversation:
    try:
        return await use_case.update_status(conversation_id, payload.status)
    except EntityNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error