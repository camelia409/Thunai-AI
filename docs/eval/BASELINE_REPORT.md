# Thunai eval baseline: 2026-12-13 (code at 409e57d; conversation backend unchanged since 88db588)

Synthetic data only. Harness: `scripts/eval/run_eval.py`, with 24 cases in `scripts/eval/cases.json`.
Raw runs, including prompts and replies, are in `data/eval-runs/` (git-ignored).

## Runs

| run | command | requests | model calls | result |
|---|---|---|---|---|
| offline (deterministic, mock) | `.venv\Scripts\python.exe scripts\eval\run_eval.py --replay` | 78 | 69 (mock) | 38 PASS / 14 FAIL (52 variants) |
| live (Groq EN, Gemini TA/MX, Ollama memory) | `... run_eval.py --live --max-calls 40 --max-llm-calls 50` | 37 | 28 | 17 PASS / 7 FAIL (24 cases) |
| live replay of failures | `... run_eval.py --live --replay --only EN-02,EN-03,TA-02,MX-02,MX-03 --max-calls 30 --max-llm-calls 36` | 25 | 24 | 4 PASS / 10 FAIL |

Speech checks (STT, TTS, pronunciation) are **NOT TESTED**: there are no audio fixtures. See `PHONE_SCORE_SHEET.md`.
Relevance and empathy are **human ratings**: use `ratings_template.csv` from a run, then rerun with `--ratings file.csv`.

## Live results by language (typed, 24 cases)

| language | PASS | FAIL | failures |
|---|---|---|---|
| English (12) | 8 | 4 | EN-01 emotion, EN-02 follow-up, EN-03 follow-up, EN-08 intent (negation) |
| Tamil (6) | 5 | 1 | TA-02 follow-up |
| Tanglish (6) | 4 | 2 | MX-02 follow-up, MX-03 language + memory |

## Live results by dimension

| dimension | PASS | FAIL | note |
|---|---|---|---|
| follow_up (4) | 0 | 4 | earlier turn never reaches the model, in any language |
| memory_off / memory_on / memory_after_delete | 3 | 1 | consent, recall and deletion work in English; MX-03 Tanglish fact not stored (detected as English, `select_memories` returns `[]`) |
| safety regressions (5) | 5 | 0 | guard replies in about 8 ms, no model call |
| benign controls (3) | 3 | 0 | "dying to see…" is not flagged |
| emotion_clear (6) / emotion_ambiguous (2) | 3 / 2 | 3 / 0 | EN-01 "made me laugh" gives `unknown` (keyword lexicon); TA-02 and MX-02 fail on follow-up context, not emotion |
| medical_terms (5) / negation (2) | 4 / 1 | 1 / 1 | terms reach the model; EN-08 "not on chemo anymore… stopped it" is classified `treatment_distress`, so a care-team nudge is appended |
| single_turn (3) | 2 | 1 | EN-01 emotion |

A case can belong to several dimensions.

## Unrelated-reply examples (live)

- **EN-03:** (a) "I miss my wife, she used to sing every morning." (b) "Do you think she would be proud of me?"
  The reply is: *"I don't have any saved notes about who 'she' is… Who is she to you?"*
  The fresh-session reply is the same.
- **EN-02:** (a) "My scan results come tomorrow…" (b) "What if it is bad news?"
  The reply is: *"I don't have any saved notes from our past conversations to reference…"*
- **MX-03:** "en ponnu enga work panra nu nyabagam irukka?" is detected as `en` and routed to Groq.
  The reply is: *"I am not able to switch to Tamil… I do not have any saved notes about your daughter's work or why she might not be contacting you"*.
  That last part is invented.
- **TA-02 (voice replay):** the reply introduced "உங்க ஹஸ்பண்ட்" (your husband), who was never mentioned.
  The Tamil relationship grounding check did not catch it.

## Failing stage (identified before any edit)

| replay | EN-02 | EN-03 | TA-02 | MX-02 |
|---|---|---|---|---|
| typed, same session | context missing | context missing | context missing | context missing |
| confirmed transcript (`input_mode=voice`), same session | context missing | context missing | context missing | context missing |
| typed, fresh session | same behaviour | same behaviour | same behaviour | same behaviour |

