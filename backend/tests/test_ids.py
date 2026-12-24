import unittest

from app.core.ids import BRANDCODE_COMPANY_ID, BYTECODE_COMPANY_ID, is_uuid, new_id, stable_id
from app.modules.inbox.conversation_store import ConversationStore, DEMO_CHAT


class IdTests(unittest.TestCase):
    def test_new_ids_are_unique_uuids(self) -> None:
        ids = {new_id() for _ in range(200)}
        self.assertEqual(len(ids), 200)
        self.assertTrue(all(is_uuid(item) for item in ids))

    def test_stable_ids_never_change(self) -> None:
        self.assertEqual(stable_id("company:bytecode-developers"), BYTECODE_COMPANY_ID)
        self.assertEqual(BYTECODE_COMPANY_ID, "af27656e-a4f9-5c0b-9088-18f3214dcfca")
        self.assertNotEqual(BYTECODE_COMPANY_ID, BRANDCODE_COMPANY_ID)

    def test_is_uuid_rejects_old_ids(self) -> None:
        for old in ("conv-8e4bdbc53a6e", "usr-9283766a3f4b", "bytecode-developers", "", "123"):
            self.assertFalse(is_uuid(old))

    def test_new_records_get_uuids(self) -> None:
        store = ConversationStore()
        chat = store.create("A B", "a@b.co", "email", company_id=BYTECODE_COMPANY_ID)
        message = store.add_message(chat.id, "hi").messages[-1]
        self.assertTrue(is_uuid(chat.id) and is_uuid(message.id))
        self.assertTrue(all(is_uuid(item.id) for conversation in store.list() for item in [conversation, *conversation.messages]))
        self.assertTrue(set(DEMO_CHAT.values()) <= {conversation.id for conversation in store.list()})
