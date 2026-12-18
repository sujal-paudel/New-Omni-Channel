from fastapi import APIRouter

from ...legacy_main import dashboard_report

router = APIRouter(prefix="/analytics", tags=["analytics"])
