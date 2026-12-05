"""Application settings (owner: Abi). Mock mode is the default.

Provider selection is configuration only. Secret values are never stored on
Settings or logged; only their presence is reported via credential_status().
Legacy THUNAI_* names from F02/F03 are still honoured as fallbacks.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache

CREDENTIAL_VARS = (
    "GROQ_API_KEY",
    "GEMINI_API_KEY",
    "OPENROUTER_API_KEY",
    "SARVAM_API_KEY",
    "AZURE_SPEECH_KEY",
    "AZURE_SPEECH_REGION",
    "NEO4J_URI",
    "NEO4J_USERNAME",
    "NEO4J_PASSWORD",
)


def _env(name: str, legacy: str | None = None, default: str = "") -> str:
    value = os.getenv(name)
    if value is None and legacy:
        value = os.getenv(legacy)
    return default if value is None or value.strip() == "" else value.strip()


def _bool(value: str, default: bool) -> bool:
    if value == "":
        return default
    return value.lower() in {"1", "true", "yes", "on"}


def _list(value: str) -> tuple[str, ...]:
    return tuple(p.strip() for p in value.split(",") if p.strip())


@dataclass(frozen=True)
class Settings:
    app_name: str = "Thunai AI"
    version: str = "0.1.0"
    env: str = "development"
    mock_mode: bool = True
    llm_provider: str = "mock"
    llm_model: str = ""
    llm_fallback_providers: tuple[str, ...] = ()
    stt_provider: str = "mock"
    stt_model: str = ""
    tts_provider: str = "mock"
    tts_model: str = ""
    tts_voice: str = ""
    memory_backend: str = "memory"
    graph_memory_enabled: bool = False


def credential_status() -> dict[str, bool]:
    """Presence of each credential variable. Never returns values."""
    return {name: bool(os.getenv(name, "").strip()) for name in CREDENTIAL_VARS}


@lru_cache
def get_settings() -> Settings:
    return Settings(
        env=_env("THUNAI_ENV", default="development"),
        mock_mode=_bool(_env("MOCK_MODE", "THUNAI_MOCK_MODE"), True),
        llm_provider=_env("LLM_PROVIDER", "THUNAI_LLM_PROVIDER", "mock"),
        llm_model=_env("LLM_MODEL"),
        llm_fallback_providers=_list(_env("LLM_FALLBACK_PROVIDERS")),
        stt_provider=_env("STT_PROVIDER", "THUNAI_STT_PROVIDER", "mock"),
        stt_model=_env("STT_MODEL"),
        tts_provider=_env("TTS_PROVIDER", "THUNAI_TTS_PROVIDER", "mock"),
        tts_model=_env("TTS_MODEL"),
        tts_voice=_env("TTS_VOICE"),
        memory_backend=_env("MEMORY_BACKEND", default="memory"),
        graph_memory_enabled=_bool(_env("GRAPH_MEMORY_ENABLED", "THUNAI_NEO4J_ENABLED"), False),
    )
