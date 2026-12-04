import json
import hmac
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel
from fastapi.responses import PlainTextResponse

from app.adapters.dependencies import (
    get_integration_settings_use_case,
    get_meta_webhook_use_case,
)
from app.config import Settings, get_settings
from app.controllers.dependencies import require_current_user
from app.entities.conversation import Channel
from app.entities.user import User
from app.use_cases.integration_settings import (
    IntegrationSettingsUseCase,
    IntegrationStatus,
)
from app.use_cases.integrations import MetaWebhookUseCase

router = APIRouter(prefix="/integrations", tags=["integrations"])


class IntegrationSettingUpdate(BaseModel):
    enabled: bool


@router.get("/settings", response_model=list[IntegrationStatus])
async def list_integration_settings(
    use_case: Annotated[
        IntegrationSettingsUseCase, Depends(get_integration_settings_use_case)
    ],
    _: Annotated[User, Depends(require_current_user)],
) -> list[IntegrationStatus]:
    return await use_case.list()


@router.patch("/settings/{channel}", response_model=IntegrationStatus)
async def update_integration_setting(
    channel: Channel,
    payload: IntegrationSettingUpdate,
    use_case: Annotated[
        IntegrationSettingsUseCase, Depends(get_integration_settings_use_case)
    ],
    _: Annotated[User, Depends(require_current_user)],
) -> IntegrationStatus:
    try:
        return await use_case.set_enabled(channel, payload.enabled)
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get(
    "/instagram/webhook",
    response_class=PlainTextResponse,
    include_in_schema=False,
)
@router.get(
    "/messenger/webhook",
    response_class=PlainTextResponse,
    include_in_schema=False,
)
async def verify_meta_webhook(
    mode: Annotated[str | None, Query(alias="hub.mode")] = None,
    verify_token: Annotated[str | None, Query(alias="hub.verify_token")] = None,
    challenge: Annotated[str | None, Query(alias="hub.challenge")] = None,
    settings: Settings = Depends(get_settings),
) -> PlainTextResponse:
    expected = settings.meta_verify_token
    if expected is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="META_VERIFY_TOKEN is not configured",
        )
    if (
        mode != "subscribe"
        or verify_token is None
        or challenge is None
        or not hmac.compare_digest(
            expected.get_secret_value(), verify_token
        )
    ):
        raise HTTPException(status_code=403, detail="Webhook verification failed")
    return PlainTextResponse(challenge)


async def _receive_meta_webhook(
    request: Request,
    channel: Channel,
    use_case: MetaWebhookUseCase,
    settings: Settings,
) -> dict[str, int]:
    if settings.meta_app_secret is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="META_APP_SECRET is not configured",
        )
    body = await request.body()
    signature = request.headers.get("x-hub-signature-256")
    if not use_case.verify_signature(body, signature):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")
    try:
        payload = json.loads(body)
    except json.JSONDecodeError as error:
        raise HTTPException(status_code=400, detail="Invalid JSON payload") from error
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Webhook body must be an object")
    try:
        processed = await use_case.process(channel, payload)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return {"processed": processed}


@router.post("/instagram/webhook")
async def receive_instagram_webhook(
    request: Request,
    use_case: Annotated[MetaWebhookUseCase, Depends(get_meta_webhook_use_case)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, int]:
    return await _receive_meta_webhook(
        request, Channel.INSTAGRAM, use_case, settings
    )


@router.post("/messenger/webhook")
async def receive_messenger_webhook(
    request: Request,
    use_case: Annotated[MetaWebhookUseCase, Depends(get_meta_webhook_use_case)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, int]:
    return await _receive_meta_webhook(
        request, Channel.MESSENGER, use_case, settings
    )