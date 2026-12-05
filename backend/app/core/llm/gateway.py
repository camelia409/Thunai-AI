"""Provider-agnostic LLM gateway (owner: Abi). The ONLY path to an LLM.

F05: only the deterministic mock provider is implemented. Live providers
(groq, gemini, ...) are configuration names that raise ProviderUnavailable
until implemented; there is no silent fallback to anything paid.
"""
from __future__ import annotations

import logging
from typing import Protocol

from app.core.contracts.schemas import ResolvedLanguage
from app.core.errors import ApiError

log = logging.getLogger("thunai.llm")


class LLMProvider(Protocol):
    name: str
    is_mock: bool

    def generate(self, *, system: str, messages: list[dict], language: ResolvedLanguage) -> str: ...


class MockLLMProvider:
    """Deterministic, offline. Uses context passed in messages; never calls a network."""
    name = "mock"
    is_mock = True
    OPENERS = {
        ResolvedLanguage.en: "Thank you for telling me. I'm here with you.",
        ResolvedLanguage.ta: "சொன்னதற்கு நன்றி. நான் உங்களுடன் இருக்கிறேன்.",
        ResolvedLanguage.mixed: "Sonnadhukku thanks. Naan ungaloda irukken.",
    }
    EMOTION_LINE = {
        ResolvedLanguage.en: "It sounds like you may be feeling {e}.",
        ResolvedLanguage.ta: "நீங்கள் {e} உணர்வில் இருப்பது போல் தெரிகிறது.",
        ResolvedLanguage.mixed: "Neenga konjam {e}-aa feel panra maadhiri theriyudhu.",
    }
    RECALL_LINE = {
        ResolvedLanguage.en: "Earlier you shared: \"{m}\".",
        ResolvedLanguage.ta: "முன்பு நீங்கள் சொன்னது: \"{m}\".",
        ResolvedLanguage.mixed: "Munnaadi neenga sonnadhu: \"{m}\".",
    }
    QUESTION = {
        ResolvedLanguage.en: "Would you like to talk more about it?",
        ResolvedLanguage.ta: "இதைப் பற்றி இன்னும் பேச விரும்புகிறீர்களா?",
        ResolvedLanguage.mixed: "Idha pathi innum pesalaama?",
    }

    def generate(self, *, system: str, messages: list[dict], language: ResolvedLanguage) -> str:
        ctx = messages[-1].get("context", {})
        parts = [self.OPENERS[language]]
        if ctx.get("emotion") and ctx["emotion"] != "unknown":
            parts.append(self.EMOTION_LINE[language].format(e=ctx["emotion"]))
        if ctx.get("memory"):
            parts.append(self.RECALL_LINE[language].format(m=ctx["memory"][0][:120]))
        parts.append(self.QUESTION[language])
        return " ".join(parts)


class Gateway:
    def __init__(self, providers: list[LLMProvider]):
        if not providers:
            raise ValueError("at least one provider required")
        self.providers = providers

    @property
    def is_mock(self) -> bool:
        return all(p.is_mock for p in self.providers)

    def generate(self, *, system: str, messages: list[dict], language: ResolvedLanguage) -> str:
        for provider in self.providers:
            try:
                return provider.generate(system=system, messages=messages, language=language)
            except Exception as exc:  # noqa: BLE001 - try next configured provider
                log.warning("provider=%s failed type=%s", provider.name, type(exc).__name__)
        raise ApiError("PROVIDER_UNAVAILABLE")


class UnimplementedProvider:
    is_mock = False

    def __init__(self, name: str):
        self.name = name

    def generate(self, **_):
        raise NotImplementedError(f"live provider '{self.name}' not implemented in F05")


def build_gateway(mock_mode: bool, provider: str, fallbacks: tuple[str, ...]) -> Gateway:
    if mock_mode or provider == "mock":
        return Gateway([MockLLMProvider()])
    names = [provider, *fallbacks]
    return Gateway([MockLLMProvider() if n == "mock" else UnimplementedProvider(n) for n in names])
