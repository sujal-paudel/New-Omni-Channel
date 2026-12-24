from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import dependencies, legacy_main
from app.main import app
from app.modules.auth.models import UserRecord, UserRole
from app.modules.inbox.conversation_store import DEMO_CHAT
from app.core.ids import BYTECODE_COMPANY_ID, BRANDCODE_COMPANY_ID


def make_user(role: UserRole, company_id: str = BYTECODE_COMPANY_ID) -> UserRecord:
    return UserRecord(
        id="test-user",
        name="Test User",
        email="test@example.com",
        password_hash="unused",
        role=role,
        company_id=company_id,
        created_at=datetime.now(timezone.utc),
    )


class RoleBasedAccessTests(unittest.TestCase):
    def setUp(self) -> None:
        self.previous_overrides = app.dependency_overrides.copy()
        self.client = TestClient(app)

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self.previous_overrides)

    def test_merchant_admin_can_view_only_their_company_and_workspace(self) -> None:
        app.dependency_overrides[legacy_main._authenticated_user] = lambda: make_user(UserRole.MANAGER)

        companies_response = self.client.get("/api/companies")
        workspace_response = self.client.get("/api/workspace")

        self.assertEqual(companies_response.status_code, 200)
        self.assertEqual([company["id"] for company in companies_response.json()], [BYTECODE_COMPANY_ID])
        self.assertEqual(workspace_response.status_code, 200)

    def test_merchant_admin_cannot_add_companies_or_grant_features(self) -> None:
        app.dependency_overrides[legacy_main._authenticated_user] = lambda: make_user(UserRole.MANAGER)

        create_response = self.client.post(
            "/api/companies",
            json={
                "name": "New Merchant",
                "website": "https://merchant.example",
                "logo_url": "https://merchant.example/logo.png",
            },
        )
        permission_response = self.client.put(
            f"/api/features/{BYTECODE_COMPANY_ID}/permissions",
            json={"ai_auto_reply_allowed": True},
        )

        self.assertEqual(create_response.status_code, 403)
        self.assertEqual(permission_response.status_code, 403)

    def test_merchant_admin_cannot_read_another_company_integrations(self) -> None:
        app.dependency_overrides[legacy_main._authenticated_user] = lambda: make_user(UserRole.MANAGER)

        response = self.client.get(f"/api/integrations/status?company_id={BRANDCODE_COMPANY_ID}")

        self.assertEqual(response.status_code, 403)

    def test_company_configuration_requires_authentication(self) -> None:
        response = self.client.get("/api/companies")

        self.assertEqual(response.status_code, 401)

    def test_merchant_admin_cannot_create_another_manager(self) -> None:
        app.dependency_overrides[dependencies.get_current_user] = lambda: make_user(UserRole.MANAGER)

        response = self.client.post(
            "/api/users",
            json={
                "name": "New Manager",
                "email": "new-manager@example.com",
                "password": "password123",
                "role": "manager",
            },
        )

        self.assertEqual(response.status_code, 403)

    def test_operator_cannot_manage_team_members(self) -> None:
        app.dependency_overrides[dependencies.get_current_user] = lambda: make_user(UserRole.OPERATOR)

        response = self.client.get("/api/teams/members")

        self.assertEqual(response.status_code, 403)


class MerchantFeatureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.previous_overrides = app.dependency_overrides.copy()
        self.directory = tempfile.TemporaryDirectory()
        features = legacy_main.FeatureStore(Path(self.directory.name) / "features.json")
        self.feature_patch = patch.object(legacy_main, "feature_store", features)
        self.feature_patch.start()
        self.client = TestClient(app)

    def tearDown(self) -> None:
        self.feature_patch.stop()
        self.directory.cleanup()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self.previous_overrides)

    def sign_in(self, role: UserRole, company_id: str = BYTECODE_COMPANY_ID) -> None:
        app.dependency_overrides[legacy_main._authenticated_user] = lambda: make_user(role, company_id)

    def allow(self, company_id: str, **flags: bool) -> None:
        self.sign_in(UserRole.SUPER_ADMIN)
        response = self.client.put(f"/api/features/{company_id}/permissions", json=flags)
        self.assertEqual(response.status_code, 200)

    def enable(self, company_id: str, **flags: bool) -> int:
        self.sign_in(UserRole.MANAGER, company_id)
        return self.client.put(f"/api/features/{company_id}", json=flags).status_code

    def inbox_companies(self) -> set[str]:
        response = self.client.get("/api/conversations")
        self.assertEqual(response.status_code, 200)
        return {item["company_id"] for item in response.json()}

    def test_merchant_admin_can_enable_only_allowed_features(self) -> None:
        self.assertEqual(self.enable(BYTECODE_COMPANY_ID, ai_auto_reply_enabled=True), 403)

        self.allow(BYTECODE_COMPANY_ID, ai_auto_reply_allowed=True)

        self.assertEqual(self.enable(BYTECODE_COMPANY_ID, ai_auto_reply_enabled=True), 200)
        self.assertEqual(self.enable(BYTECODE_COMPANY_ID, shared_inbox_enabled=True), 403)
        self.assertEqual(self.enable(BYTECODE_COMPANY_ID, ai_auto_reply_enabled=False), 200)

    def test_operators_and_other_merchants_cannot_change_features(self) -> None:
        self.allow(BYTECODE_COMPANY_ID, ai_auto_reply_allowed=True)

        self.sign_in(UserRole.OPERATOR)
        operator = self.client.put(
            f"/api/features/{BYTECODE_COMPANY_ID}", json={"ai_auto_reply_enabled": True}
        )
        self.sign_in(UserRole.MANAGER, BRANDCODE_COMPANY_ID)
        outsider = self.client.put(
            f"/api/features/{BYTECODE_COMPANY_ID}", json={"ai_auto_reply_enabled": True}
        )

        self.assertEqual(operator.status_code, 403)
        self.assertEqual(outsider.status_code, 403)

    def test_inboxes_are_shared_only_when_both_merchants_opt_in(self) -> None:
        self.allow(BYTECODE_COMPANY_ID, shared_inbox_allowed=True)
        self.allow(BRANDCODE_COMPANY_ID, shared_inbox_allowed=True)
        self.assertEqual(self.enable(BYTECODE_COMPANY_ID, shared_inbox_enabled=True), 200)
        self.assertEqual(self.inbox_companies(), {BYTECODE_COMPANY_ID})
        self.sign_in(UserRole.OPERATOR, BRANDCODE_COMPANY_ID)
        self.assertEqual(self.inbox_companies(), {BRANDCODE_COMPANY_ID})

        self.assertEqual(self.enable(BRANDCODE_COMPANY_ID, shared_inbox_enabled=True), 200)
        self.assertEqual(self.inbox_companies(), {BYTECODE_COMPANY_ID, BRANDCODE_COMPANY_ID})

        self.allow(BYTECODE_COMPANY_ID, shared_inbox_allowed=False)
        self.sign_in(UserRole.MANAGER, BRANDCODE_COMPANY_ID)
        self.assertEqual(self.inbox_companies(), {BRANDCODE_COMPANY_ID})

    def test_hidden_conversations_cannot_be_read_or_answered(self) -> None:
        self.sign_in(UserRole.MANAGER, BYTECODE_COMPANY_ID)

        filtered = self.client.get(f"/api/conversations?company_id={BRANDCODE_COMPANY_ID}")
        reply = self.client.post(f"/api/conversations/{DEMO_CHAT[4]}/messages", json={"text": "Hello"})
        draft = self.client.post(f"/api/conversations/{DEMO_CHAT[4]}/ai-reply")

        self.assertEqual(filtered.status_code, 403)
        self.assertEqual(reply.status_code, 404)
        self.assertEqual(draft.status_code, 404)

    def test_inbox_requires_authentication(self) -> None:
        self.assertEqual(self.client.get("/api/conversations").status_code, 401)
        self.assertEqual(self.client.get("/api/dashboard").status_code, 401)
