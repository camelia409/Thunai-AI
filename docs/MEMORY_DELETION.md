# Patient-controlled memory deletion (A05-D)

Owner: Abi (backend). Deletion UI: Rishi (support frontend). Contract: `contracts/openapi.yaml`
operation `deleteConversationMemory`; fixtures: `contracts/fixtures/memory_deletion.json`.

## Request

```
DELETE /v1/conversation/memory?confirm=delete-my-memories
Authorization: Bearer <patient token>
```

- No body. No patient id anywhere: the patient is taken from the verified token only.
- `confirm` must be exactly `delete-my-memories` (explicit confirmation). Show the patient a
  confirmation dialog first; send the literal only after they confirm.

## Responses

| Status | Body | Meaning / UI action |
|---|---|---|
| 200 | `{"deleted_count": 3, "remaining_count": 0, "memory_consent_granted": false, "completed_at": "2026-12-09T12:00:00Z"}` | Deleted **and verified**. Show "Your memories were deleted. Memory is now off." Refresh consent (memory toggle is off). `deleted_count` is 0 on a repeat. |
| 400 | `{"code": "VALIDATION_ERROR", ...}` | Missing/wrong `confirm`. Nothing changed. |
| 401 | `{"code": "UNAUTHENTICATED", ...}` | Token missing/expired: return to the token form. |
| 403 | `{"code": "FORBIDDEN", ...}` | Caller is not a patient (caregiver, trusted contact). Do not show the action to them. |
| 503 | `{"code": "STORAGE_UNAVAILABLE", "message": "Stored data could not be changed. Nothing was reported as done; please try again.", ...}` | Deletion not confirmed. Do **not** say deleted. Offer "Try again". Memory consent may already be off (fail closed): refresh consent. |

All errors use the shared envelope `{code, message, request_id}`.

## Behaviour

1. Revoke memory consent (`scope=memory`, new version, recorded in consent history).
2. Delete every memory record of this patient from the configured backend (in-memory or ChromaDB).
3. Verify none remain and consent is off; only then return 200.

- Steps run under a per-patient memory lock that every memory write also holds, and each write
  re-checks consent inside the lock, so a conversation turn in flight cannot recreate deleted memories.
- Not touched: other patients' memories, mood observations, legacy recordings, other consent scopes.
- Re-enabling memory later (`PUT /v1/support/consent` with `scope=memory, granted=true`) starts empty.

## Scope and limitations

- Deletes the active records from the memory store. It does **not** claim forensic erasure:
  ChromaDB/SQLite may keep freed pages or write-ahead/index data on disk until compaction, and
  any file-system or backup copies are outside this endpoint. Not verified at the physical level.
- Conversation turn metadata kept in process memory (turn ids, language, safety category; no text)
  is not part of semantic memory and is not removed.
- Single-process locking: with several server processes a shared lock would be needed.
