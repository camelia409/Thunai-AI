r"""LangGraph conversation workflow (owner: Abi). Executable prototype.

detect_language -> input_guard -(flagged)-> persist
                              \-(ok)-> retrieve_memory -> observe_emotion -> generate -> output_guard -> persist
"""
from __future__ import annotations

import re
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.core.contracts.schemas import Language, ResolvedLanguage
from app.modules.conversation.emotion import observe

_TAMIL = re.compile(r"[஀-௿]")
_TANGLISH = {"irukku", "romba", "enna", "naan", "ungal", "enakku", "pannalaama", "naalaikku", "kitta",
             "illa", "venum", "theriyala", "pannunga", "sollunga", "tension-aa", "bayama", "kashtama"}
SYSTEM_PROMPT = "Empathetic companion for a person living with cancer. Never give medical advice."


class ConvState(TypedDict, total=False):
    patient_id: str
    session_id: str
    turn_id: str
    text: str
    language_hint: str
    language: ResolvedLanguage
    safety: Any
    memories: list[str]
    emotion: str
    confidence: float
    reply: str
    trace: list[str]


def detect_language(text: str, hint: str) -> ResolvedLanguage:
    if hint and hint != Language.auto.value:
        return ResolvedLanguage(hint)
    if _TAMIL.search(text):
        return ResolvedLanguage.mixed if re.search(r"[A-Za-z]{3,}", text) else ResolvedLanguage.ta
    words = {w.lower() for w in re.findall(r"[A-Za-z\-]+", text)}
    return ResolvedLanguage.mixed if words & _TANGLISH else ResolvedLanguage.en


def build_graph(gateway, guardrails, memory, persist_fn, memory_allowed=lambda _pid: False):
    def _t(state, name):
        return {"trace": [*state.get("trace", []), name]}

    def n_detect(s):
        return {"language": detect_language(s["text"], s.get("language_hint", "auto")), **_t(s, "detect_language")}

    def n_input_guard(s):
        res = guardrails.check_input(s["text"], s["language"])
        out = {"safety": res, **_t(s, "input_guard")}
        if res.flagged:
            out.update(reply=guardrails.safe_response(res.action, s["language"]), emotion="unknown",
                       confidence=0.0, memories=[])
        return out

    def n_retrieve(s):  # patient-scoped by construction; consent-gated (fail closed)
        if not memory_allowed(s["patient_id"]):
            return {"memories": [], **_t(s, "memory_blocked_no_consent")}
        recs = memory.search(s["patient_id"], s["text"], k=3)
        return {"memories": [r.text for r in recs], **_t(s, "retrieve_memory")}

    def n_emotion(s):
        label, conf = observe(s["text"])
        return {"emotion": label.value, "confidence": conf, **_t(s, "observe_emotion")}

    def n_generate(s):
        ctx = {"emotion": s["emotion"], "memory": s["memories"]}
        reply = gateway.generate(system=SYSTEM_PROMPT, language=s["language"],
                                 messages=[{"role": "user", "content": s["text"], "context": ctx}])
        return {"reply": reply, **_t(s, "generate")}

    def n_output_guard(s):
        res = guardrails.check_output(s["reply"], s["language"])
        out = _t(s, "output_guard")
        if res.flagged:
            out.update(safety=res, reply=guardrails.safe_response(res.action, s["language"]))
        return out

    def n_persist(s):
        persist_fn(s)
        return _t(s, "persist")

    g = StateGraph(ConvState)
    for name, fn in [("detect_language", n_detect), ("input_guard", n_input_guard),
                     ("retrieve_memory", n_retrieve), ("observe_emotion", n_emotion),
                     ("generate", n_generate), ("output_guard", n_output_guard), ("persist", n_persist)]:
        g.add_node(name, fn)
    g.add_edge(START, "detect_language")
    g.add_edge("detect_language", "input_guard")
    g.add_conditional_edges("input_guard", lambda s: "persist" if s["safety"].flagged else "retrieve_memory",
                            {"persist": "persist", "retrieve_memory": "retrieve_memory"})
    g.add_edge("retrieve_memory", "observe_emotion")
    g.add_edge("observe_emotion", "generate")
    g.add_edge("generate", "output_guard")
    g.add_edge("output_guard", "persist")
    g.add_edge("persist", END)
    return g.compile()
