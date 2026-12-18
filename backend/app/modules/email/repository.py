from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any

from .schemas import EmailRecord


class EmailRepository:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or Path(__file__).resolve().parents[3] / ".data" / "email_history.json"
        self._lock = RLock()
        self._db: Any | None = None
        api_key = os.getenv("RUSHDB_API_KEY")
        engine_url = os.getenv("RUSHDB_ENGINE_URL")
        if api_key or engine_url:
            from rushdb import RushDB

            if api_key:
                self._db = RushDB(api_key)
            else:
                options: dict[str, Any] = {"direct": True, "engine_url": engine_url}
                scope = os.getenv("RUSHDB_SCOPE")
                if scope:
                    options["scope"] = scope
                self._db = RushDB(os.getenv("RUSHDB_ENGINE_TOKEN", "local-token"), **options)

    @property
    def mode(self) -> str:
        return "rushdb" if self._db is not None else "demo"

    def create(self, record: EmailRecord) -> EmailRecord:
        if self._db is None:
            with self._lock:
                items = self._read_local()
                items.insert(0, record.model_dump(mode="json"))
                self.path.parent.mkdir(parents=True, exist_ok=True)
                temporary = self.path.with_suffix(".tmp")
                temporary.write_text(json.dumps(items, indent=2), encoding="utf-8")
                os.replace(temporary, self.path)
            return record

        data = record.model_dump(mode="json")
        data["app_id"] = data.pop("id")
        data["cc"] = json.dumps(data["cc"])
        data["bcc"] = json.dumps(data["bcc"])
        data["recipients"] = json.dumps(data["recipients"])
        data["attachments"] = json.dumps(data["attachments"])
        data["sender"] = str(data["sender"])
        self._db.records.create(label="EMAIL", data=data)
        return record

    def update(self, record: EmailRecord) -> EmailRecord:
        if self._db is None:
            with self._lock:
                items = self._read_local()
                replaced = False
                for index, item in enumerate(items):
                    if str(item.get("id") or item.get("app_id")) == record.id:
                        items[index] = record.model_dump(mode="json")
                        replaced = True
                        break
                if not replaced:
                    items.insert(0, record.model_dump(mode="json"))
                self.path.parent.mkdir(parents=True, exist_ok=True)
                temporary = self.path.with_suffix(".tmp")
                temporary.write_text(json.dumps(items, indent=2), encoding="utf-8")
                os.replace(temporary, self.path)
            return record

        data = record.model_dump(mode="json")
        data["app_id"] = data.pop("id")
        data["cc"] = json.dumps(data["cc"])
        data["bcc"] = json.dumps(data["bcc"])
        data["recipients"] = json.dumps(data["recipients"])
        data["attachments"] = json.dumps(data["attachments"])
        data["sender"] = str(data["sender"])
        try:
            existing = self._db.records.find({"labels": ["EMAIL"], "where": {"app_id": record.id}, "limit": 1})
        except Exception:
            existing = None
        items = getattr(existing, "data", existing) if existing is not None else []
        if items:
            record_id = getattr(items[0], "id", None)
            if record_id is not None:
                self._db.records.update(record_id, data=data)
                return record
        self._db.records.create(label="EMAIL", data=data)
        return record

    def get(self, email_id: str, organization_id: str) -> EmailRecord | None:
        return next((item for item in self.list(organization_id) if item.id == email_id), None)

    def list(self, organization_id: str, status: str | None = None, search: str | None = None, limit: int = 100) -> list[EmailRecord]:
        if self._db is None:
            items = self._read_local()
        else:
            result = self._db.records.find({"labels": ["EMAIL"], "limit": 1000})
            items = [self._properties(item) for item in getattr(result, "data", result)]

        records: list[EmailRecord] = []
        for item in items:
            try:
                normalized = self._normalize(item)
                if normalized.organization_id != organization_id:
                    continue
                if status and normalized.status != status:
                    continue
                haystack = " ".join([normalized.subject, *[str(value) for value in normalized.recipients]]).lower()
                if search and search.lower() not in haystack:
                    continue
                records.append(normalized)
            except Exception:
                continue
        records.sort(key=lambda record: record.created_at, reverse=True)
        return records[:limit]

    def _read_local(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except (json.JSONDecodeError, OSError):
            return []

    @staticmethod
    def _properties(record: Any) -> dict[str, Any]:
        if isinstance(record, dict):
            return dict(record)
        properties = getattr(record, "properties", None)
        if isinstance(properties, dict):
            return dict(properties)
        return {}

    @classmethod
    def _normalize(cls, item: dict[str, Any]) -> EmailRecord:
        payload = dict(item)
        payload["id"] = str(payload.pop("app_id", payload.get("id", "")))
        for key in ("cc", "bcc", "recipients", "attachments"):
            value = payload.get(key, [])
            if isinstance(value, str):
                payload[key] = json.loads(value) if value else []
        payload.setdefault("created_at", datetime.now(timezone.utc).isoformat())
        payload.setdefault("sent_at", None)
        payload.setdefault("failure_reason", None)
        payload.setdefault("cc", [])
        payload.setdefault("bcc", [])
        payload.setdefault("attachments", [])
        return EmailRecord.model_validate(payload)
