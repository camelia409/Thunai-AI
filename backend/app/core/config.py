"""Application settings (owner: Abi). Mock mode is the default.

Provider selection is configuration only. Secret values are never stored on
Settings or logged; only their presence is reported via credential_status().
Legacy THUNAI_* names from F02/F03 are still honoured as fallbacks.
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

log = logging.getLogger("thunai.config")
ROOT = Path(__file__).resolve().parents[3]  # repository root (holds .env, data/)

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
    llm_provider_en: str = "groq"        # preferred live provider for English
    llm_provider_ta: str = "gemini"      # preferred live provider for Tamil and code-mixed
    groq_model: str = "qwen/qwen3.8-27b"
    gemini_model: str = "gemini-2.5-flash"
    llm_timeout_s: float = 20.0          # per-provider read timeout (connect: 5 s)
    llm_deadline_s: float = 25.0         # TOTAL per-turn LLM budget across all providers
    stt_provider: str = "mock"
    stt_model: str = ""
    tts_provider: str = "mock"
    tts_model: str = ""
    tts_voice: str = ""
    memory_backend: str = "memory"       # memory (offline mock) | chroma (A04 persistent)
    chroma_dir: str = "data/chroma"
    ollama_base_url: str = "http://127.0.0.1:11434"
    embed_model: str = "nomic-embed-text"
    memory_prewarm: bool = True          # A07: load the embedding model in the background (chroma only)
    ollama_keep_alive: str = "30m"       # A07: keep the embedding model loaded between turns
    memory_max_distance: float = 0.33    # cosine distance cut-off (A04 calibration: related <=0.29, unrelated >=0.34)
    graph_memory_enabled: bool = False


def load_env_file(path: Path | None = None) -> int:
    """Load KEY=VALUE lines from the root .env into os.environ.

    Never overrides a variable already set in the shell. Values are never
    logged or returned. Disabled with THUNAI_DOTENV=0 (the test suite does this
    so local credentials and databases never leak into tests). Returns the
    number of variables set.
    """
    if os.getenv("THUNAI_DOTENV", "1").strip().lower() in {"0", "false", "no", "off"}:
        return 0
    path = path or ROOT / ".env"
    if not path.is_file():
        return 0
    count = 0
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.removeprefix("export ").partition("=")
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        elif " #" in value:
            value = value.split(" #", 1)[0].rstrip()
        if key and key not in os.environ:
            os.environ[key] = value
            count += 1
    log.info("loaded %d variable(s) from .env (values not logged)", count)
    return count


def support_db_path() -> str:
    """Support SQLite location. Canonical: THUNAI_SQLITE_PATH; legacy alias:
    THUNAI_SUPPORT_DB (R02). Unset/empty -> ':memory:' (non-persistent).
    Relative paths resolve against the repository root, not the CWD.
    Read uncached so each create_app() sees the current environment."""
    canonical, legacy = _env("THUNAI_SQLITE_PATH"), _env("THUNAI_SUPPORT_DB")
    if canonical and legacy and canonical != legacy:
        log.warning("THUNAI_SQLITE_PATH and THUNAI_SUPPORT_DB differ; using THUNAI_SQLITE_PATH")
    path = canonical or legacy
    if not path or path == ":memory:":
        return ":memory:"
    p = Path(path).expanduser()
    return str(p if p.is_absolute() else ROOT / p)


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
        llm_provider_en=_env("LLM_PROVIDER_EN", default="groq"),
        llm_provider_ta=_env("LLM_PROVIDER_TA", default="gemini"),
        groq_model=_env("GROQ_MODEL", default="qwen/qwen3.8-27b"),
        gemini_model=_env("GEMINI_MODEL", default="gemini-2.5-flash"),
        llm_timeout_s=float(_env("LLM_TIMEOUT_SECONDS", default="20")),
        llm_deadline_s=float(_env("LLM_DEADLINE_SECONDS", default="25")),
        stt_provider=_env("STT_PROVIDER", "THUNAI_STT_PROVIDER", "mock"),
        stt_model=_env("STT_MODEL"),
        tts_provider=_env("TTS_PROVIDER", "THUNAI_TTS_PROVIDER", "mock"),
        tts_model=_env("TTS_MODEL"),
        tts_voice=_env("TTS_VOICE"),
        memory_backend=_env("MEMORY_BACKEND", default="memory"),
        chroma_dir=_env("THUNAI_CHROMA_DIR", default="data/chroma"),
        ollama_base_url=_env("OLLAMA_BASE_URL", default="http://127.0.0.1:11434"),
        embed_model=_env("EMBED_MODEL", default="nomic-embed-text"),
        memory_max_distance=float(_env("MEMORY_MAX_DISTANCE", default="0.33")),
        memory_prewarm=_bool(_env("MEMORY_PREWARM"), True),
        ollama_keep_alive=_env("OLLAMA_KEEP_ALIVE", default="30m"),
        graph_memory_enabled=_bool(_env("GRAPH_MEMORY_ENABLED", "THUNAI_NEO4J_ENABLED"), False),
    )
