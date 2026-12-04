from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, status

from app.adapters.dependencies import get_auth_use_case
from app.entities.user import User
from app.use_cases.auth import AuthenticationError, AuthUseCase


async def require_current_user(
    auth: Annotated[AuthUseCase, Depends(get_auth_use_case)],
    token: Annotated[str | None, Cookie(alias="access_token")] = None,
) -> User:
    if token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication is required",
        )
    try:
        return await auth.current_user(token)
    except AuthenticationError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid access token",
        ) from error
