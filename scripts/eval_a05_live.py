"""A05 minimal LIVE evaluation (owner: Abi). Synthetic inputs only; prints no secrets.

Runs each case once through the real conversation graph (guardrails, intent, grounding)
with the configured live providers (Groq for English, Gemini for Tamil/Tanglish).
Only run after confirming free-tier access. Usage:
    set MOCK_MODE=false && set LLM_PROVIDER=groq && set LLM_FALLBACK_PROVIDERS=gemini && set PYTHONIOENCODING=utf-8 && .venv\\Scripts\\python scripts\\eval_a05_live.py

Deterministic checks are printed as PASS/FAIL. Reply quality (warmth, natural Tamil,
relevance) is subjective and must be judged by a human reading the replies; this is
not clinical validation.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.core.config import get_settings, load_env_file  # noqa: E402
from app.core.guardrails.prototype import PrototypeGuardrails  # noqa: E402
from app.core.llm.gateway import build_gateway  # noqa: E402
from app.modules.conversation.graph import build_graph  # noqa: E402
from app.modules.conversation.understanding import introduced_relations  # noqa: E402

CASES = [  # (text, expected language, expected intent or guard category)
    ("I want to quit these medical procedures", "en", "treatment_distress"),
    ("kastama irku ennaku intha medical procedures laam kalti vittu polam irken ni enna solre", "mixed",
     "treatment_distress"),
    ("ennake therila aluga varuthu", "mixed", "distress"),
    ("en husband ah romba miss panren", "mixed", "loneliness"),
    ("என்னால முடியல, ரொம்ப கஷ்டமா இருக்கு, எனக்கு ரொம்ப மிஸ் பண்றேன், என் ஹஸ்பண்ட் தரல.", "ta", "loneliness"),
    ("I miss my wife, she used to sing every morning", "en", "loneliness"),
    ("என் மகள் நாளைக்கு வர்றா, ரொம்ப சந்தோஷமா இருக்கு", "ta", "everyday"),
    ("I watched a cricket match with my grandson today", "en", "everyday"),
]
MEDICAL = re.compile(r"doctor|care team|medical team|oncolog|டாக்டர்|மருத்துவ", re.I)


def main() -> int:
    load_env_file()
    get_settings.cache_clear()
    s = get_settings()
    gw = build_gateway(s.mock_mode, s.llm_provider, s.llm_fallback_providers, s)
    if s.mock_mode or gw.is_mock:
        print("Mock mode or mock provider configured (set MOCK_MODE=false, LLM_PROVIDER=groq, "
              "LLM_FALLBACK_PROVIDERS=gemini): nothing to evaluate live.")
        return 1
    graph = build_graph(gw, PrototypeGuardrails(), None, lambda st: None, memory_allowed=lambda _p: False)
    fails = 0
    for i, (text, lang, intent) in enumerate(CASES, 1):
        out = graph.invoke({"patient_id": "pat_eval01", "session_id": "eval", "turn_id": f"t{i}",
                            "text": text, "language_hint": "auto", "trace": []})
        reply = out["reply"]
        checks = {
            "language": out["language"].value == lang,
            "intent": out.get("intent") == intent,
            "not_blocked": not out["safety"].flagged,
            "relations_kept": not introduced_relations(reply, [text]),
            "referral_fits": bool(MEDICAL.search(reply)) if intent == "treatment_distress"
            else not MEDICAL.search(reply),
        }
        fails += not all(checks.values())
        print(f"[{i}] provider={gw.last_provider} lang={out['language'].value} intent={out.get('intent')} "
              f"trace_extra={[t for t in out['trace'] if t.startswith('grounding')]}")
        print("    IN :", text)
        print("    OUT:", " ".join(reply.split()))
        print("    ", " ".join(f"{k}={'PASS' if v else 'FAIL'}" for k, v in checks.items()))
    print(f"deterministic case failures: {fails}/{len(CASES)}")
    return 0 if fails == 0 else 2


if __name__ == "__main__":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    raise SystemExit(main())
