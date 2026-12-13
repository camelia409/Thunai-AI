# Thunai AI

Thunai is a Tamil, English, and Tanglish voice companion for people living with cancer. The Flutter app brings together conversation, patient-controlled memory, mood sharing, and legacy message preparation. The FastAPI backend handles conversation, voice, consent, and support data. Thunai provides companionship and visit preparation. It does not diagnose or replace clinical care.

## What is available

| Area | Current implementation |
| --- | --- |
| Home | A prominent Talk to Thunai action and navigation to Support. The appointment action is prepared for integration when Doctor Visit Notes is registered in the app. |
| Voice | Android and web conversation screen with recording, transcript review, reply, playback, and visible status and Stop controls. Mock and configured live provider paths are available. |
| Memory | Opt-in conversation memory, consent-gated recall, and Delete My Memories with confirmation. Successful deletion turns memory consent off. |
| Support | Patient mood observations and consent controls. Caregivers see observations and trends only while the patient shares mood. |
| Legacy messages | Patient recording and draft, edit, seal, and delete flows. Approval, check-in, and trusted-contact confirmation are demo simulations. Actual message delivery is disabled. |

The attached hackathon pitch describes Doctor Visit Notes as built and phone-tested in its own workstream. Saving a note from conversation and the Home navigation link are still integration work in this checkout. Planned consultation PDFs and clinical review are separate future work.

## Project layout

- `backend/app` contains the FastAPI application and conversation, voice, and support modules.
- `frontend/lib` contains the Flutter application for Android and web.
- `contracts/openapi.yaml` defines the API contract.
- `docs/DEMO_RUNBOOK.md` gives the complete Windows demo procedure with synthetic accounts.

## Quick start

Use Python 3.11 or newer and Flutter. From the repository root, create an environment and install the backend:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/python -m uvicorn app.main:app --app-dir backend --reload
```

The API health check is at `http://127.0.0.1:8000/health`. Open `http://127.0.0.1:8000/docs` for the local API reference. Default configuration uses mock providers, so this startup needs no external API keys. Support data is in memory unless `THUNAI_SQLITE_PATH` is configured. See `.env.example` and `docs/ENVIRONMENT_SETUP.md` for configuration.

In another terminal, run Flutter:

```bash
cd frontend
flutter pub get
flutter run -d chrome --dart-define=THUNAI_API_BASE_URL=http://127.0.0.1:8000
```

The app accepts a signed synthetic demo token at runtime. Generate one from the repository root with `.venv/bin/python scripts/issue_demo_token.py patient_a`. The other demo identities are `patient_b`, `caregiver_a`, and `trusted_a`. For the Android USB demo, live provider setup, and token entry steps, use `docs/DEMO_RUNBOOK.md`. Browser API requests need a local same-origin proxy or an exact local CORS allowlist when Flutter Web and FastAPI use different origins.

## Tests

```bash
.venv/bin/python -m pytest
cd frontend
flutter analyze
flutter test
```

## Ownership and safety

| Area | Owner |
| --- | --- |
| Conversation, memory, guardrails, integration, and shared app shell | Abi |
| Speech-to-text, text-to-speech, and Voice UI | Janet |
| Support dashboard, consent UI, and legacy messages | Rishi |

Only synthetic demo data belongs in the demo environment. Conversation memory requires patient consent. The mood trend shows observation intensity, which does not measure whether a patient is getting better. Legacy release simulation is restricted to the demo environment, and no audio or message is delivered to a contact. See `docs/SAFETY_AND_PRIVACY.md`, `docs/MEMORY_DELETION.md`, and `docs/CODE_OWNERSHIP.md`.