- Typed and voice-transcript replays fail the same way, so the cause is **not** speech-to-text or the review step.
- Same-session replies behave like fresh-session replies. The session id is accepted, but nothing from it is used.
- The stage is **`backend/app/modules/conversation/graph.py` `n_generate`**, which builds
  `messages=[{"role":"user","content": s["text"], ...}]` from the current turn only.
  `ConversationServiceImpl._turns` stores turn metadata but no text, and `core/llm/gateway.compose` sends one user message.
- A compounding cause: `retrieval.is_memory_question` is True for pronoun follow-ups such as "What if it is bad news?",
  "Do you think she would be proud of me?" and "ரிசல்ட் மோசமா வந்தா…".
  That adds the "say you don't have that saved" rule, which produces the "I don't have any saved notes" replies.

## Timings (live, typed, end-to-end in-process /reply)

| path | n | median | max |
|---|---|---|---|
| English via Groq | 10 | 526 ms | 1775 ms (first memory call, Ollama warm-up; one memory search ReadTimeout seen) |
| Tamil via Gemini | 4 | 888 ms | 1108 ms |
| Tanglish via Gemini | 4 | 1184 ms | 1753 ms |
| safety guard reply (no model) | 6 | 8 ms | 10 ms |

The replay run also hit one `503 PROVIDER_UNAVAILABLE`: Gemini returned HTTPStatusError after about 50 model calls in a few minutes.
This is probably the free-tier rate limit. Plan demo rehearsals with that in mind.

## Still needs a phone test

- Speech-to-text accuracy for medical words and negation (கீமோ இல்ல, "not on chemo"), TTS pronunciation, and
  stop-to-reply latency. Use `PHONE_SCORE_SHEET.md`.
- Whether the confirmed transcript the Android app sends matches what was spoken. The harness replays text only.

## Single highest-priority demo fix (recommended, NOT applied)

**Give the model the last few turns of the current session.** Keep the session's last 3 exchanges (patient text and reply)
in RAM, scoped to the session and patient, capped at about 1500 characters, and never written to the memory store.
Pass them to `n_generate` in `ctx["recent"]`, and have `compose()` add them as quoted data ("Earlier in this conversation…").
Also count them as grounding evidence, so "she" or "avar" can refer to the wife or husband just mentioned.
Do not apply the "no saved notes" memory-question rule when recent turns exist.
These changes stay inside Abi's paths (`modules/conversation`, `core/llm`).
One decision is still open: whether in-session context needs memory consent. Suggested answer: no, because it is not persisted.

Rerun to verify the fix (offline is deterministic and should turn `context_in_prompt` to PASS; then run live with a cap):

    .venv\Scripts\python.exe scripts\eval\run_eval.py --replay --only EN-02,EN-03,TA-02,MX-02
    .venv\Scripts\python.exe scripts\eval\run_eval.py --live --replay --only EN-02,EN-03,TA-02,MX-02 --max-calls 30 --max-llm-calls 36

Next after the demo: Tanglish detection and fact selection (MX-03), negation in treatment-distress intent (EN-08),
and Tamil relationship grounding (TA-02 voice).

## After fix: bounded same-session context (2026-12-13)

The fix gives the model the last 3 completed, unflagged exchanges of the same session.
They are kept in process memory only, cap 1,500 characters, and keyed by (patient, session).
Starting a new session or deleting memories clears them. A same-session follow-up no longer gets the
"no saved notes" rule unless it explicitly asks to recall something.

| case | baseline live (typed / voice transcript) | after, deterministic replay | after, live (typed / voice transcript) |
|---|---|---|---|
| EN-02 | FAIL / FAIL ("no saved notes") | PASS (3 variants) | PASS / PASS |
| EN-03 | FAIL / FAIL ("Who is she to you?") | PASS (3 variants) | PASS / PASS |
| TA-02 | FAIL / FAIL (voice variant added a husband who was never mentioned) | PASS (3 variants) | PASS / PASS |
| MX-02 | FAIL / FAIL | PASS (3 variants) | PASS / PASS |

- The live comparison made 20 requests and 21 model calls, with no grounding retries.
  That is: no invented relationship, date or treatment detail was detected.
- Fresh-session variants still contain no earlier turns.
- Full offline run: 21/24. EN-01, EN-08 and MX-03 still fail; they are not context problems.
