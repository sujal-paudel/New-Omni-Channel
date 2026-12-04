from typing import Annotated, Literal

from fastapi import APIRouter, Cookie, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, ValidationError, model_validator

from app.adapters.livechat_adapters import WidgetEvent
from app.adapters.dependencies import (
    get_auth_use_case,
    get_livechat_use_case,
    get_message_use_case,
    get_websocket_manager,
)
from app.config import get_settings
from app.entities.errors import EntityNotFoundError
from app.entities.message import MessageDirection, MessageType
from app.use_cases.auth import AuthenticationError

router = APIRouter(tags=["realtime"])


class ClientEvent(BaseModel):
    event: Literal["typing", "read_receipt"]
    conversation_id: str
    is_typing: bool | None = None
    message_id: str | None = None

    @model_validator(mode="after")
    def validate_event(self) -> "ClientEvent":
        if self.event == "typing" and self.is_typing is None:
            raise ValueError("Typing events require is_typing")
        return self


@router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    access_token: Annotated[str | None, Cookie(alias="access_token")] = None,
) -> None:
    if access_token is None:
        await websocket.close(code=1008, reason="Authentication required")
        return
    try:
        user = await get_auth_use_case().current_user(access_token)
    except AuthenticationError:
        await websocket.close(code=1008, reason="Invalid access token")
        return

    manager = get_websocket_manager()
    await manager.connect(user.id, websocket)
    try:
        while True:
            payload = await websocket.receive_json()
            try:
                event = ClientEvent.model_validate(payload)
            except ValidationError:
                await websocket.send_json(
                    {"event": "error", "detail": "Invalid WebSocket event"}
                )
                continue
            if event.event == "typing":
                typing_event = {
                    "event": "typing",
                    "conversation_id": event.conversation_id,
                    "user_id": user.id,
                    "is_typing": event.is_typing,
                }
                await manager.broadcast(typing_event)
                await manager.send_to_client(
                    f"livechat:{event.conversation_id}", typing_event
                )
            else:
                await get_message_use_case().mark_read(
                    event.conversation_id, event.message_id
                )
    except WebSocketDisconnect:
        await manager.disconnect(user.id, websocket)


@router.websocket("/livechat/ws/{conversation_id}")
async def livechat_websocket_endpoint(
    websocket: WebSocket,
    conversation_id: str,
    token: str,
) -> None:
    settings = get_settings()
    origin = websocket.headers.get("origin")
    if origin not in settings.cors_origin_list:
        await websocket.close(code=1008, reason="Origin is not allowed")
        return
    try:
        await get_livechat_use_case().authenticate_visitor(conversation_id, token)
    except (PermissionError, EntityNotFoundError):
        await websocket.close(code=1008, reason="Invalid visitor session")
        return

    client_id = f"livechat:{conversation_id}"
    manager = get_websocket_manager()
    await manager.connect(client_id, websocket)
    await websocket.send_json({"event": "connected", "conversation_id": conversation_id})
    message_use_case = get_message_use_case()
    try:
        while True:
            payload = await websocket.receive_json()
            try:
                event = WidgetEvent.model_validate(payload)
            except ValidationError:
                await websocket.send_json(
                    {"event": "error", "detail": "Invalid Live Chat event"}
                )
                continue
            if event.event == "typing":
                typing_event = {
                    "event": "typing",
                    "conversation_id": conversation_id,
                    "sender": "visitor",
                    "is_typing": event.is_typing,
                }
                await manager.broadcast(typing_event)
            else:
                try:
                    await message_use_case.create(
                        conversation_id,
                        content=event.content,
                        message_type=MessageType.TEXT,
                        attachment_url=None,
                        direction=MessageDirection.INBOUND,
                    )
                except ValueError:
                    await websocket.send_json(
                        {"event": "error", "detail": "Invalid message"}
                    )
    except WebSocketDisconnect:
        await manager.disconnect(client_id, websocket)