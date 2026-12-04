from typing import Annotated

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, EmailStr, Field

from app.adapters.dependencies import get_livechat_use_case
from app.entities.conversation import Conversation
from app.entities.customer import Customer, LiveChatVisitor
from app.use_cases.livechat import LiveChatUseCase

router = APIRouter(prefix="/livechat", tags=["live chat"])


class VisitorSessionRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=32)


class VisitorSessionResponse(BaseModel):
    customer: Customer
    conversation: Conversation
    visitor_token: str


@router.post(
    "/sessions",
    response_model=VisitorSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_visitor_session(
    payload: VisitorSessionRequest,
    use_case: Annotated[LiveChatUseCase, Depends(get_livechat_use_case)],
) -> VisitorSessionResponse:
    session = await use_case.create_session(LiveChatVisitor(**payload.model_dump()))
    return VisitorSessionResponse(
        customer=session.customer,
        conversation=session.conversation,
        visitor_token=session.visitor_token,
    )
