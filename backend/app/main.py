from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import Settings, get_settings
from app.controllers.auth import router as auth_router
from app.controllers.attachments import router as attachments_router
from app.controllers.conversations import router as conversations_router
from app.controllers.customers import router as customers_router
from app.controllers.health import router as health_router
from app.controllers.integrations import router as integrations_router
from app.controllers.livechat import router as livechat_router
from app.controllers.messages import router as messages_router
from app.controllers.tags import router as tags_router
from app.controllers.websocket import router as websocket_router


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or get_settings()
    is_development = config.app_environment == "development"
    application = FastAPI(
        title=config.app_name,
        docs_url="/docs" if is_development else None,
        redoc_url="/redoc" if is_development else None,
        openapi_url="/openapi.json" if is_development else None,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    application.include_router(health_router, prefix=config.api_prefix)
    application.include_router(integrations_router, prefix=config.api_prefix)
    application.include_router(auth_router, prefix=config.api_prefix)
    application.include_router(attachments_router, prefix=config.api_prefix)
    application.include_router(customers_router, prefix=config.api_prefix)
    application.include_router(conversations_router, prefix=config.api_prefix)
    application.include_router(livechat_router, prefix=config.api_prefix)
    application.include_router(messages_router, prefix=config.api_prefix)
    application.include_router(tags_router, prefix=config.api_prefix)
    application.include_router(websocket_router, prefix=config.api_prefix)
    return application


app = create_app()