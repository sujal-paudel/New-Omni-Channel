from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.main import app
from app.modules.auth.models import UserRole
from app.modules.auth.repository import UserRepository
from app.modules.auth.schemas import LoginInput
from app.modules.auth.service import AuthService
from app.core.ids import BYTECODE_COMPANY_ID


class AuthServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.repository = UserRepository(Path(self.directory.name) / "users.json")
        self.service = AuthService(self.repository)

    def tearDown(self) -> None:
        self.directory.cleanup()

    def add_user(self) -> None:
        self.repository.create(
            user_id="usr-test",
            name="Test User",
            email="user@example.com",
            password_hash=self.service._password_hash("password123"),
            role=UserRole.OPERATOR,
            company_id=BYTECODE_COMPANY_ID,
        )

    def test_login_and_verify_session(self) -> None:
        self.add_user()

        user, token = self.service.login(LoginInput(email="USER@example.com", password="password123"))

        self.assertEqual(user.id, "usr-test")
        self.assertEqual(self.service.verify_token(token).email, "user@example.com")

    def test_invalid_password_is_rejected(self) -> None:
        self.add_user()
        with self.assertRaises(HTTPException) as raised:
            self.service.login(LoginInput(email="user@example.com", password="wrong-password"))
        self.assertEqual(raised.exception.status_code, 401)

    def test_nobody_can_sign_themselves_up(self) -> None:
        response = TestClient(app).post(
            "/api/auth/register",
            json={"name": "Stranger", "email": "stranger@example.com", "password": "password123"},
        )

        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
