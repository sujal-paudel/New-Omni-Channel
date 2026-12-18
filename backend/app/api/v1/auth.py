from fastapi import APIRouter, Depends

from ...dependencies import get_auth_service, get_current_user
from ...modules.auth.schemas import (
    AuthResponse,
    AuthUser,
    ForgotPasswordInput,
    LoginInput,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=AuthResponse)
def login(body: LoginInput):
    user, token = get_auth_service().login(body)
    return AuthResponse(access_token=token, user=get_auth_service().public_user(user))


@router.get("/me", response_model=AuthUser)
def me(user=Depends(get_current_user)):
    return get_auth_service().public_user(user)


@router.post("/logout")
def logout(user=Depends(get_current_user)):
    return {"status": "logged_out"}


@router.post("/forgot-password")
def forgot_password(body: ForgotPasswordInput):
    return {"status": "If the account exists, password reset instructions will be sent."}
