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

## Proof-of-concept demo (mock mode)
```powershell
.\.venv\Scripts\python.exe scripts\poc_demo.py
.\.venv\Scripts\python.exe scripts\issue_demo_token.py patient_a   # prototype token for a synthetic user
```

## Current status (v0.1.0-foundation)
- All contract endpoints exist and run in **mock mode**: deterministic mock LLM,
  mock STT/TTS (silent audio, flagged `mock: true`), in-memory memory store,
  in-memory SQLite for support data (lost on restart).
- Prototype-only demo auth (signed, expiring tokens for 4 synthetic users).
- LangGraph conversation workflow with prototype keyword guardrails
  (en / Tamil / code-mixed) - **not clinically validated**.
- Legacy release is **always blocked**: confirmations are recorded, nothing is
  released or sent (check-in and release-consent conditions not built yet).
- Not yet integrated: live LLM/STT/TTS providers, ChromaDB, Neo4j, Flutter
  screens. Provider feasibility: `docs/PROVIDER_MATRIX.md`.
