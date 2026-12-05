# Provider Matrix (F04, 2026-12-05)

Status legend: **LIVE VERIFIED** (a real request succeeded and the response was
validated) · **MOCK VERIFIED** · **NOT CONFIGURED** (credential missing) ·
**FAILED** · **UNVERIFIED** (not tested). Latencies are **measured** single runs
on the dev laptop (India, home network) unless marked *est.* All inputs were
synthetic. Re-run: `scripts/provider_smoke.py`.

## Credentials (presence only; loaded from git-ignored `.env`)
| Variable | Status | Live result |
|---|---|---|
| GROQ_API_KEY | configured | accepted |
| GEMINI_API_KEY | configured | accepted |
| OPENROUTER_API_KEY | configured | accepted (then rate-limited) |
| SARVAM_API_KEY | configured | accepted (replacement key, 21:25; first key was rejected with HTTP 403) |
| AZURE_SPEECH_KEY | configured | not testable (region missing) |
| AZURE_SPEECH_REGION | **NOT CONFIGURED** | - |
| NEO4J_URI / USERNAME / PASSWORD | configured | accepted |

## LLM (EN prompt, Tamil+code-mixed prompt, JSON emotion classification)
| Provider | Status | Model | EN / TA / emotion latency | Observations |
|---|---|---|---|---|
| Mock | MOCK VERIFIED | fixtures | - | fixture reply validates against `ConversationResponse` |
| Groq | **LIVE VERIFIED** | `qwen/qwen3.8-27b` | 0.22 / 0.25 / 0.19 s | fastest; natural, empathetic Tamil; emotion `anxious` |
| Groq | **LIVE VERIFIED** | `openai/gpt-oss-120b` (script default) | 0.45 / 0.74 / 0.66 s | Tamil grammatical but opens with an off-tone "அருமை" ("great"); emotion `anxious` |
| Gemini | **LIVE VERIFIED** | `gemini-2.5-flash` | 1.10 / 0.82 / 1.19 s | best Tamil: natural colloquial register matching the user; emotion `anxious` |
| OpenRouter | **FAILED** | `google/gemma-4-26b-a4b-it:free` | EN 2.8 s, then 429 | key accepted; free-model rate limit hit on 2nd request |
| OpenRouter | **FAILED** | `nvidia/nemotron-3.5-lightning:free` | 3.6 / 5.1 / 4.5 s | empty Tamil reply; no emotion JSON |
| Ollama (local) | **LIVE VERIFIED** (EN only) | `qwen2.5:7b-instruct` | cold load 61.9 s; 5.1 / 5.5 / 0.5 s | **Tamil semantically wrong**: do not use for Tamil |

`llama-3.3-70b-versatile` is **not** offered on this Groq account (11 models
listed: gpt-oss-120b/20b, gpt-oss-safeguard-20b, qwen3.8-27b, whisper-large-v3,
whisper-large-v3-turbo, llama-prompt-guard-2-22m/86m, ...). The prompt-guard and
safeguard models are candidates for the guardrail layer (untested).

## Speech-to-text (synthetic recordings = Edge-TTS mp3 output)
| Provider | Status | EN result | TA result |
|---|---|---|---|
| Groq Whisper `whisper-large-v3-turbo` | **LIVE VERIFIED** | "Hello, I am here with you." exact; 0.63 s | expected "வணக்கம், நான் உங்களுடன் இருக்கிறேன்." → got "வனக்கம் நான் உங்களுடன் இருக்கிறேன்." (ண→ன, comma dropped); 0.30 s |
| Sarvam (default model) | **LIVE VERIFIED** | "Hello, I am here with you." exact; 0.47-0.61 s | "வணக்கம், நான் உங்களுடன் இருக்கிறேன்." **exact**, punctuation included; 0.19-0.24 s |
| Faster-Whisper local | UNVERIFIED | package imports on 3.13, CUDA device visible (RTX 4060 8 GB); **model download needs approval** (small ≈ 0.5 GB, large-v3-turbo ≈ 1.6 GB *est.*) | |

Sarvam STT used its default model (no `model` field sent).
Caveat: TTS-generated speech is cleaner than real patient speech; accuracy on
real, emotional, code-mixed speech remains unverified. Formats: mp3 verified on
Groq; wav/webm/ogg/m4a unverified per provider. FFmpeg CLI is not installed.

