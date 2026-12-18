from fastapi import Header, HTTPException, Request

from .integrations import get_integration_service
from .legacy_main import companies, store, feature_store
from .modules.auth.repository import UserRepository
from .modules.auth.service import AuthService

_auth_service = AuthService(UserRepository())
_auth_service.ensure_bootstrap_super_admin()


def get_store():
    return store


def get_companies():
    return companies


def get_feature_store():
    return feature_store


def get_integration(company_id: str):
    return get_integration_service(company_id)


def get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",", 1)[0].strip()
    return request.client.host if request.client else ""


def get_auth_service() -> AuthService:
    return _auth_service


def get_current_user(authorization: str | None = Header(default=None)):
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Authentication required.")
    token = authorization.split(" ", 1)[1].strip()
    return _auth_service.verify_token(token)
