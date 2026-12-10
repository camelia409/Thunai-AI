"""Service interfaces for dependency injection (owner: Abi).

Modules depend on these Protocols only. Concrete (mock or real) implementations
are wired in app/main.py. No module imports another module's internals, and no
module makes HTTP calls to another module in the same process.
"""
from __future__ import annotations

from typing import Protocol

from app.core.contracts.schemas import (
    CallerContext,
    ConsentScope,
    ConsentState,
    ConsentUpdateRequest,
    ConversationRequest,
    ConversationResponse,
    EmotionEvent,
    MemoryRecord,
    OutputAudioFormat,
    ResolvedLanguage,
    SafetyResult,
    StockVoice,
    TranscriptionResponse,
)


class LLMGateway(Protocol):
    """Only path to any LLM provider (core/llm). Handles fallback + mock."""
    def generate(self, *, system: str, messages: list[dict], language: ResolvedLanguage) -> str: ...


class Guardrails(Protocol):
    """core/guardrails. Tamil + code-mixed coverage is P0."""
    def check_input(self, text: str, language: ResolvedLanguage) -> SafetyResult: ...
    def check_output(self, text: str, language: ResolvedLanguage) -> SafetyResult: ...


class MemoryStore(Protocol):
    """core/storage. Every call is scoped by patient_id from CallerContext."""
    def add(self, record: MemoryRecord) -> None: ...
    def search(self, patient_id: str, query: str, k: int = 5) -> list[MemoryRecord]: ...
    def delete_patient(self, patient_id: str) -> int: ...  # raises on failure (A05-D)
    def count_patient(self, patient_id: str) -> int: ...
    def recent(self, patient_id: str, limit: int = 200) -> list[MemoryRecord]: ...  # A07: bounded listing


class ConsentReader(Protocol):
    """Implemented by support; read by anyone needing a sharing decision."""
    def is_granted(self, patient_id: str, scope: ConsentScope) -> bool: ...


class ConsentUpdater(Protocol):
    """Implemented by support (existing PUT /v1/support/consent logic); used by conversation to
    revoke its own memory consent during patient-requested memory deletion (A05-D)."""
    def update_consent(self, caller: CallerContext, req: ConsentUpdateRequest) -> ConsentState: ...


class EmotionEventSink(Protocol):
    """Implemented by support; conversation emits inferred observations here."""
    def record(self, patient_id: str, event: EmotionEvent) -> None: ...


class ConversationService(Protocol):
    """modules/conversation public interface."""
    def reply(self, caller: CallerContext, request: ConversationRequest) -> ConversationResponse: ...


class SpeechToText(Protocol):
    """modules/voice provider interface. Input is a temp file path, deleted by caller."""
    def transcribe(self, audio_path: str, language_hint: str) -> TranscriptionResponse: ...


class TextToSpeech(Protocol):
    """modules/voice provider interface. Stock voices only; no cloning."""
    def synthesize(self, text: str, language: ResolvedLanguage, voice: StockVoice,
                   fmt: OutputAudioFormat) -> bytes: ...
