from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import time
from threading import RLock
from ...core.ids import new_id

from fastapi import HTTPException

from .models import UserRecord, UserRole
from .repository import UserRepository
from .schemas import AuthUser, LoginInput


class AuthService:
    def __init__(self, repository: UserRepository | None = None) -> None:
        self.repository = repository or UserRepository()
        self._lock = RLock()
        self.ensure_bootstrap_super_admin()

    @staticmethod
    def _password_hash(password: str, salt: str | None = None) -> str:
        salt_value = salt or secrets.token_hex(16)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt_value.encode(), 200_000)
        return f"pbkdf2_sha256${salt_value}${base64.urlsafe_b64encode(digest).decode().rstrip('=')}"

    @classmethod
    def verify_password(cls, password: str, password_hash: str) -> bool:
        try:
            algorithm, salt, encoded = password_hash.split("$", 2)
            if algorithm != "pbkdf2_sha256":
                return False
            candidate = cls._password_hash(password, salt)
            return hmac.compare_digest(candidate, password_hash)
        except (ValueError, TypeError):
            return False

    def _secret(self) -> str:
        secret = os.getenv("AUTH_SECRET", "").strip()
        if secret:
            return secret
        # Anyone could sign their own session tokens with the built-in fallback.
        if os.getenv("APP_ENV", "").strip().lower() == "production":
            raise RuntimeError("AUTH_SECRET must be set when APP_ENV=production.")
        return "development-only-change-this-secret"

    def create_token(self, user: UserRecord) -> str:
        payload = f"{user.id}.{int(time.time()) + 60 * 60 * 24 * 7}.{secrets.token_urlsafe(16)}"
        signature = hmac.new(self._secret().encode(), payload.encode(), hashlib.sha256).hexdigest()
        return f"{payload}.{signature}"

    def verify_token(self, token: str) -> UserRecord:
        try:
            payload, signature = token.rsplit(".", 1)
            expected = hmac.new(self._secret().encode(), payload.encode(), hashlib.sha256).hexdigest()
            if not hmac.compare_digest(expected, signature):
                raise HTTPException(status_code=401, detail="Invalid or expired session.")
            user_id, expires_at, _ = payload.split(".", 2)
            if int(expires_at) < int(time.time()):
                raise HTTPException(status_code=401, detail="Invalid or expired session.")
        except (ValueError, TypeError):
            raise HTTPException(status_code=401, detail="Invalid or expired session.")
        user = self.repository.get_by_id(user_id)
        if user is None or not user.active:
            raise HTTPException(status_code=401, detail="Invalid or expired session.")
        return user

    def login(self, body: LoginInput) -> tuple[UserRecord, str]:
        user = self.repository.get_by_email(str(body.email))
        if user is None or not user.active or not self.verify_password(body.password, user.password_hash):
            raise HTTPException(status_code=401, detail="Invalid email or password.")
        return user, self.create_token(user)

    @staticmethod
    def public_user(user: UserRecord) -> AuthUser:
        return AuthUser(id=user.id, name=user.name, email=user.email, role=user.role, company_id=user.company_id)

    def ensure_bootstrap_super_admin(self) -> UserRecord | None:
        email = os.getenv("SUPER_ADMIN_EMAIL", "").strip().lower()
        password = os.getenv("SUPER_ADMIN_PASSWORD", "")
        name = os.getenv("SUPER_ADMIN_NAME", "Super Admin").strip() or "Super Admin"
        if not email or not password:
            return None
        existing = self.repository.get_by_email(email)
        if existing:
            return existing
        if self.repository.list():
            return None
        return self.repository.create(
            user_id=new_id(),
            name=name,
            email=email,
            password_hash=self._password_hash(password),
            role=UserRole.SUPER_ADMIN,
            company_id="",
        )
