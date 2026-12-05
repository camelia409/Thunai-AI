# Thunai AI

Multilingual (Tamil / English / code-mixed), voice-first emotional companion
for cancer patients. FastAPI modular monolith + Flutter frontend (planned),
mock-first. **Prototype foundation (F02) — no product features yet.**

## Local setup (Windows PowerShell)
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env   # optional; mock mode is the default
```
Requires Python ≥ 3.11 (verified on 3.13).

## Run the backend
```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload
```
Then open http://127.0.0.1:8000/health or http://127.0.0.1:8000/docs.

## Run tests
```powershell
.\.venv\Scripts\python.exe -m pytest
```

## Module ownership
| Module | Owner | API prefix |
|---|---|---|
| Conversation, core, gateway, guardrails, integration | Abi | `/v1/conversation/*`, `/health` |
| Voice (STT/TTS, frontend voice) | Janet | `/v1/voice/*` |
| Support (dashboard, legacy messages) | Rishi | `/v1/support/*` |

See `CLAUDE.md` and `docs/CODE_OWNERSHIP.md`.

## Architecture and contracts
- Frozen API contract: `contracts/openapi.yaml`; synthetic fixtures: `contracts/fixtures/`.
- Docs: `docs/PRODUCT_SCOPE.md`, `SYSTEM_ARCHITECTURE.md`, `AI_RUNTIME_ARCHITECTURE.md`,
  `DATA_ARCHITECTURE.md`, `MODULE_BOUNDARIES.md`, `INTEGRATION_WORKFLOW.md`, `SAFETY_AND_PRIVACY.md`.
- Frontend shell: see `frontend/README.md` (`flutter test`).

## Current limitations
- Only `/health` and temporary `/v1/*/status` development endpoints exist;
  product endpoints are documented and mocked (fixtures), not implemented.
- Auth, LLM gateway, guardrails, storage, LangGraph, voice, dashboard and
  legacy messages are **not implemented** (placeholders only).
- AI/memory/voice dependencies are declared as optional extras and not installed.
- `frontend/` is a minimal Flutter shell with placeholder feature screens.
