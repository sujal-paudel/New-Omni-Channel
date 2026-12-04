from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, SecretStr

from app.adapters.dependencies import get_auth_use_case
from app.config import Settings, get_settings
from app.entities.user import User
from app.use_cases.auth import (
    AuthenticationConfigurationError,
    AuthenticationError,
    AuthSession,
    AuthUseCase,
)

router = APIRouter(prefix="/auth", tags=["authentication"])


class LoginRequest(BaseModel):
    email: EmailStr
    password: SecretStr


class PublicUser(BaseModel):
    id: str
    email: EmailStr
    full_name: str
    role: str
    is_active: bool

    @classmethod
    def from_entity(cls, user: User) -> "PublicUser":
        return cls(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=user.role,
            is_active=user.is_active,
        )


def _set_auth_cookies(
    response: Response, session: AuthSession, settings: Settings
) -> None:
    secure = settings.app_environment == "production"
    response.set_cookie(
        "access_token",
        session.access_token,
        max_age=settings.access_token_minutes * 60,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        "refresh_token",
        session.refresh_token,
        max_age=settings.refresh_token_days * 86400,
        httponly=True,
        secure=secure,
        samesite="lax",
        path=f"{settings.api_prefix}/auth",
    )


def _clear_auth_cookies(response: Response, settings: Settings) -> None:
    response.delete_cookie("access_token", path="/", samesite="lax")
    response.delete_cookie(
        "refresh_token",
        path=f"{settings.api_prefix}/auth",
        samesite="lax",
    )


@router.post("/login", response_model=PublicUser)
async def login(
    credentials: LoginRequest,
    response: Response,
    auth: Annotated[AuthUseCase, Depends(get_auth_use_case)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PublicUser:
    try:
        session = await auth.login(
            str(credentials.email), credentials.password.get_secret_value()
        )
    except AuthenticationError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        ) from error
    except AuthenticationConfigurationError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error
    _set_auth_cookies(response, session, settings)
    return PublicUser.from_entity(session.user)


@router.post("/refresh", response_model=PublicUser)
async def refresh(
    response: Response,
    auth: Annotated[AuthUseCase, Depends(get_auth_use_case)],
    settings: Annotated[Settings, Depends(get_settings)],
    token: Annotated[str | None, Cookie(alias="refresh_token")] = None,
) -> PublicUser:
    if token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token is required",
        )
    try:
        session = await auth.refresh(token)
    except AuthenticationError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        ) from error
    _set_auth_cookies(response, session, settings)
    return PublicUser.from_entity(session.user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    response: Response,
    auth: Annotated[AuthUseCase, Depends(get_auth_use_case)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    await auth.logout(request.cookies.get("refresh_token"))
    _clear_auth_cookies(response, settings)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=PublicUser)
async def current_user(
    auth: Annotated[AuthUseCase, Depends(get_auth_use_case)],
    token: Annotated[str | None, Cookie(alias="access_token")] = None,
) -> PublicUser:
    if token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication is required",
        )
    try:
        user = await auth.current_user(token)
    except AuthenticationError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid access token",
        ) from error
    return PublicUser.from_entity(user)