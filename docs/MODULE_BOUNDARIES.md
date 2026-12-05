# Module Boundaries

Dependency rule (enforced by `backend/tests/integration/test_boundaries.py`):

```
modules/* ──▶ core/contracts (schemas + interfaces), core/config, core/auth
core/*    ──▶ never imports modules/*
modules/A ──▶ never imports modules/B
provider SDKs ──▶ only inside core/llm (LLM) or voice provider adapters (speech)
main.py   ──▶ wires concrete implementations into interfaces (DI)
```
Cross-module needs go through a Protocol in `core/contracts/interfaces.py`,
implemented by the owning module and injected by `main.py` (Abi). No in-process HTTP.

| | Conversation (Abi) | Voice (Janet) | Support (Rishi) |
|---|---|---|---|
| Owned paths | `backend/app/modules/conversation/**`, `backend/app/core/**`, `backend/tests/{conversation,core,integration}/**`, `configs/prompts/**` | `backend/app/modules/voice/**`, `backend/tests/voice/**`, `frontend/lib/features/voice/**` | `backend/app/modules/support/**`, `backend/tests/support/**`, `frontend/lib/features/support/**` |
| Endpoints | `POST /v1/conversation/reply` | `POST /v1/voice/transcribe`, `POST /v1/voice/speak`, `GET /v1/voice/audio/{audio_id}` | `GET/POST /v1/support/mood`, `GET/PUT /v1/support/consent`, `GET/POST /v1/support/legacy`, `PATCH/DELETE /v1/support/legacy/{legacy_id}`, `POST /v1/support/legacy/{legacy_id}/confirm` |
| Public interface | `ConversationService.reply(caller, req)` | `SpeechToText.transcribe`, `TextToSpeech.synthesize` | `ConsentReader.is_granted`, `EmotionEventSink.record` (+ internal Mood/Consent/Legacy services) |
| Consumes | `LLMGateway`, `Guardrails`, `MemoryStore`, `EmotionEventSink` | nothing from other modules | `MemoryStore`/storage only via core |
| Config | `THUNAI_MOCK_MODE`, `THUNAI_LLM_PROVIDER`, `THUNAI_LLM_BASE_URL`, `THUNAI_CHROMA_DIR`, `THUNAI_NEO4J_*` | `THUNAI_MOCK_MODE`, `THUNAI_STT_PROVIDER`, `THUNAI_TTS_PROVIDER` (mock) | `THUNAI_MOCK_MODE`, `THUNAI_SQLITE_PATH` |
| Inputs → outputs | `ConversationRequest` → `ConversationResponse` | audio → `TranscriptionResponse`; `SpeechRequest` → `SpeechResponse` + audio bytes | `MoodCreateRequest` → `EmotionEvent`; `ConsentUpdateRequest` → `ConsentState`; legacy requests → `LegacyMessage` / `LegacyConfirmResponse` |
| Mocks (F04+) | `MockLLMProvider` returning fixture replies; keyword `MockGuardrails` with ta/en/mixed lists; in-memory `MemoryStore` | `MockSTT` (fixture transcript by language hint), `MockTTS` (short silent mp3) | in-memory repositories; `FakeEmotionEventSink` for conversation tests |
| Test command | `pytest backend/tests/conversation backend/tests/core` | `pytest backend/tests/voice` · `cd frontend; flutter test` | `pytest backend/tests/support` · `cd frontend; flutter test` |
| Before integration | own tests + `pytest backend/tests/integration` green | same | same |

Shared config keys and `pyproject.toml` dependencies are added **only by Abi**.
A module needing a new key or package asks Abi; until then it uses a mock.
