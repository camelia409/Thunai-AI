"""Support service (owner: Rishi): mood, consent, legacy (prototype).

Implements the shared ConsentReader and EmotionEventSink interfaces.
Legacy release changes local SQLite state and writes simulation events only.
"""
from __future__ import annotations

from datetime import datetime

from app.core.auth.demo_users import TRUSTED_CONTACTS
from app.core.auth.tokens import release_simulation_allowed
from app.core.contracts.schemas import (
    MAX_LEGACY_MS, CallerContext, ConsentScope, ConsentState, ConsentUpdateRequest, DeliverySimulationEvent,
    EmotionEvent, LegacyConfirmRequest, LegacyConfirmResponse, LegacyMessage, LegacyUpdateRequest,
    MoodCreateRequest, Role,
)
from app.core.errors import ApiError
from app.core.ids import new_id, utcnow
from app.modules.support.repository import SupportRepository

LEGACY_TRIGGER = "trusted_contact_confirmation"
RELEASE_BLOCK_REASON = "Simulation requires patient approval and a check-in after that approval."
ENV_BLOCK_REASON = "Release simulation is disabled outside local demo environments."  # I06
LEGACY_METADATA = "id, title, language, status, trusted_contact_id, audio_format, duration_ms, created_at, updated_at, sealed_at"


def _iso(dt: datetime) -> str:
    return dt.isoformat().replace("+00:00", "Z")