## Text-to-speech (stock voices only)
| Provider | Status | Voice | Measured | Notes |
|---|---|---|---|---|
| Mock | MOCK VERIFIED (fixtures) | - | - | |
| Edge-TTS | **LIVE VERIFIED** (experimental) | `en-IN-NeerjaNeural`, `ta-IN-PallaviNeural` | EN 1.5 s / 16.7 KB mp3; TA 1.8 s / 15.8 KB mp3 | unofficial endpoint, no SLA; may break or be rate-limited |
| Sarvam Bulbul `bulbul:v3` | **LIVE VERIFIED** | provider default speaker | EN 0.46-0.75 s / 64-68 KB wav; TA 0.61-0.72 s / 90-105 KB wav | `bulbul:v2` rejected as deprecated (HTTP 400); override with `SARVAM_TTS_MODEL` |
| Azure Speech | NOT CONFIGURED (region missing) | - | - | free tier (F0) only |
| Gemini TTS | UNVERIFIED | `gemini-2.5-flash-preview-tts` listed | - | possible Tamil TTS fallback; not tested |

## Storage
| Store | Status | Measured | Notes |
|---|---|---|---|
| SQLite 3.50.4 | **LIVE VERIFIED** | - | temp create/insert/query/delete |
| ChromaDB 1.5.9 | **LIVE VERIFIED** | 0.26-1.15 s | ephemeral client; explicit embeddings from local Ollama `nomic-embed-text`; `patient_id`+`deleted` filter excluded the other patient's memory. Default embedding function downloads an ONNX model on first use (already cached here); we pass embeddings explicitly |
| Neo4j AuraDB | **LIVE VERIFIED** | 0.90 s | read-only `RETURN 1`; no nodes created |

## Python 3.13.6 dependency compatibility
Checked in an isolated scratch venv (project venv unchanged).
| Package | Version | Status |
|---|---|---|
| LangGraph | 1.2.25 | VERIFIED INSTALLED (StateGraph compiled and invoked) |
| LangChain Core | 1.9.1 | VERIFIED INSTALLED (message object created) |
| ChromaDB | 1.5.9 | VERIFIED INSTALLED (add + filtered query) |
| Neo4j driver | 6.4.1 | VERIFIED INSTALLED (live RETURN 1) |
| Faster-Whisper | 1.2.1 (CTranslate2 4.9.2) | VERIFIED INSTALLED (import; CUDA count = 1; no model run) |
| Edge-TTS | 7.4.2 | VERIFIED INSTALLED (live synthesis) |
| PyYAML / Pydantic / HTTPX | 6.0.4 / 2.14.4 / 0.29.0 | VERIFIED INSTALLED |

No incompatibility found; **no Python downgrade needed**.

## Recommended priority (configurable; no paid fallback)
| Capability | Primary | Verified fallback | Final |
|---|---|---|---|
| LLM | Groq `qwen/qwen3.8-27b` | Gemini `gemini-2.5-flash` (preferred for Tamil quality; consider as primary for `ta`) | mock / static safe reply → `PROVIDER_UNAVAILABLE` |
| LLM (unverified extras) | - | OpenRouter `:free` (rate-limited), Ollama (English only) | - |
| STT | Sarvam (exact Tamil in test) | Groq `whisper-large-v3-turbo` (verified; one Tamil letter error) | mock → `PROVIDER_UNAVAILABLE` |
| TTS | Sarvam Bulbul `bulbul:v3` | Edge-TTS `ta-IN-PallaviNeural` / `en-IN-NeerjaNeural` (verified, experimental) | mock audio → `PROVIDER_UNAVAILABLE` |
| Semantic memory | ChromaDB + Ollama `nomic-embed-text` | in-memory store | - |
| Graph memory | Neo4j AuraDB (verified, keep `GRAPH_MEMORY_ENABLED=false` by default) | disabled | - |

Suggested `.env` values for F05 live runs (keep `MOCK_MODE=true` for tests):
`LLM_PROVIDER=groq`, `LLM_MODEL=qwen/qwen3.8-27b`, `LLM_FALLBACK_PROVIDERS=gemini`,
`STT_PROVIDER=sarvam`, `TTS_PROVIDER=sarvam`, `TTS_MODEL=bulbul:v3`
(fallbacks: Groq Whisper for STT, Edge-TTS for TTS).

Policies: 429/5xx/timeout → next provider in `LLM_FALLBACK_PROVIDERS`, max 1
retry each; auth errors are not retried and are reported; only listed providers
are used; every provider must stay on its free tier (no billing enabled).

## Free-usage conditions
- Verified free without an account: Ollama, Edge-TTS, SQLite, ChromaDB.
- Verified working with the supplied free keys: Groq, Gemini, Sarvam (STT + TTS), Neo4j AuraDB.
- OpenRouter `:free`: works but rate-limited after one request in this test.
- **Not verified**: exact quotas/rate limits and billing status of each account
  (no console access in F04). Confirm in each provider console that billing is
  disabled and record limits here.
