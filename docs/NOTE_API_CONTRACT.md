# Patient Note API & Reviewable Draft Shape (Proposed Alignment)

Owner: Abi (conversation draft gate) · Janet (voice/UI trigger & explicit Save) · Rishi (support persistence)  
Status: **Proposed / unwired** at `rehearsal-phone-build` (`af8dc3f`) — no manual note endpoint or UI exists yet in `contracts/openapi.yaml`, `backend/`, or `frontend/`.

## 1. Reviewable Note Draft Shape (Unpersisted)

When a future conversation turn suggests a note (for example a doctor-visit question or symptom reflection), the suggestion is returned as an **unpersisted reviewable draft** only after `output_guard` passes (`safety.flagged == false`):

```json
{
  "suggested": true,
  "source_turn_id": "trn_...",
  "language": "en | ta | mixed",
  "category": "question_for_doctor | symptom_log | reflection",
  "title": "Questions for tomorrow's scan",
  "body": "Ask the doctor what the scan report checks and when results are explained.",
  "requires_explicit_save": true
}
```

### Safety & Consent Rules
- **Post-safety gate only:** Never suggest or surface a draft when `input_guard` or `output_guard` flags the turn (`clinical_advice`, `self_harm`, `abuse`).
- **No auto-persistence:** Conversation never writes notes to SQLite or ChromaDB. Only an explicit **Save** action from the user in Janet's UI persists the edited or confirmed text.
- **No medical advice:** Suggested drafts frame questions or personal observations, never clinical instructions or dosage advice.
- **Patient scoping:** Saved notes derive `patient_id` strictly from `CallerContext` (verified bearer token), never from request payloads (`extra="forbid"`).

## 2. Manual & Saved Note API Shape (For Janet + Rishi Integration)

To keep `contracts/openapi.yaml` frozen for `rehearsal-phone-build`, no routes were added yet. When Janet's manual note flow is ready:
1. **Manual create / explicit Save:** `POST /v1/support/notes` (`Role.patient`) accepting `{ "title": str, "body": str, "language": ResolvedLanguage, "category": ..., "source_turn_id": Id | null, "suggested": bool }`, returning `201 NoteRecord` (`id: not_...`, `created_at`, `updated_at`).
2. **List / Delete:** `GET /v1/support/notes`, `DELETE /v1/support/notes/{note_id}` (patient-scoped; 404 on cross-patient access).
3. **Optional conversation hook:** Once manual save is integrated, `ConversationResponse` can add an optional nullable `suggested_note` field in `contracts/openapi.yaml` and `schemas.py` with backward-compatible fixture updates.
