from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock

from .models import UserRecord, UserRole


class UserRepository:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or Path(__file__).resolve().parents[3] / ".data" / "users.json"
        self._lock = RLock()

    def list(self) -> list[UserRecord]:
        with self._lock:
            if not self.path.exists():
                return []
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return [UserRecord.model_validate(item) for item in data]

    def get_by_email(self, email: str) -> UserRecord | None:
        return next((user for user in self.list() if user.email.lower() == email.lower()), None)

    def get_by_id(self, user_id: str) -> UserRecord | None:
        return next((user for user in self.list() if user.id == user_id), None)

    def create(self, user_id: str, name: str, email: str, password_hash: str, role: UserRole, company_id: str) -> UserRecord:
        with self._lock:
            users = self.list()
            if any(user.email.lower() == email.lower() for user in users):
                raise ValueError("An account with this email already exists.")
            user = UserRecord(
                id=user_id,
                name=name,
                email=email.lower(),
                password_hash=password_hash,
                role=role,
                company_id=company_id,
                created_at=datetime.now(timezone.utc),
            )
            users.append(user)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps([item.model_dump(mode="json") for item in users], indent=2), encoding="utf-8")
            os.replace(temporary, self.path)
            return user

    def update(self, user_id: str, **changes) -> UserRecord:
        with self._lock:
            users = self.list()
            updated = None
            for index, user in enumerate(users):
                if user.id == user_id:
                    updated = user.model_copy(update=changes)
                    users[index] = updated
                    break
            if updated is None:
                raise KeyError(user_id)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps([item.model_dump(mode="json") for item in users], indent=2), encoding="utf-8")
            os.replace(temporary, self.path)
            return updated

    def delete_by_company(self, company_id: str) -> int:
        """Remove every non-super-admin account belonging to a company."""
        with self._lock:
            users = self.list()
            remaining = [u for u in users if not (u.company_id == company_id and u.role != UserRole.SUPER_ADMIN)]
            if len(remaining) != len(users):
                temporary = self.path.with_suffix(".tmp")
                temporary.write_text(json.dumps([item.model_dump(mode="json") for item in remaining], indent=2), encoding="utf-8")
                os.replace(temporary, self.path)
            return len(users) - len(remaining)

    def delete(self, user_id: str) -> None:
        with self._lock:
            users = self.list()
            remaining = [u for u in users if u.id != user_id]
            if len(remaining) == len(users):
                raise KeyError(user_id)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps([item.model_dump(mode="json") for item in remaining], indent=2), encoding="utf-8")
            os.replace(temporary, self.path)
