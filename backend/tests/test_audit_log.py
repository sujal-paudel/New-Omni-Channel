import unittest

from app.entities.audit_log import AuditLog


class AuditLogTests(unittest.TestCase):
    def test_rushdb_audit_payload_contains_only_scalar_fields(self) -> None:
        payload = AuditLog(
            actor_id="user-1",
            action="auth.login",
            resource_type="user",
            resource_id="user-1",
        ).model_dump(mode="json")

        self.assertNotIn("metadata", payload)
        self.assertTrue(
            all(
                value is None or isinstance(value, (str, int, float, bool))
                for value in payload.values()
            )
        )
