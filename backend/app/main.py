from __future__ import annotations

import sys
import types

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

app.include_router(auth_router, prefix="/api")
app.include_router(users_router, prefix="/api")
app.include_router(teams_router, prefix="/api")
app.include_router(email_router, prefix="/api")
app.include_router(mail_router, prefix="/api")

__all__ = [
    "app",
]
