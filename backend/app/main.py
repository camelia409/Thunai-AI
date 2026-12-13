"""FastAPI entry point and dependency wiring (owner: Abi).

Modules never import each other: main.py builds each service against the
shared interfaces in core/contracts and injects them via app.state.
"""
from fastapi import FastAPI

from app.core import errors
from app.core.auth.local_session import build_router as build_local_session_router, enabled_roles
from app.core.auth.tokens import signing_secret
from app.core.config import get_settings, load_env_file, support_db_path
from app.core.guardrails.prototype import PrototypeGuardrails
from app.core.llm.gateway import build_gateway
from app.core.storage.chroma import build_memory_store, prewarm_async
from app.modules.conversation.router import router as conversation_router
from app.modules.conversation.service import ConversationServiceImpl
from app.modules.notes.repository import NotesRepository
from app.modules.notes.router import build_router as build_notes_router
from app.modules.notes.service import NotesService
from app.modules.support.repository import SupportRepository
from app.modules.support.router import router as support_router
from app.modules.support.service import SupportService
from app.modules.voice.live_providers import build_stt, build_tts
from app.modules.voice.router import router as voice_router
from app.modules.voice.service import VoiceService


def create_app() -> FastAPI:
    if load_env_file():  # root .env; never overrides the shell, never logs values
        get_settings.cache_clear()
    settings = get_settings()
    signing_secret()  # fail fast on an insecure secret outside demo environments
    app = FastAPI(title=settings.app_name, version=settings.version)
    errors.install(app)

    support = SupportService(SupportRepository(support_db_path()))
    gateway = build_gateway(settings.mock_mode, settings.llm_provider, settings.llm_fallback_providers,
                            settings)
    app.state.support_service = support
    app.state.voice_service = VoiceService(stt=build_stt(settings), tts=build_tts(settings))  # J02-v2 factories
    memory_store = build_memory_store(settings)
    app.state.memory_prewarm = prewarm_async(memory_store, settings.memory_prewarm)  # A07: non-blocking
    app.state.conversation_service = ConversationServiceImpl(
        gateway=gateway, guardrails=PrototypeGuardrails(), memory=memory_store,
        emotion_sink=support,  # EmotionEventSink implemented by support
        consent=support)  # ConsentReader: gates memory retrieval + persistence

    @app.get("/health", tags=["health"])
    def health() -> dict:
        return {"status": "ok", "service": "thunai-ai", "version": settings.version,
                "mock_mode": settings.mock_mode}

    local_roles = enabled_roles()  # off unless the launcher enabled it in a demo environment
    if local_roles:
        app.include_router(build_local_session_router(local_roles))
    app.include_router(conversation_router)
    app.include_router(voice_router)
    app.include_router(support_router)
    app.include_router(build_notes_router(NotesService(NotesRepository(support_db_path()))))
    return app


app = create_app()
