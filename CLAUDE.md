# CLAUDE.md — Thunai AI engineering rules

## Product goal
Thunai AI is a multilingual (Tamil, English, code-mixed), voice-first emotional
companion for cancer patients: empathetic conversation with persistent memory,
consent-based emotional dashboard, patient-recorded legacy messages, and
*simulated* conditional delivery with trusted-contact confirmation.

## Team ownership and allowed editing paths
| Member | Owns | May edit |
|---|---|---|
| Abi | Conversation intelligence, shared architecture, config, model gateway, guardrails, integration, `/health` | `backend/app/main.py`, `backend/app/core/**`, `backend/app/modules/conversation/**`, `backend/tests/core/**`, `backend/tests/conversation/**`, `backend/tests/integration/**`, `contracts/**`, `configs/**`, `pyproject.toml`, `.env.example`, `.gitignore`, `CLAUDE.md`, `README.md`, `docs/**`, `scripts/**`, shared frontend routing |
| Janet | Voice endpoints, STT, TTS, frontend voice features | `backend/app/modules/voice/**`, `backend/tests/voice/**`, `frontend/lib/features/voice/**` |
| Rishi | Emotional dashboard, legacy messages, support endpoints | `backend/app/modules/support/**`, `backend/tests/support/**`, `frontend/lib/features/support/**` |

Full table: `docs/CODE_OWNERSHIP.md`. Edit only paths you own; request changes
to anything else from its owner (shared files → Abi).

## Workflow
- One repository, one `main` branch. **No feature branches.** Start from the
  accepted commit, commit locally inside your paths, deliver via `git format-patch`
  to Abi; only Abi applies patches and pushes `main` (see `docs/INTEGRATION_WORKFLOW.md`).
- **GCAO** for every task: **G**oal → **C**ontext → **A**ction → **O**utput
  (report actual results, not expected ones).
- No destructive Git operations (no force-push, `reset --hard`, history rewrite).

## API contract preservation
Frozen prefixes: `/v1/conversation/*` (Abi), `/v1/voice/*` (Janet),
`/v1/support/*` (Rishi), `/health` (Abi). No other prefixes. Do not change an
existing request/response shape without updating `contracts/` with Abi.
The frozen contract is `contracts/openapi.yaml`, mirrored by
`backend/app/core/contracts/` and checked against `contracts/fixtures/` by
`backend/tests/integration/test_contracts.py`. Modules never import each other;
cross-module calls use the Protocols in `core/contracts/interfaces.py`.

## Mock-first development
Mock mode is the default (`THUNAI_MOCK_MODE=true`). The app must boot and all
tests must pass with no API keys, no downloaded models, no external databases.

## Model gateway restrictions
Business modules never import a provider SDK or call an LLM API directly. All
model calls go through `backend/app/core/llm` (provider-agnostic gateway).

## Safety and privacy
- Input and output guardrails on every model turn; Tamil and code-mixed safety
  coverage is P0.
- Patient identity comes from verified credentials only — never trust a raw
  patient-ID header.
- No secrets, patient data, recordings or databases in Git. No paid services.
- No real legacy-message delivery (simulation only). No patient voice cloning.

## Mandatory tests before integration
`python -m pytest` must pass locally before every commit to `main`. New
endpoints ship with tests in the owner's test directory.

## Reference project
`F:\AI\CompanionAI` is reference-only: never modify it, import from it, or copy
its `.env`, databases or Git metadata.

## Scope discipline
Complete only the assigned task, report, then stop and wait for human review.
