"""Shared Pydantic schemas mirroring contracts/openapi.yaml (owner: Abi).

Any change here must be matched in openapi.yaml; tests/integration/test_contracts.py
checks enums and validates every fixture against both.
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Id = Annotated[str, Field(pattern=r"^[a-z]{3}_[A-Za-z0-9_]{4,40}$")]

# Audio handling limits (see docs/SYSTEM_ARCHITECTURE.md).
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_TRANSCRIBE_MS = 60_000
MAX_LEGACY_MS = 300_000
TTS_AUDIO_TTL_SECONDS = 300


class Language(str, Enum):
    ta = "ta"
    en = "en"
    mixed = "mixed"
    auto = "auto"


class ResolvedLanguage(str, Enum):
    ta = "ta"
    en = "en"
    mixed = "mixed"


class Emotion(str, Enum):
    """Controlled vocabulary. An observation, never a diagnosis."""
    calm = "calm"
    happy = "happy"
    hopeful = "hopeful"
    grateful = "grateful"
    sad = "sad"
    anxious = "anxious"
    fearful = "fearful"
    angry = "angry"
    lonely = "lonely"
    tired = "tired"
    overwhelmed = "overwhelmed"
    unknown = "unknown"


class EmotionSource(str, Enum):
    self_report = "self_report"
    conversation_inference = "conversation_inference"


class Role(str, Enum):
    patient = "patient"
    caregiver = "caregiver"
    trusted_contact = "trusted_contact"


class ConsentScope(str, Enum):
    mood_sharing = "mood_sharing"
    conversation_summary_sharing = "conversation_summary_sharing"  # P1
    memory = "memory"  # A02: patient opt-in for conversation memory recall + storage


class InputAudioFormat(str, Enum):
    wav = "wav"
    webm = "webm"
    ogg = "ogg"
    m4a = "m4a"
    mp3 = "mp3"


class OutputAudioFormat(str, Enum):
    mp3 = "mp3"
    wav = "wav"


class StockVoice(str, Enum):
    stock_female = "stock_female"
    stock_male = "stock_male"


class LegacyStatus(str, Enum):
    draft = "draft"
    sealed = "sealed"
    revoked = "revoked"
    released_simulated = "released_simulated"
    deleted = "deleted"


class ErrorCode(str, Enum):
    VALIDATION_ERROR = "VALIDATION_ERROR"
    UNAUTHENTICATED = "UNAUTHENTICATED"
    FORBIDDEN = "FORBIDDEN"
    CONSENT_REQUIRED = "CONSENT_REQUIRED"
    NOT_FOUND = "NOT_FOUND"
    INVALID_STATE = "INVALID_STATE"
    PAYLOAD_TOO_LARGE = "PAYLOAD_TOO_LARGE"
    UNSUPPORTED_MEDIA_TYPE = "UNSUPPORTED_MEDIA_TYPE"
    RATE_LIMITED = "RATE_LIMITED"
    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"
    STORAGE_UNAVAILABLE = "STORAGE_UNAVAILABLE"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ErrorResponse(Contract):
    code: ErrorCode
    message: str = Field(max_length=200)
    request_id: Id


class CallerContext(Contract):
    """Built by core/auth from verified token claims. Never from client input."""
    user_id: Id
    role: Role
    patient_id: Id


class EmotionObservation(Contract):
    label: Emotion
    confidence: float = Field(ge=0, le=1)
    source: EmotionSource


class SafetyResult(Contract):
    flagged: bool
    category: Literal["none", "clinical_advice", "self_harm", "abuse", "other"]
    action: Literal["none", "safe_fallback", "crisis_support"]


class ConversationRequest(Contract):
    text: str = Field(min_length=1, max_length=2000)
    language: Language = Language.auto
    input_mode: Literal["text", "voice"] = "text"
    session_id: Id | None = None


class NoteDraft(Contract):
    """Unsaved, editable doctor-notes suggestion. The patient's own words; saved only by an explicit Save
    through /v1/support/appointment-notes."""
    text: str = Field(min_length=1, max_length=1000)
    timing: str | None = Field(default=None, max_length=120)  # never inferred: left for the patient
    source_turn_id: Id
    requires_explicit_save: Literal[True] = True


class ConversationResponse(Contract):
    session_id: Id
    turn_id: Id
    reply_text: str = Field(min_length=1, max_length=2000)
    language: ResolvedLanguage
    emotion: EmotionObservation
    safety: SafetyResult
    memory_used: bool
    mock: bool
    created_at: datetime
    suggested_note: NoteDraft | None = None  # optional; absent/null on flagged or non-care turns


class TranscriptionResponse(Contract):
    transcript: str = Field(max_length=2000)
    language: ResolvedLanguage
    confidence: float = Field(ge=0, le=1)
    duration_ms: int = Field(ge=0, le=MAX_TRANSCRIBE_MS)
    mock: bool


class SpeechRequest(Contract):
    text: str = Field(min_length=1, max_length=1000)
    language: ResolvedLanguage
    voice: StockVoice = StockVoice.stock_female
    format: OutputAudioFormat = OutputAudioFormat.mp3


class SpeechResponse(Contract):
    audio_id: Id
    audio_url: str = Field(pattern=r"^/v1/voice/audio/[a-z]{3}_[A-Za-z0-9_]{4,40}$")
    format: OutputAudioFormat
    duration_ms: int = Field(ge=0)
    expires_at: datetime
    mock: bool


class EmotionEvent(Contract):
    id: Id
    label: Emotion
    intensity: int = Field(ge=1, le=5)
    source: EmotionSource
    note: str | None = Field(max_length=500)
    observed_at: datetime
    created_at: datetime


class MoodCreateRequest(Contract):
    label: Emotion
    intensity: int = Field(ge=1, le=5)
    note: str | None = Field(default=None, max_length=500)
    observed_at: datetime | None = None


class MoodListResponse(Contract):
    items: list[EmotionEvent] = Field(max_length=200)
    count: int = Field(ge=0)


class ConsentState(Contract):
    scope: ConsentScope
    granted: bool
    grantee_role: Literal["caregiver"]
    version: int = Field(ge=1)
    updated_at: datetime


class ConsentListResponse(Contract):
    items: list[ConsentState]


class ConsentUpdateRequest(Contract):
    scope: ConsentScope
    granted: bool


MEMORY_DELETE_CONFIRMATION = "delete-my-memories"


class MemoryDeletionResponse(Contract):
    """DELETE /v1/conversation/memory (A05-D). Returned only after deletion is verified."""
    deleted_count: int = Field(ge=0)
    remaining_count: Literal[0]
    memory_consent_granted: Literal[False]
    completed_at: datetime


class MemoryRecord(Contract):
    """Internal only (core/storage); always patient-scoped."""
    id: Id
    patient_id: Id
    kind: Literal["fact", "preference", "event", "emotion_summary"]
    text: str = Field(min_length=1, max_length=1000)
    language: ResolvedLanguage
    source_turn_id: str | None
    created_at: datetime
    expires_at: datetime | None


class LegacyMessage(Contract):
    id: Id
    title: str = Field(min_length=1, max_length=120)
    language: ResolvedLanguage
    status: LegacyStatus
    trusted_contact_id: str | None
    release_condition: Literal["trusted_contact_confirmation"]
    audio_format: InputAudioFormat
    duration_ms: int = Field(ge=1, le=MAX_LEGACY_MS)
    created_at: datetime
    updated_at: datetime
    sealed_at: datetime | None


class LegacyListResponse(Contract):
    items: list[LegacyMessage]


class LegacyUpdateRequest(Contract):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    trusted_contact_id: Id | None = None
    action: Literal["seal", "revoke"] | None = None


class LegacyConfirmRequest(Contract):
    attestation: Literal[True]
    simulation: Literal[True]
    note: str | None = Field(default=None, max_length=300)


class DeliverySimulationEvent(Contract):
    id: Id
    legacy_id: Id
    event_type: Literal["confirmation_received", "release_simulated", "release_blocked"]
    simulated: Literal[True]
    reason: str | None = Field(max_length=200)
    occurred_at: datetime


class LegacyConfirmResponse(Contract):
    legacy_id: Id
    status: LegacyStatus
    events: list[DeliverySimulationEvent] = Field(min_length=1)
