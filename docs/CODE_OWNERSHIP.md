# Code Ownership

Only the listed owner edits a path. Changes elsewhere go through that owner.
**Only Abi** may modify shared configuration, dependencies, core contracts,
backend entry points and shared frontend routing.

| Path | Owner |
|---|---|
| `backend/app/main.py` (entry point, router registration) | Abi |
| `backend/app/core/**` (config, auth, llm gateway, guardrails, storage, shared contracts/interfaces) | Abi |
| `backend/app/modules/conversation/**` | Abi |
| `backend/app/modules/voice/**` | Janet |
| `backend/app/modules/support/**` | Rishi |
| `backend/tests/core/**`, `backend/tests/integration/**`, `backend/tests/conftest.py` | Abi |
| `backend/tests/conversation/**` | Abi |
| `backend/tests/voice/**` | Janet |
| `backend/tests/support/**` | Rishi |
| `frontend/` shared app shell, routing, theme, networking: `lib/main.dart`, `lib/core/**`, `lib/shared/**`, `pubspec.yaml`, platform folders | Abi |
| `frontend/test/app_shell_test.dart` | Abi |
| `frontend/lib/features/voice/**` | Janet |
| `frontend/lib/features/support/**` | Rishi |
| `contracts/**` incl. `openapi.yaml`, `fixtures/` | Abi (module owners propose changes) |
| `.gitattributes` | Abi |
| `configs/**` incl. `configs/prompts/**` | Abi |
| `pyproject.toml`, `.env.example`, `.gitignore` | Abi |
| `CLAUDE.md`, `README.md`, `docs/**`, `scripts/**` | Abi |
| `data/` | Local only, never committed |

API namespaces: `/v1/conversation/*` Abi · `/v1/voice/*` Janet ·
`/v1/support/*` Rishi · `/health` Abi.
