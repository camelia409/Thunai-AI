# Product Scope

Thunai AI is a voice-first, multilingual (Tamil, English, code-mixed) emotional
companion for cancer patients. It is a **prototype**: synthetic data only, mock
providers by default, no medical advice, no real legacy delivery, no voice cloning.

## Users (synthetic in the prototype)
| Role | Can do |
|---|---|
| patient | Talk (voice/text), log mood, manage consent, record/seal/revoke/delete legacy messages |
| caregiver | View the patient's mood dashboard **only while** `mood_sharing` consent is granted |
| trusted_contact | Confirm a sealed legacy message → **simulated** release event only |

## Capability priorities
| Priority | Capability | Owner |
|---|---|---|
| P0 | Auth-derived patient identity (verified token; no raw patient-ID headers) | Abi |
| P0 | Empathetic conversation reply in ta / en / mixed (`/v1/conversation/reply`) | Abi |
| P0 | Input + output guardrails; safe fallback for clinical/unsafe requests, incl. **Tamil and code-mixed** | Abi |
| P0 | Provider-agnostic LLM gateway with mock provider | Abi |
| P0 | STT + TTS with mock providers; stock voices only (`/v1/voice/*`) | Janet |
| P0 | Mood self-report and listing; consent grant/revoke; caregiver access gated by consent | Rishi |
| P0 | Legacy draft → seal → trusted-contact confirmation → simulated release; revoke/delete blocks release | Rishi |
| P1 | Patient-scoped semantic memory (ChromaDB) used in replies | Abi |
| P1 | Emotion inference from conversation feeding the dashboard | Abi → Rishi (via interface) |
| P1 | Flutter voice loop and dashboard screens | Janet, Rishi |
| P1 | Conversation-summary sharing consent scope | Rishi |
| P2 | Optional Neo4j relationship memory | Abi |
| P2 | Real local STT/TTS/LLM providers (free/local only) | Janet, Abi |

## Out of scope
Diagnosis, treatment or dosage advice; real patient data; paid AI services; real
message delivery; voice cloning; microservices; production deployment.

## Status legend used across docs
**Documented** (designed here) · **Mocked** (fixture in `contracts/fixtures/`) ·
**Implemented** (code exists) · **Tested** (automated test passes).
At v0.1.0-foundation (F05): all contract endpoints are implemented in mock mode and tested; live providers are not integrated; legacy release is blocked.
