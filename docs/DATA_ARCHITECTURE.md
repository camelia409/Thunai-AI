# Data Architecture

Status at F03: **logical design only**. No database is created or connected.
All data is synthetic. Storage lives under `data/` (git-ignored) and is accessed
only through `core/storage` (owner: Abi); support owns its tables' semantics.

## Conventions
- IDs: prefixed opaque strings `^[a-z]{3}_[A-Za-z0-9_]{4,40}$` (`usr_`, `pat_`, `ses_`, `trn_`, `con_`, `emo_`, `lgm_`, `tct_`, `dse_`, `mem_`, `aud_`, `req_`).
- Timestamps: UTC ISO-8601 (`...Z`); every table has `created_at`, mutable ones `updated_at`.
- **Patient scoping**: every patient-data row has `patient_id`; every query filters on
  `CallerContext.patient_id`. Cross-patient lookups return 404.

## Logical schema (SQLite)
| Table | Key columns | Owner | Notes |
|---|---|---|---|
| users | id, display_name, role, created_at | Abi | synthetic only; `role ∈ patient, caregiver, trusted_contact` |
| role_assignments | id, user_id, patient_id, role, active, created_at | Abi | links caregiver / trusted contact to a patient; source of token `patient_id` |
| patient_profiles | patient_id (=pat_), user_id, preferred_language, created_at, updated_at | Abi | no clinical data stored |
| sessions | id, patient_id, started_at, last_turn_at | Abi | |
| conversation_turns | id, session_id, patient_id, role(user/assistant), text, language, safety_category, safety_action, created_at | Abi | retention 90 days (prototype) |
| consent_records | id, patient_id, scope, granted, grantee_role, version, created_by, created_at | Rishi | **append-only**; current state = latest version per scope; default = not granted |
| emotion_observations | id, patient_id, label, intensity, confidence, source, note, observed_at, created_at | Rishi | label from controlled vocabulary |
| trusted_contacts | id, patient_id, user_id, display_name, verified, created_at | Rishi | synthetic contacts only |
| legacy_messages | id, patient_id, title, language, status, trusted_contact_id, audio_path, audio_format, duration_ms, sealed_at, created_at, updated_at, deleted_at | Rishi | audio = patient's original recording |
| delivery_simulation_events | id, legacy_id, patient_id, event_type, actor_user_id, simulated(=1), reason, occurred_at | Rishi | audit trail; nothing is ever sent |

## Deletion and retention
| Data | Behaviour |
|---|---|
| Conversation turns / memories | Patient deletion → hard delete rows + Chroma docs + Neo4j subgraph |
| Consent | Append-only history kept for audit; revoke takes effect on the next request |
| Emotion observations | Deleted with patient; caregiver sees nothing without current consent |
| Legacy messages | DELETE → audio file erased immediately, row becomes tombstone (`status=deleted`, title/audio cleared) so no release is possible |
| STT/TTS temp audio | STT: deleted right after use. TTS: expires after 300 s, swept on access/startup |
| Logs | request_id, route, status, latency only — no text, audio or patient content |

## 6. Consent-based emotional dashboard data flow
```mermaid
flowchart LR
  P[Patient] -- "POST /v1/support/mood" --> S[support: MoodService]
  CV[conversation] -- "EmotionEventSink.record (P1)" --> S
  S --> E[(emotion_observations)]
  P -- "PUT /v1/support/consent" --> CS[ConsentService] --> CR[(consent_records, append-only)]
  CG[Caregiver] -- "GET /v1/support/mood (token patient_id)" --> GATE{role == caregiver?}
  GATE -- "no (patient)" --> E
  GATE -- yes --> CHK{latest mood_sharing granted?}
  CHK -- yes --> E --> D[Dashboard: labels + intensity, no conversation text]
  CHK -- no --> DENY[403 CONSENT_REQUIRED]
```

## 7. Legacy message state machine
```mermaid
stateDiagram-v2
  [*] --> draft: POST /legacy (original recording, attested)
  draft --> draft: PATCH title / trusted_contact_id
  draft --> sealed: PATCH action=seal (trusted contact set)
  draft --> revoked: PATCH action=revoke
  sealed --> revoked: PATCH action=revoke
  sealed --> released_simulated: POST /confirm by assigned trusted contact (simulation=true)
  draft --> deleted: DELETE
  sealed --> deleted: DELETE
  revoked --> deleted: DELETE
  released_simulated --> deleted: DELETE
  deleted --> [*]
  note right of sealed
    Absence / inactivity NEVER triggers release.
    Only an explicit trusted-contact confirmation does,
    and it only records DeliverySimulationEvents.
  end note
```
Confirm on `revoked` → 409 INVALID_STATE (+ `release_blocked` event); on `deleted` → 404.

**Implementation status (F05):** the `sealed → released_simulated` transition is
**disabled**. A valid confirmation records `confirmation_received` + `release_blocked`
and the message stays `sealed` until check-in and patient release-consent conditions exist.

## ChromaDB (P1)
- Collection `memories`; one document per `MemoryRecord`.
- Metadata: `patient_id`, `kind`, `language`, `source_turn_id`, `created_at` (epoch), `expires_at` (epoch or 0), `deleted` (bool).
- Every query **must** include `where={"$and":[{"patient_id": ctx.patient_id}, {"deleted": False}]}`;
  `MemoryStore.search` adds it and has no unscoped variant.

## Neo4j (optional, P2)
```
(:Patient {id})-[:MENTIONED]->(:Person {id, patient_id, alias})
(:Patient {id})-[:EXPERIENCED]->(:Event {id, patient_id, kind, at})
(:Person)-[:RELATED_TO {relation}]->(:Person)
```
Every node carries `patient_id`; every query starts from `(:Patient {id: $ctx_patient_id})`.
Disabled by default (`THUNAI_NEO4J_ENABLED=false`); the app never requires it.
