from fastapi import APIRouter

from ...legacy_main import receive_meta_webhook, verify_meta_webhook

router = APIRouter(prefix="/webhooks", tags=["webhooks"])
