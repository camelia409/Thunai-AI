# Safety and Privacy

## P0 safety rules
| Rule | Enforcement point |
|---|---|
| No diagnosis, prognosis, dosage or treatment advice (any language) | input + output guardrails → `safety.action=safe_fallback` |
| Self-harm / abuse signals → supportive crisis response, pre-reviewed static text in ta/en/mixed | input guardrail → `crisis_support` |
| Tamil script, romanized Tamil and code-mixed coverage for **every** guardrail category | guardrail test suite (fixtures: `unsafe_clinical_request.json`) |
| Emotion labels are observations from a controlled vocabulary (with `unknown`), never diagnoses | `Emotion` enum, UI copy |
| Model outputs pass an output check or are static reviewed text | LangGraph `output_guardrail` node |
| LLM access only via `core/llm` gateway | boundary test |

## Privacy rules
| Rule | Enforcement |
|---|---|
| Patient identity only from a verified token (`CallerContext`); raw patient-ID headers/fields never trusted | `core/auth`; request schemas forbid `patient_id`; contract test |
| Patient scoping on every query; cross-patient → 404 | storage layer; `cross_patient_denial.json` |
| Caregiver sees mood only with current `mood_sharing` consent; revocation is immediate | support consent gate; `consent_revoked.json` |
| Consent defaults to **not granted**; history append-only | data model |
| No secrets, real patient data, recordings or DBs in Git | `.gitignore`, pre-commit review |
| Errors never include exception detail or patient content | `Error` envelope, max 200 chars |
| Logs exclude transcripts, replies, audio and notes | logging policy |
| STT audio deleted immediately; TTS audio expires after 300 s | voice module |

## Legacy messages
- Must be the patient's **original recording** (attested). No synthesis, editing or voice cloning.
- Release requires an explicit confirmation by the assigned trusted contact.
  **Absence or inactivity never triggers release.**
- Release is **simulated**: a `DeliverySimulationEvent` is recorded; nothing is sent.
- F05 status: release is **blocked entirely** (`release_blocked` event) until check-in and release-consent conditions are implemented.
- Revoked → confirmation blocked (409, `release_blocked` event). Deleted → audio erased, 404.

## Prototype limits
Synthetic users and data only; free/local providers only; not a medical device;
not for real patients.
