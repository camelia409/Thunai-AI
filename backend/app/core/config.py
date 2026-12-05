"""Application settings (owner: Abi). Mock mode is the default."""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache


def _bool(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    app_name: str = "Thunai AI"
    version: str = "0.1.0"
    env: str = "development"
    mock_mode: bool = True
    llm_provider: str = "mock"


@lru_cache
def get_settings() -> Settings:
    return Settings(
        env=os.getenv("THUNAI_ENV", "development"),
        mock_mode=_bool(os.getenv("THUNAI_MOCK_MODE"), True),
        llm_provider=os.getenv("THUNAI_LLM_PROVIDER", "mock"),
    )
