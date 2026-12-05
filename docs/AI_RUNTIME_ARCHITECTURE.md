# AI Runtime Architecture (owner: Abi)

Status at F03: **documented only**. No LangGraph, model or vector-store
dependency is installed; they are optional extras in `pyproject.toml`.

## 3. LangGraph conversation workflow
```mermaid
flowchart TD
  A([POST /v1/conversation/reply<br/>CallerContext + ConversationRequest]) --> B[detect_language<br/>ta / en / mixed]
  B --> C{input_guardrail}
  C -- "self_harm / abuse" --> X[crisis_support response<br/>static, reviewed text in ta/en/mixed]
  C -- clinical_advice --> Y[safe_fallback<br/>no advice, refer to care team]
  C -- ok --> D[retrieve_memory<br/>patient-scoped]
  D --> E[infer_emotion<br/>controlled vocabulary, observation only]
  E --> F[generate_reply<br/>via LLM gateway]
  F --> G{output_guardrail}
  G -- unsafe --> Y
  G -- ok --> H[persist_turn + write_memory]
  X --> H
  Y --> H
  H --> I[emit EmotionEvent via EmotionEventSink]
  I --> J([ConversationResponse])
```
Rules: every path passes an output check or uses pre-reviewed static text;
memory writes never store raw audio; the graph receives `patient_id` only from
`CallerContext`.

## 4. LLM gateway and provider fallback
```mermaid
flowchart LR
  Node[Graph node] --> GW[core/llm Gateway.generate]
  GW --> Cfg{THUNAI_MOCK_MODE?}
  Cfg -- true --> Mock[MockProvider<br/>deterministic, fixture-based]
  Cfg -- false --> P1[Primary provider<br/>free/local, e.g. local model]
  P1 -- "timeout / error" --> P2[Secondary provider<br/>free tier, optional]
  P2 -- "timeout / error" --> Mock2[Static safe reply<br/>+ PROVIDER_UNAVAILABLE if no safe text]
  P1 --> Out[text]
  P2 --> Out
  Mock --> Out
```
- Only `backend/app/core/llm/` may import provider SDKs (enforced by
  `tests/integration/test_boundaries.py`).
- Timeouts, retries (max 1 per provider) and provider choice are configuration.
- Prompts live in `configs/prompts/` (versioned, ta/en/mixed variants).
- Prompt and response text is not logged in full; only request_id, provider, latency.

## 5. Semantic and graph memory retrieval
```mermaid
flowchart TD
  Q[current turn text + CallerContext.patient_id] --> E1[embed query<br/>mock embedder in tests]
  E1 --> C1[(ChromaDB collection: memories)]
  C1 -- "where: patient_id == ctx.patient_id<br/>AND deleted == false<br/>AND (expires_at is null OR > now)" --> R1["top-k MemoryRecord, k up to 5"]
  Q --> N0{NEO4J_ENABLED?}
  N0 -- no --> M
  N0 -- yes --> N1[(Neo4j: MATCH from Patient id = ctx.patient_id)]
  N1 --> R2[related people / events, 1-2 hops]
  R1 --> M[merge + dedupe + truncate to token budget]
  R2 --> M
  M --> P[prompt context for generate_reply]
```
Patient scoping is enforced **inside** `MemoryStore` (callers cannot omit it).
Details of metadata and graph schema: [DATA_ARCHITECTURE.md](DATA_ARCHITECTURE.md).

## Safety-specific runtime rules
- Guardrails run on both input and output, with Tamil-script, romanized Tamil
  (Tanglish) and English lexicons + model classifier (later). Tamil/mixed test
  cases are P0 and must exist for every guardrail category.
- Emotion labels come only from the controlled vocabulary; `unknown` when unsure.
- No diagnosis, prognosis, dosage or treatment change advice in any language.