class SupportService:
    def __init__(self, repo: SupportRepository):
        self.repo = repo

    # ---- EmotionEventSink ----
    def record(self, patient_id: str, event: EmotionEvent) -> None:
        self.repo.execute("insert into emotion_observations values (?,?,?,?,?,?,?,?)",
                          (event.id, patient_id, event.label.value, event.intensity, event.source.value,
                           event.note, _iso(event.observed_at), _iso(event.created_at)))

    # ---- ConsentReader ----
    def is_granted(self, patient_id: str, scope: ConsentScope) -> bool:
        return self._consent(patient_id, scope).granted

    def _consent(self, patient_id: str, scope: ConsentScope) -> ConsentState:
        rows = self.repo.query("select * from consent_records where patient_id=? and scope=? "
                               "order by version desc, rowid desc limit 1", (patient_id, scope.value))
        if not rows:  # default: NOT granted, version 1
            return ConsentState(scope=scope, granted=False, grantee_role="caregiver", version=1,
                                updated_at=datetime(2026, 1, 1, tzinfo=utcnow().tzinfo))
        r = rows[0]
        return ConsentState(scope=r["scope"], granted=bool(r["granted"]), grantee_role=r["grantee_role"],
                            version=r["version"], updated_at=r["created_at"])

    # ---- consent endpoints ----
    def list_consent(self, caller: CallerContext) -> list[ConsentState]:
        if caller.role not in (Role.patient, Role.caregiver):
            raise ApiError("FORBIDDEN")
        return [self._consent(caller.patient_id, s) for s in ConsentScope]

    def update_consent(self, caller: CallerContext, req: ConsentUpdateRequest) -> ConsentState:
        with self.repo.transaction(write=True):
            current = self._consent(caller.patient_id, req.scope)
            now = utcnow()
            self.repo.execute("insert into consent_records values (?,?,?,?,?,?,?,?)",
                              (new_id("con"), caller.patient_id, req.scope.value, int(req.granted), "caregiver",
                               current.version + 1, caller.user_id, _iso(now)))
            return self._consent(caller.patient_id, req.scope)

    # ---- mood ----
    def list_mood(self, caller: CallerContext, start, end, limit: int) -> list[EmotionEvent]:
        if caller.role not in (Role.patient, Role.caregiver):
            raise ApiError("FORBIDDEN")
        sql, args = "select * from emotion_observations where patient_id=?", [caller.patient_id]
        if start:
            sql, args = sql + " and observed_at>=?", [*args, _iso(start)]
        if end:
            sql, args = sql + " and observed_at<=?", [*args, _iso(end)]
        with self.repo.transaction():
            if caller.role == Role.caregiver and not self.is_granted(caller.patient_id, ConsentScope.mood_sharing):
                raise ApiError("CONSENT_REQUIRED")
            rows = self.repo.query(sql + " order by observed_at desc, created_at desc limit ?", (*args, limit))
        return [EmotionEvent(**{k: row[k] for k in row.keys() if k != "patient_id"}) for row in rows]

    def create_mood(self, caller: CallerContext, req: MoodCreateRequest) -> EmotionEvent:
        now = utcnow()
        ev = EmotionEvent(id=new_id("emo"), label=req.label, intensity=req.intensity, source="self_report",
                          note=req.note, observed_at=req.observed_at or now, created_at=now)
        self.record(caller.patient_id, ev)
        return ev

    # ---- legacy ----
    def _row(self, caller: CallerContext, legacy_id: str):
        rows = self.repo.query(f"select {LEGACY_METADATA} from legacy_messages "
                               "where id=? and patient_id=? and status!='deleted'",
                               (legacy_id, caller.patient_id))
        if not rows:
            raise ApiError("NOT_FOUND")
        return rows[0]

    @staticmethod
    def _model(r) -> LegacyMessage:
        return LegacyMessage(id=r["id"], title=r["title"], language=r["language"], status=r["status"],
                             trusted_contact_id=r["trusted_contact_id"],
                             release_condition=LEGACY_TRIGGER, audio_format=r["audio_format"],
                             duration_ms=r["duration_ms"], created_at=r["created_at"],
                             updated_at=r["updated_at"], sealed_at=r["sealed_at"])

    @staticmethod
    def _check_contact(caller: CallerContext, tct: str | None) -> None:
        if tct is not None and TRUSTED_CONTACTS.get(tct, (None, None))[1] != caller.patient_id:
            raise ApiError("VALIDATION_ERROR")

    def list_legacy(self, caller: CallerContext) -> list[LegacyMessage]:
        rows = self.repo.query(f"select {LEGACY_METADATA} from legacy_messages "
                               "where patient_id=? and status!='deleted' "
                               "order by created_at", (caller.patient_id,))
        return [self._model(r) for r in rows]

    def create_legacy(self, caller: CallerContext, *, audio: bytes, fmt: str, duration_ms: int, title: str,
                      language: str, trusted_contact_id: str | None) -> LegacyMessage:
        if not 1 <= duration_ms <= MAX_LEGACY_MS:
            raise ApiError("PAYLOAD_TOO_LARGE")
        self._check_contact(caller, trusted_contact_id)
        now, lid = _iso(utcnow()), new_id("lgm")
        self.repo.execute("insert into legacy_messages values (?,?,?,?,?,?,?,?,?,?,?,?)",
                          (lid, caller.patient_id, title, language, "draft", trusted_contact_id, audio, fmt,
                           duration_ms, None, now, now))
        return self._model(self._row(caller, lid))

    def update_legacy(self, caller: CallerContext, legacy_id: str, req: LegacyUpdateRequest) -> LegacyMessage:
        with self.repo.transaction(write=True):
            r = self._row(caller, legacy_id)
            if not req.model_fields_set:
                raise ApiError("VALIDATION_ERROR")
            self._check_contact(caller, req.trusted_contact_id)
            status, title, tct, sealed_at = r["status"], r["title"], r["trusted_contact_id"], r["sealed_at"]
            if req.title is not None or req.trusted_contact_id is not None:
                if status != "draft":
                    raise ApiError("INVALID_STATE")
                title, tct = req.title or title, req.trusted_contact_id or tct
            now = _iso(utcnow())
            if req.action == "seal":
                if status != "draft" or not tct:
                    raise ApiError("INVALID_STATE")
                status, sealed_at = "sealed", now
            elif req.action == "revoke":
                if status not in ("draft", "sealed"):
                    raise ApiError("INVALID_STATE")
                status = "revoked"
            self.repo.execute("update legacy_messages set title=?, trusted_contact_id=?, status=?, sealed_at=?, "
                              "updated_at=? where id=? and patient_id=?",
                              (title, tct, status, sealed_at, now, legacy_id, caller.patient_id))
            return self._model(self._row(caller, legacy_id))

    def delete_legacy(self, caller: CallerContext, legacy_id: str) -> None:
        with self.repo.transaction(write=True):
            self._row(caller, legacy_id)
            self.repo.execute("update legacy_messages set status='deleted', audio=NULL, title='[deleted]', "
                              "trusted_contact_id=NULL, sealed_at=NULL, updated_at=? where id=? and patient_id=?",
                              (_iso(utcnow()), legacy_id, caller.patient_id))
            self.repo.execute("delete from legacy_simulation_decisions where legacy_id=? and patient_id=?",
                              (legacy_id, caller.patient_id))

    def _sealed_simulation_message(self, caller: CallerContext, legacy_id: str, *, withdrawing: bool = False):
        # I07: approving and checking in are demo-only. Withdrawing approval only REDUCES what can happen,
        # so the patient may always do it, in every environment (it can never enable a release).
        if caller.role != Role.patient or not (withdrawing or release_simulation_allowed()):
            raise ApiError("FORBIDDEN")
        message = self._row(caller, legacy_id)
        if message["status"] != "sealed" or not message["trusted_contact_id"]:
            raise ApiError("INVALID_STATE")
        return message

    @staticmethod
    def _simulation_scope(caller: CallerContext, message) -> tuple[str, str, str, str]:
        return caller.patient_id, message["id"], message["trusted_contact_id"], LEGACY_TRIGGER

    def _simulation_approval(self, scope: tuple[str, str, str, str]) -> int | None:
        decisions = self.repo.query(
            "select sequence, action from legacy_simulation_decisions "
            "where patient_id=? and legacy_id=? and trusted_contact_id=? and trigger=? "
            "and action in ('approve', 'revoke') order by sequence desc limit 1",
            scope,
        )
        if decisions and decisions[0]["action"] == "approve":
            return decisions[0]["sequence"]
        return None

    def _record_simulation_decision(self, scope: tuple[str, str, str, str], caller: CallerContext,
                                    action: str) -> None:
        self.repo.execute(
            "insert into legacy_simulation_decisions "
            "(patient_id, legacy_id, trusted_contact_id, trigger, action, actor_user_id, occurred_at) "
            "values (?,?,?,?,?,?,?)",
            (*scope, action, caller.user_id, _iso(utcnow())),
        )

    def set_legacy_simulation_consent(self, caller: CallerContext, legacy_id: str, granted: bool) -> None:
        with self.repo.transaction(write=True):
            message = self._sealed_simulation_message(caller, legacy_id, withdrawing=not granted)
            scope = self._simulation_scope(caller, message)
            if (self._simulation_approval(scope) is not None) != granted:
                self._record_simulation_decision(scope, caller, "approve" if granted else "revoke")

    def record_legacy_simulation_check_in(self, caller: CallerContext, legacy_id: str) -> None:
        with self.repo.transaction(write=True):
            message = self._sealed_simulation_message(caller, legacy_id)
            scope = self._simulation_scope(caller, message)
            if self._simulation_approval(scope) is None:
                raise ApiError("CONSENT_REQUIRED")
            self._record_simulation_decision(scope, caller, "check_in")

    def _event(self, legacy_id, patient_id, actor, event_type, reason) -> DeliverySimulationEvent:
        ev = DeliverySimulationEvent(id=new_id("dse"), legacy_id=legacy_id, event_type=event_type,
                                     simulated=True, reason=reason, occurred_at=utcnow())
        self.repo.execute("insert into delivery_simulation_events values (?,?,?,?,?,?,?,?)",
                          (ev.id, legacy_id, patient_id, event_type, actor, 1, reason, _iso(ev.occurred_at)))
        return ev

    def events(self, legacy_id: str) -> list[str]:
        return [r["event_type"] for r in self.repo.query(
            "select event_type from delivery_simulation_events where legacy_id=? order by rowid", (legacy_id,))]

    def confirm_legacy(self, caller: CallerContext, legacy_id: str, req: LegacyConfirmRequest) -> LegacyConfirmResponse:
        if caller.role != Role.trusted_contact:
            raise ApiError("FORBIDDEN")
        if not req.attestation or not req.simulation:
            raise ApiError("VALIDATION_ERROR")
        with self.repo.transaction(write=True):
            message = self._row(caller, legacy_id)
            if TRUSTED_CONTACTS.get(message["trusted_contact_id"]) != (caller.user_id, caller.patient_id):
                raise ApiError("FORBIDDEN")
            status = message["status"]
            if status in ("sealed", "released_simulated") and not release_simulation_allowed():
                if status == "released_simulated":
                    raise ApiError("FORBIDDEN")
                return self._record_blocked_confirmation(caller, legacy_id, ENV_BLOCK_REASON)
            if status == "released_simulated":
                previous = self.repo.query(
                    "select id, legacy_id, event_type, simulated, reason, occurred_at "
                    "from delivery_simulation_events where legacy_id=? and patient_id=? and actor_user_id=? "
                    "and event_type in ('confirmation_received', 'release_simulated') order by rowid desc limit 2",
                    (legacy_id, caller.patient_id, caller.user_id),
                )
                if [row["event_type"] for row in previous] == ["release_simulated", "confirmation_received"]:
                    events = [DeliverySimulationEvent(**dict(row)) for row in reversed(previous)]
                    return LegacyConfirmResponse(legacy_id=legacy_id, status=status, events=events)
                raise ApiError("INVALID_STATE")
            if status == "sealed":
                return self._confirm_sealed_simulation(caller, message)
            self._event(legacy_id, caller.patient_id, caller.user_id, "release_blocked",
                        f"Message is {status}; release not allowed.")
        # Preserve the blocked audit event even though the API returns a conflict.
        raise ApiError("INVALID_STATE")

    def _record_blocked_confirmation(self, caller: CallerContext, legacy_id: str,
                                     reason: str) -> LegacyConfirmResponse:
        confirmation = self._event(legacy_id, caller.patient_id, caller.user_id, "confirmation_received", None)
        blocked = self._event(legacy_id, caller.patient_id, caller.user_id, "release_blocked", reason)
        return LegacyConfirmResponse(legacy_id=legacy_id, status="sealed", events=[confirmation, blocked])

    def _confirm_sealed_simulation(self, caller: CallerContext, message) -> LegacyConfirmResponse:
        legacy_id = message["id"]
        scope = self._simulation_scope(caller, message)
        approval = self._simulation_approval(scope)
        checked_in = approval is not None and bool(self.repo.query(
            "select 1 from legacy_simulation_decisions "
            "where patient_id=? and legacy_id=? and trusted_contact_id=? and trigger=? "
            "and action='check_in' and sequence>? limit 1",
            (*scope, approval),
        ))
        if not checked_in:
            return self._record_blocked_confirmation(caller, legacy_id, RELEASE_BLOCK_REASON)

        confirmation = self._event(legacy_id, caller.patient_id, caller.user_id, "confirmation_received", None)
        self.repo.execute(
            "update legacy_messages set status='released_simulated', updated_at=? where id=? and patient_id=?",
            (_iso(utcnow()), legacy_id, caller.patient_id),
        )
        released = self._event(legacy_id, caller.patient_id, caller.user_id, "release_simulated", None)
        return LegacyConfirmResponse(legacy_id=legacy_id, status="released_simulated", events=[confirmation, released])
