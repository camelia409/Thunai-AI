# Thunai AI

Thunai is a Tamil, English, and Tanglish voice companion for people living with cancer. The Flutter app brings together conversation, patient-controlled memory, mood sharing, and legacy message preparation. The FastAPI backend handles conversation, voice, consent, and support data. Thunai provides companionship and visit preparation. It does not diagnose or replace clinical care.

## What is available

| Area | Current implementation |
| --- | --- |
| Home | Entry points to Voice and Support. **In review:** a redesigned home with a prominent Talk to Thunai action and an appointment-notes shortcut. |
| Voice | Android and web conversation screen with recording, transcript review, reply, playback, and visible status and Stop controls. Mock and configured live provider paths are available. |
| Memory | Opt-in conversation memory, consent-gated recall, and Delete My Memories with confirmation. Successful deletion turns memory consent off. |
| Support | Patient mood observations and consent controls. Caregivers see observations and trends only while the patient shares mood. |
| Doctor Visit Notes | **In review:** a notes list, editor and readable summary for the next appointment, plus Add to doctor notes from a voice reply (opens a prefilled editor; nothing is saved until the patient taps Save). Not on main yet. |
| Legacy messages | Patient recording and draft, edit, seal, and delete flows. Approval, check-in, and trusted-contact confirmation are demo simulations. Actual message delivery is disabled. |

Items marked **In review** are on the `review/voice-doctor-notes` branch and are not part of `main` yet. Consultation PDF export and clinical review are planned future work.

## Project layout

- `backend/app` contains the FastAPI application and conversation, voice, and support modules.
- `frontend/lib` contains the Flutter application for Android and web.
- `contracts/openapi.yaml` defines the API contract.
- `docs/DEMO_RUNBOOK.md` gives the complete Windows demo procedure with synthetic accounts.

## Quick start

Use Python 3.11 or newer and Flutter. From the repository root, create an environment and install the backend:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev,memory]'
.venv/bin/python -m uvicorn app.main:app --app-dir backend --reload
```

On Windows PowerShell, use `py -m venv .venv` and `.venv\Scripts\python` in place of `.venv/bin/python`. The `memory` extra installs ChromaDB, which the full backend test suite needs.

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
