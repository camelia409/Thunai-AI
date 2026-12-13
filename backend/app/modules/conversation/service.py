"""Conversation service (owner: Abi). Depends only on core interfaces."""
from __future__ import annotations

import threading

import logging

from app.core.contracts.interfaces import ConsentReader, EmotionEventSink, Guardrails, LLMGateway, MemoryStore
from app.core.contracts.schemas import (
    CallerContext, ConsentScope, ConsentUpdateRequest, ConversationRequest, ConversationResponse, EmotionEvent,
    EmotionObservation, MemoryDeletionResponse, MemoryRecord, NoteDraft,
)
from app.core.errors import ApiError
from app.core.ids import new_id, utcnow
from app.modules.conversation.graph import build_graph
from app.modules.conversation.memory_policy import select_memories
from app.modules.conversation.note_draft import suggest_note_text
from app.modules.conversation.session_context import SessionContext

log = logging.getLogger("thunai.conversation")


class ConversationServiceImpl:
    def __init__(self, gateway: LLMGateway, guardrails: Guardrails, memory: MemoryStore,
                 emotion_sink: EmotionEventSink, consent: ConsentReader | None = None):
        self.gateway, self.memory, self.sink, self.consent = gateway, memory, emotion_sink, consent
        self._sessions: dict[str, str] = {}  # session_id -> patient_id
        self._turns: list[dict] = []
        self._lock = threading.Lock()
        self._memory_locks: dict[str, threading.Lock] = {}  # per patient: memory writes vs deletion
        self.context = SessionContext()  # bounded, in-process, per (patient, session) recent exchanges
        self.graph = build_graph(gateway, guardrails, memory, self._persist, self.memory_allowed)
        self.last_trace: list[str] = []

    def memory_allowed(self, patient_id: str) -> bool:
        """Memory consent (fail closed): no reader, absent or revoked -> no recall, no storage."""
        try:
            return self.consent is not None and self.consent.is_granted(patient_id, ConsentScope.memory)
        except Exception:  # noqa: BLE001 - consent unreadable means not granted
            return False

    def _persist(self, s) -> None:
        """Store turn; write memory and emotion only for unflagged turns."""
        now = utcnow()
        with self._lock:
            self._turns.append({"turn_id": s["turn_id"], "session_id": s["session_id"],
                                "patient_id": s["patient_id"], "language": s["language"].value,
                                "safety": s["safety"].category, "created_at": now})
        if s["safety"].flagged:
            return
        facts = select_memories(s["text"])  # A04: only personal facts, never the raw transcript
        if facts:
            # A05-D: consent check + write are atomic with respect to deletion. A turn that was in flight
            # when the patient deleted their memories re-checks consent here, sees it revoked, writes nothing.
            with self._memory_lock(s["patient_id"]):
                if self.memory_allowed(s["patient_id"]):  # consent re-checked before embedding/write
                    for fact in facts:
                        self.memory.add(MemoryRecord(id=new_id("mem"), patient_id=s["patient_id"], kind="fact",
                                                     text=fact[:1000], language=s["language"],
                                                     source_turn_id=s["turn_id"], created_at=now,
                                                     expires_at=None))
        if s["emotion"] != "unknown":
            self.sink.record(s["patient_id"], EmotionEvent(
                id=new_id("emo"), label=s["emotion"], intensity=max(1, min(5, round(s["confidence"] * 5))),
                source="conversation_inference", note=None, observed_at=now, created_at=now))

    def _memory_lock(self, patient_id: str) -> threading.Lock:
        with self._lock:
            return self._memory_locks.setdefault(patient_id, threading.Lock())

    def delete_memories(self, caller: CallerContext) -> MemoryDeletionResponse:
        """A05-D patient-controlled deletion of the caller's OWN semantic memories.
        Order: revoke memory consent (blocks new writes) -> delete -> verify zero remain.
        Any failure raises STORAGE_UNAVAILABLE; success is reported only after verification.
        Consent stays revoked even if deletion fails (fail closed)."""
        patient_id = caller.patient_id  # from the verified token only
        if not hasattr(self.consent, "update_consent"):
            raise ApiError("STORAGE_UNAVAILABLE")
        with self._memory_lock(patient_id):
            try:
                state = self.consent.update_consent(caller, ConsentUpdateRequest(scope=ConsentScope.memory,
                                                                                 granted=False))
                if state.granted:
                    raise RuntimeError("memory consent still granted")
                self.context.reset(patient_id)  # retained session turns must not resurface deleted facts
                deleted = self.memory.delete_patient(patient_id)
                remaining = self.memory.count_patient(patient_id)
            except ApiError:
                raise
            except Exception as exc:  # noqa: BLE001 - never report a deletion that did not happen
                log.warning("memory deletion failed type=%s", type(exc).__name__)
                raise ApiError("STORAGE_UNAVAILABLE") from None
            if remaining != 0 or self.memory_allowed(patient_id):
                log.warning("memory deletion verification failed")
                raise ApiError("STORAGE_UNAVAILABLE")
        log.info("memory deletion completed count=%d", deleted)
        return MemoryDeletionResponse(deleted_count=deleted, remaining_count=0, memory_consent_granted=False,
                                      completed_at=utcnow())

    def reply(self, caller: CallerContext, request: ConversationRequest) -> ConversationResponse:
        with self._lock:
            if request.session_id:
                if self._sessions.get(request.session_id) != caller.patient_id:
                    raise ApiError("NOT_FOUND")
                session_id = request.session_id
            else:
                session_id = new_id("ses")
                self._sessions[session_id] = caller.patient_id
                self.context.reset(caller.patient_id, keep_session=session_id)  # a new session starts clean
        epoch = self.context.epoch(caller.patient_id)
        recent = self.context.recent(caller.patient_id, session_id)
        turn_id = new_id("trn")
        state = self.graph.invoke({"patient_id": caller.patient_id, "text": request.text,
                                   "language_hint": request.language.value, "session_id": session_id,
                                   "input_mode": request.input_mode, "recent": recent,
                                   "turn_id": turn_id, "trace": []})
        self.last_trace = state["trace"]
        if not state["safety"].flagged:  # only completed, unblocked exchanges with the final safe reply
            self.context.add(caller.patient_id, session_id, request.text, state["reply"], epoch)
        return ConversationResponse(
            session_id=session_id, turn_id=turn_id, reply_text=state["reply"], language=state["language"],
            emotion=EmotionObservation(label=state["emotion"], confidence=state["confidence"],
                                       source="conversation_inference"),
            safety=state["safety"], memory_used=bool(state.get("memories")),
            mock=getattr(self.gateway, "is_mock", True), created_at=utcnow(),
            suggested_note=self._note_draft(request.text, state, turn_id))

    @staticmethod
    def _note_draft(text: str, state, turn_id: str) -> NoteDraft | None:
        """Offered only after both guards passed (state["safety"] reflects input AND output guard)."""
        draft = suggest_note_text(text, flagged=state["safety"].flagged, emotion=state.get("emotion", "unknown"),
                                  intent=state.get("intent"))
        return NoteDraft(text=draft, source_turn_id=turn_id) if draft else None
