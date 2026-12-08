"""Support service (owner: Rishi): mood, consent, legacy (prototype).

Implements the shared ConsentReader and EmotionEventSink interfaces.
Legacy RELEASE IS BLOCKED in F05: check-in and patient release-consent
conditions are not implemented, so a trusted-contact confirmation is recorded
but never releases. Nothing is ever sent anywhere.
"""
from __future__ import annotations

from datetime import datetime

from app.core.auth.demo_users import TRUSTED_CONTACTS
from app.core.contracts.schemas import (
    MAX_LEGACY_MS, CallerContext, ConsentScope, ConsentState, ConsentUpdateRequest, DeliverySimulationEvent,
    EmotionEvent, LegacyConfirmRequest, LegacyConfirmResponse, LegacyMessage, LegacyUpdateRequest,
    MoodCreateRequest, Role,
)
from app.core.errors import ApiError
from app.core.ids import new_id, utcnow
from app.modules.support.repository import SupportRepository

RELEASE_BLOCK_REASON = "Prototype: release blocked; check-in and release-consent conditions not implemented."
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
                             release_condition="trusted_contact_confirmation", audio_format=r["audio_format"],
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
        r = self._row(caller, legacy_id)  # scoped to the trusted contact's assigned patient
        tct = r["trusted_contact_id"]
        if not tct or TRUSTED_CONTACTS.get(tct, (None,))[0] != caller.user_id:
            raise ApiError("FORBIDDEN")
        if r["status"] != "sealed":
            self._event(legacy_id, caller.patient_id, caller.user_id, "release_blocked",
                        f"Message is {r['status']}; release not allowed.")
            raise ApiError("INVALID_STATE")
        events = [self._event(legacy_id, caller.patient_id, caller.user_id, "confirmation_received", None),
                  self._event(legacy_id, caller.patient_id, caller.user_id, "release_blocked", RELEASE_BLOCK_REASON)]
        return LegacyConfirmResponse(legacy_id=legacy_id, status="sealed", events=events)
