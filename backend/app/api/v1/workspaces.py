from fastapi import APIRouter

from ...legacy_main import get_workspace

router = APIRouter(prefix="/workspaces", tags=["workspaces"])
