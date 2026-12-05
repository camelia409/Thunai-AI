# System Architecture

FastAPI **modular monolith** (one process) + Flutter client. Modules talk to each
other only through Protocols in `backend/app/core/contracts/interfaces.py`, wired
by dependency injection in `backend/app/main.py`. No in-process HTTP calls, no
microservices. Contract: `contracts/openapi.yaml`.

> Diagrams show the **approved target design**. At F03 only `/health` and the
> temporary `/v1/*/status` endpoints are implemented.

## 1. Overall system
```mermaid
flowchart LR
  subgraph Client["Flutter app (frontend/)"]
    Shell["core: shell, routing, api client (Abi)"]
    VoiceUI["features/voice (Janet)"]
    SupportUI["features/support (Rishi)"]
  end
  subgraph API["FastAPI monolith (backend/app)"]
    Main["main.py: app, DI wiring, /health (Abi)"]
    Auth["core/auth: token -> CallerContext"]
    Conv["modules/conversation (Abi)"]
    Voice["modules/voice (Janet)"]
    Support["modules/support (Rishi)"]
    Graph["LangGraph pipeline"]
    Guard["core/guardrails"]
    GW["core/llm gateway"]
    Store["core/storage"]
  end
  subgraph Data["Local data (data/, git-ignored)"]
    SQL[("SQLite")]
    Chroma[("ChromaDB")]
    Neo[("Neo4j (optional, P2)")]
    Tmp[("temp audio, TTL 300 s")]
  end
  Providers["LLM / STT / TTS providers<br/>mock by default; free/local only"]

  VoiceUI --> Voice
  VoiceUI --> Conv
  SupportUI --> Support
  Main --> Auth
  Conv --> Graph --> Guard
  Graph --> GW --> Providers
  Graph --> Store
  Voice --> Providers
  Voice --> Tmp
  Support --> Store
  Store --> SQL & Chroma & Neo
  Conv -. "EmotionEventSink (interface)" .-> Support
```

## 2. Voice conversation sequence
The **client orchestrates** the voice loop, so voice and conversation stay independent.
```mermaid
sequenceDiagram
  autonumber
  actor P as Patient
  participant App as Flutter app
  participant V as /v1/voice (Janet)
  participant C as /v1/conversation (Abi)
  participant G as Guardrails + LangGraph + Gateway
  P->>App: speaks (ta / en / mixed)
  App->>V: POST /transcribe (audio <= 10 MB, <= 60 s, Bearer)
  V->>V: temp file -> STT provider (mock) -> delete temp file
  V-->>App: transcript, language
  App->>C: POST /reply {text, language, input_mode: voice}
  C->>G: input check -> pipeline -> output check
  G-->>C: reply or safe fallback
  C-->>App: reply_text, emotion observation, safety
  App->>V: POST /speak {reply_text, language, stock voice}
  V-->>App: audio_url (expires in 300 s)
  App->>V: GET /audio/{audio_id}
  App-->>P: plays reply
```

## Authentication
- Prototype: HS256 JWT minted locally for **synthetic** users (no login endpoint).
- `core/auth` verifies signature + `exp`, builds `CallerContext{user_id, role, patient_id}`.
- Handlers receive `CallerContext` via FastAPI dependency; request bodies never
  contain `patient_id` (`extra="forbid"`). Out-of-scope resources → 404.

## Audio handling
| Rule | Value |
|---|---|
| Input formats | wav, webm/opus, ogg/opus, m4a/aac, mp3 |
| Max upload | 10 MB; 60 s for STT, 5 min for legacy |
| STT temp files | OS temp dir, deleted in `finally` after transcription; never logged |
| TTS output | mp3 (default) or wav, stock voices only, stored under temp dir |
| Audio reference expiry | 300 s, owner-scoped; expired → 404 |
| Legacy audio | stored by support under `data/legacy/<patient_id>/`, erased on delete |

## Errors
Every error: `{code, message, request_id}` (see `ErrorCode`). Generic messages;
no exception text, stack traces or patient content. `request_id` is logged with
the internal detail server-side.

## Module boundaries
See [MODULE_BOUNDARIES.md](MODULE_BOUNDARIES.md).
