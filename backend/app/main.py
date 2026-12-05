"""FastAPI entry point (owner: Abi)."""
from fastapi import FastAPI

from app.core.config import get_settings
from app.modules.conversation.router import router as conversation_router
from app.modules.support.router import router as support_router
from app.modules.voice.router import router as voice_router


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version=settings.version)

    @app.get("/health", tags=["health"])
    def health() -> dict:
        return {
            "status": "ok",
            "service": "thunai-ai",
            "version": settings.version,
            "mock_mode": settings.mock_mode,
        }

    app.include_router(conversation_router)
    app.include_router(voice_router)
    app.include_router(support_router)
    return app


app = create_app()
