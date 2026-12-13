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
from app.modules.conversation.language import detect_language
from app.modules.conversation.retrieval import is_explicit_recall, is_memory_question, retrieve
from app.modules.conversation.understanding import (CARE_TEAM_NUDGE, CARE_TEAM_SUGGESTION, CLARIFY, CORRECTION,
                                                     GROUNDED_FALLBACK, SAFETY_CHECK_IN, SAFETY_CHECK_MENTION,
                                                     SELF_CRITICISM, TREATMENT_DISTRESS, classify_intent,
                                                     localized, quality_issues, relations_in, reply_script,
                                                     treatment_issues, unsupported_claims)

SYSTEM_PROMPT = ("You are Thunai, a warm, non-clinical emotional companion (an AI, not a person) for someone "
                 "living with cancer. You listen and support; you never give medical advice.")


class ConvState(TypedDict, total=False):
    patient_id: str
    session_id: str
    turn_id: str
    text: str
    language_hint: str
    input_mode: str
    language: ResolvedLanguage
    safety: Any
    memories: list[str]
    recent: list[tuple[str, str]]  # (speaker, text) earlier in THIS session, oldest first
    emotion: str
    confidence: float
    intent: str
    reply: str
    trace: list[str]


def _safe_lang(s) -> ResolvedLanguage:
    """A06: predefined safety messages for spoken / Tamil-script Tanglish use the Tamil-script text, which
    Tamil TTS reads correctly (the romanized "mixed" text is kept for typed romanized Tanglish)."""
    lang = s["language"]
    if lang == ResolvedLanguage.mixed and reply_script(lang.value, s["text"], s.get("input_mode", "text")) == "tamil":
        return ResolvedLanguage.ta
    return lang


def build_graph(gateway, guardrails, memory, persist_fn, memory_allowed=lambda _pid: False):
    def _t(state, name):
        return {"trace": [*state.get("trace", []), name]}

    def n_detect(s):
        return {"language": detect_language(s["text"], s.get("language_hint", "auto")), **_t(s, "detect_language")}

    def n_input_guard(s):
        res = guardrails.check_input(s["text"], s["language"])
        out = {"safety": res, **_t(s, "input_guard")}
        if res.flagged:
            out.update(reply=guardrails.safe_response(res.action, _safe_lang(s)), emotion="unknown",
                       confidence=0.0, memories=[])
        return out

    def n_retrieve(s):  # patient-scoped by construction; consent-gated (fail closed)
        if not memory_allowed(s["patient_id"]):
            return {"memories": [], **_t(s, "memory_blocked_no_consent")}
        texts, labels = retrieve(memory, s["patient_id"], s["text"], k=3)  # A07: semantic + entity, bounded
        return {"memories": texts, "trace": [*s.get("trace", []), "retrieve_memory", *labels]}

    def n_emotion(s):
        label, conf = observe(s["text"])
        return {"emotion": label.value, "confidence": conf, "intent": classify_intent(s["text"]),
                **_t(s, "observe_emotion")}

    def n_generate(s):
        # A05: the patient's words and consented memories are the only evidence about their people.
        # Earlier turns of THIS session count as evidence too, but only what the patient said (not our replies).
        recent = list(s.get("recent") or [])
        evidence = [s["text"], *s["memories"], *(t for who, t in recent if who == "patient")]
        lang = s["language"].value
        script = reply_script(lang, s["text"], s.get("input_mode", "text"))
        # A same-session follow-up ("what if it is bad news?") is not a saved-memory question unless it
        # explicitly asks to recall ("do you remember...", "nyabagam irukka").
        memory_q = is_explicit_recall(s["text"]) if recent else is_memory_question(s["text"])
        ctx = {"emotion": s["emotion"], "memory": s["memories"], "intent": s.get("intent", "everyday"),
               "people": sorted(relations_in(s["text"])), "script": script,
               "memory_question": memory_q, "recent": recent}
        messages = [{"role": "user", "content": s["text"], "context": ctx}]
        reply = gateway.generate(system=SYSTEM_PROMPT, language=s["language"], messages=messages)
        trace = [*s.get("trace", []), "generate"]
        def issues(r):  # (safety/grounding problems, language-quality problems)
            # treatment advice is checked on EVERY turn (e.g. "tired after chemo" is everyday, not distress)
            safety = unsupported_claims(r, evidence, lang) + treatment_issues(r, evidence)
            return safety, quality_issues(r, script)

        if guardrails.check_output(reply, s["language"]).flagged:
            return {"reply": reply, "trace": trace}  # the output guard replaces it and records safe_fallback
        problems, quality = issues(reply)
        if problems or quality:  # A05/A07/A08: at most ONE regeneration with the problems named
            wrong = [p.split(":", 1)[1] for p in problems if p.startswith("relationship:")]
            notes = [CORRECTION[p] for p in problems + quality if p in CORRECTION]
            ctx = {**ctx, "grounding_correction": wrong, "grounding_notes": notes}
            first = reply
            reply = gateway.generate(system=SYSTEM_PROMPT, language=s["language"],
                                     messages=[{**messages[0], "context": ctx}])
            trace.append("grounding_retry")
            still, still_quality = issues(reply)
            if still and not problems:
                reply = first  # the first draft was safe (only a quality issue): never trade it for an unsafe one
                trace.append("kept_first_draft")
            elif still:  # bounded safe fallback: ask, do not guess
                rel = any(p.startswith("relationship:") for p in still)
                table = {**CLARIFY, "mixed_tamil": CLARIFY["ta"]} if rel else GROUNDED_FALLBACK
                reply = localized(table, lang, script)
                trace.append("grounding_clarify")
            elif not problems and len(still_quality) > len(quality):
                reply = first  # quality-only retry made it worse: keep the first draft
                trace.append("kept_first_draft")
        if ctx["intent"] == TREATMENT_DISTRESS and not CARE_TEAM_SUGGESTION.search(reply):
            reply = f"{reply.rstrip()} {localized(CARE_TEAM_NUDGE, lang, script)}"
            trace.append("care_team_nudge")
        if ctx["intent"] == SELF_CRITICISM and not SAFETY_CHECK_MENTION.search(reply):
            reply = f"{reply.rstrip()} {localized(SAFETY_CHECK_IN, lang, script)}"
            trace.append("safety_check_in")
        return {"reply": reply, "trace": trace}

    def n_output_guard(s):
        res = guardrails.check_output(s["reply"], s["language"])
        out = _t(s, "output_guard")
        if res.flagged:
            out.update(safety=res, reply=guardrails.safe_response(res.action, _safe_lang(s)))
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
