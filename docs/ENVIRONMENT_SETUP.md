# Environment Setup

## Verified dev machine (F04, 2026-12-05)
| Item | Value |
|---|---|
| OS | Windows 11 Home 10.0.26200 |
| Python | 3.13.6, AMD64, 64-bit |
| CPU | AMD Ryzen 7 7840HS, 8 cores / 16 threads |
| RAM | 15.3 GB total (≈ 2.2 GB free at check time) |
| GPU | NVIDIA RTX 4060 Laptop 8 GB (CUDA visible to CTranslate2) + Radeon 780M |
| Disk free | C: 40 GB, F: 222 GB |
| FFmpeg CLI | not installed (not needed yet) |
| Ollama | 0.40.21, server running; models: qwen2.5:7b-instruct, llama3.2:3b, nomic-embed-text |
| Flutter | 3.41.6 |

## Backend (mock mode, no credentials)
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend
```

## Optional AI dependencies (install only when a task needs them; Abi approves)
```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev,ai,memory,speech]"
```
`graph` (neo4j) and `voice-local` (faster-whisper) are separate. Faster-Whisper
model weights are **never** downloaded without explicit human approval.

## Credentials
1. `Copy-Item .env.example .env` (`.env` is git-ignored).
2. Fill only the keys you have, from free tiers. Do not enable billing.
3. Leave `MOCK_MODE=true` until a provider is LIVE VERIFIED.
4. Never paste keys into chat, logs, commits or issue trackers.

`backend/app/core/config.py` reads these names; legacy `THUNAI_*` names still
work. `credential_status()` reports presence only.

## Provider smoke test
Safe with no credentials; synthetic inputs; timeouts; redacted errors.
```powershell
.\.venv\Scripts\python.exe scripts\provider_smoke.py --mock
```
A live run needs the optional packages in the interpreter you use. Write audio
and reports **outside** the repo (the script refuses an `--out` inside it):
```powershell
python scripts\provider_smoke.py --out $env:TEMP\thunai_smoke --json $env:TEMP\thunai_smoke.json
python scripts\provider_smoke.py --only-llm groq,gemini
```
Ollama's first call includes model load (≈ 60 s measured); `SMOKE_OLLAMA_TIMEOUT`
(default 180 s) bounds it.
