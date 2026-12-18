from fastapi import APIRouter

from ...legacy_main import create_conversation, list_conversations, send_message

router = APIRouter(prefix="/conversations", tags=["conversations"])
