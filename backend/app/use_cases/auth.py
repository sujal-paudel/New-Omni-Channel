from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import hashlib
import hmac

import anyio

from app.config import Settings
from app.entities.audit_log import AuditLog
from app.entities.refresh_token import RefreshToken
from app.entities.user import User
from app.use_cases.ports import AuthTokenService, Repository


class AuthenticationError(Exception):
    pass


class AuthenticationConfigurationError(RuntimeError):
    pass


@dataclass(frozen=True)
class AuthSession:
    user: User
    access_token: str
    refresh_token: str
    access_expires_at: datetime
    refresh_expires_at: datetime


class AuthUseCase:
    def __init__(
        self,
        users: Repository[User],
        refresh_tokens: Repository[RefreshToken],
        audit_logs: Repository[AuditLog],
        jwt_service: AuthTokenService,
        settings: Settings,
    ) -> None:
        self._users = users
        self._refresh_tokens = refresh_tokens
        self._audit_logs = audit_logs
        self._jwt = jwt_service
        self._settings = settings
        self._bootstrap_lock = anyio.Lock()
        self._rotation_lock = anyio.Lock()

    async def login(self, email: str, password: str) -> AuthSession:
        user = await self._ensure_admin()
        valid_password = await self._jwt.verify_password(
            password, user.password_hash
        )
        if user.email.casefold() != email.casefold() or not user.is_active or not valid_password:
            raise AuthenticationError("Invalid email or password")
        await self._record_audit(user.id, "auth.login")
        return await self._issue_session(user)

    async def refresh(self, token: str) -> AuthSession:
        claims = await self._jwt.decode(token, "refresh")
        if claims is None:
            raise AuthenticationError("Invalid refresh token")

        async with self._rotation_lock:
            stored = await self._refresh_tokens.get(claims.jti)
            now = datetime.now(UTC)
            if (
                stored is None
                or stored.revoked_at is not None
                or stored.expires_at <= now
                or not hmac.compare_digest(stored.token_hash, self._token_hash(token))
            ):
                raise AuthenticationError("Invalid refresh token")

            user = await self._users.get(stored.user_id)
            if user is None or not user.is_active:
                raise AuthenticationError("Invalid refresh token")

            await self._refresh_tokens.update(stored.id, {"revoked_at": now})
            await self._record_audit(user.id, "auth.refresh")
            return await self._issue_session(user)

    async def logout(self, token: str | None) -> None:
        if token is None:
            return
        claims = await self._jwt.decode(token, "refresh")
        if claims is None:
            return
        stored = await self._refresh_tokens.get(claims.jti)
        if stored is None or stored.revoked_at is not None:
            return
        if not hmac.compare_digest(stored.token_hash, self._token_hash(token)):
            return
        await self._refresh_tokens.update(stored.id, {"revoked_at": datetime.now(UTC)})
        await self._record_audit(stored.user_id, "auth.logout")

    async def _record_audit(self, user_id: str, action: str) -> None:
        await self._audit_logs.create(
            AuditLog(
                actor_id=user_id,
                action=action,
                resource_type="user",
                resource_id=user_id,
            )
        )

    async def current_user(self, token: str) -> User:
        claims = await self._jwt.decode(token, "access")
        if claims is None:
            raise AuthenticationError("Invalid access token")
        user = await self._users.get(claims.sub)
        if user is None or not user.is_active:
            raise AuthenticationError("Invalid access token")
        return user

    async def _ensure_admin(self) -> User:
        if not self._settings.admin_email or self._settings.admin_password is None:
            raise AuthenticationConfigurationError(
                "ADMIN_EMAIL and ADMIN_PASSWORD must be configured"
            )
        email = self._settings.admin_email.strip().casefold()
        if not email:
            raise AuthenticationConfigurationError("ADMIN_EMAIL must not be empty")
        async with self._bootstrap_lock:
            user = await self._users.find_one({"email": email})
            if user is not None:
                return user
            password = self._settings.admin_password.get_secret_value()
            if len(password) < 12:
                raise AuthenticationConfigurationError(
                    "ADMIN_PASSWORD must contain at least 12 characters"
                )
            password_hash = await self._jwt.hash_password(password)
            return await self._users.create(
                User(
                    email=email,
                    password_hash=password_hash,
                    full_name=self._settings.admin_name,
                )
            )

    async def _issue_session(self, user: User) -> AuthSession:
        access = await self._jwt.issue(
            user.id,
            "access",
            timedelta(minutes=self._settings.access_token_minutes),
        )
        refresh = await self._jwt.issue(
            user.id,
            "refresh",
            timedelta(days=self._settings.refresh_token_days),
        )
        await self._refresh_tokens.create(
            RefreshToken(
                id=refresh.token_id,
                user_id=user.id,
                token_hash=self._token_hash(refresh.value),
                expires_at=refresh.expires_at,
            )
        )
        return AuthSession(
            user=user,
            access_token=access.value,
            refresh_token=refresh.value,
            access_expires_at=access.expires_at,
            refresh_expires_at=refresh.expires_at,
        )

    @staticmethod
    def _token_hash(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()