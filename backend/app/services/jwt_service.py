from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import uuid4

import anyio
import jwt
from pwdlib import PasswordHash
from pydantic import BaseModel, ValidationError

from app.config import Settings

TokenType = Literal["access", "refresh", "visitor"]


class TokenClaims(BaseModel):
    sub: str
    jti: str
    token_type: TokenType
    iat: int
    exp: int


@dataclass(frozen=True)
class IssuedToken:
    value: str
    token_id: str
    expires_at: datetime


class JWTService:
    def __init__(self, settings: Settings) -> None:
        if settings.jwt_secret_key is None:
            raise RuntimeError("JWT_SECRET_KEY must be configured")
        secret = settings.jwt_secret_key.get_secret_value()
        if len(secret) < 32:
            raise RuntimeError("JWT_SECRET_KEY must contain at least 32 characters")
        self._secret = secret
        self._algorithm = settings.jwt_algorithm
        self._password_hash = PasswordHash.recommended()

    async def hash_password(self, password: str) -> str:
        return await anyio.to_thread.run_sync(self._password_hash.hash, password)

    async def verify_password(self, password: str, password_hash: str) -> bool:
        return await anyio.to_thread.run_sync(
            self._password_hash.verify, password, password_hash
        )

    async def issue(
        self,
        subject: str,
        token_type: TokenType,
        lifetime: timedelta,
    ) -> IssuedToken:
        return await anyio.to_thread.run_sync(
            self._issue_sync, subject, token_type, lifetime
        )

    async def decode(
        self, token: str, expected_type: TokenType
    ) -> TokenClaims | None:
        return await anyio.to_thread.run_sync(
            self._decode_sync, token, expected_type
        )

    def _issue_sync(
        self, subject: str, token_type: TokenType, lifetime: timedelta
    ) -> IssuedToken:
        now = datetime.now(UTC)
        expires_at = now + lifetime
        token_id = str(uuid4())
        payload = {
            "sub": subject,
            "jti": token_id,
            "token_type": token_type,
            "iat": int(now.timestamp()),
            "exp": int(expires_at.timestamp()),
        }
        return IssuedToken(
            value=jwt.encode(payload, self._secret, algorithm=self._algorithm),
            token_id=token_id,
            expires_at=expires_at,
        )

    def _decode_sync(
        self, token: str, expected_type: TokenType
    ) -> TokenClaims | None:
        try:
            payload = jwt.decode(
                token,
                self._secret,
                algorithms=[self._algorithm],
                options={
                    "require": ["sub", "jti", "token_type", "iat", "exp"],
                },
            )
            claims = TokenClaims.model_validate(payload)
        except (jwt.InvalidTokenError, ValidationError):
            return None
        if claims.token_type != expected_type:
            return None
        return claims
