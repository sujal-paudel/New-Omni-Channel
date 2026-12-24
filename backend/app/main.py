from __future__ import annotations

import asyncio
import sys
import types
from contextlib import asynccontextmanager

from . import legacy_main
from .legacy_main import *  # Backward-compatible imports for existing tests and clients
from .legacy_main import (
    _generate_ai_reply,
    _oauth_redirect,
    _validate_oauth_state,
    app,
)


class _CompatibilityModule(types.ModuleType):
    def __setattr__(self, name, value):
        super().__setattr__(name, value)
        if hasattr(legacy_main, name):
            setattr(legacy_main, name, value)


sys.modules[__name__].__class__ = _CompatibilityModule

from .api.v1.auth import router as auth_router
from .api.v1.users import router as users_router
from .api.v1.teams import router as teams_router
from .api.v1.email import router as email_router
from .api.v1.mail import router as mail_router

_inner_lifespan = app.router.lifespan_context


@asynccontextmanager
async def _lifespan(application):
    from .workers import mail_worker

    # Fail at startup, not on the first login, when production has no signing secret.
    from .dependencies import get_auth_service

    get_auth_service()._secret()
    async with _inner_lifespan(application):
        task = asyncio.create_task(
            mail_worker.run_forever(lambda: [company.id for company in legacy_main.companies.list()], legacy_main.feature_store)
        )
        try:
            yield
        finally:
            task.cancel()


app.router.lifespan_context = _lifespan

app.include_router(auth_router, prefix="/api")
app.include_router(users_router, prefix="/api")
app.include_router(teams_router, prefix="/api")
app.include_router(email_router, prefix="/api")
app.include_router(mail_router, prefix="/api")

__all__ = [
    "app",
]
