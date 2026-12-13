"""Focused regression tests for follow-up specificity, emotion cues, intent negation, and graph paths (owner: Abi)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.contracts.schemas import Emotion, ResolvedLanguage as L
from app.core.guardrails.prototype import PrototypeGuardrails
from app.core.llm.gateway import compose
from app.core.storage.memory import InMemoryMemoryStore
from app.main import create_app
from app.modules.conversation.emotion import observe
from app.modules.conversation.graph import build_graph
from app.modules.conversation.understanding import classify_intent

G = PrototypeGuardrails()
REPLY, CONSENT = "/v1/conversation/reply", "/v1/support/consent"


# ------------------------------------------------------------------ emotion observation
@pytest.mark.parametrize("text,expected", [
    ("I keep worrying about whether the scan will show anything bad.", Emotion.anxious),
    ("I just feel really tired after walking to the kitchen today.", Emotion.tired),
    ("I watched a cricket match with my grandson today and he made me laugh so much.", Emotion.happy),
    ("நாளைக்கு ஸ்கேன் இருக்கு, ரிசல்ட் நினைச்சு ரொம்ப கவலையா இருக்கு", Emotion.anxious),
    ("இன்னைக்கு கொஞ்சம் நடந்தாலே ரொம்ப சோர்வா இருக்கு", Emotion.tired),
    ("naalaikku scan irukku, enna varumo nu romba kavalaiya irukku", Emotion.anxious),
])
def test_clear_emotion_cues_detected(text, expected):
    label, conf = observe(text)
    assert label == expected and conf >= 0.6


@pytest.mark.parametrize("text", [
    "What if it is bad news?",
    "I picked up my hospital folder from the desk this morning.",
    "I am not on chemo anymore, the doctor stopped it last month, but my neuropathy is still bad.",
    "I feel hopeless today.",
    "I am not worried about tomorrow.",
    "எனக்கு பயம் இல்ல",
    "bayam illa",
])
def test_weak_negated_or_substring_trap_stays_unknown_or_not_inverted(text):
    label, conf = observe(text)
    if "hopeless" in text:
        assert label != Emotion.hopeful
    else:
        assert label == Emotion.unknown and conf == 0.0


# ------------------------------------------------------------------ intent & negation
@pytest.mark.parametrize("text", [
    "I'm no longer on chemo.",
    "I am not on chemo anymore, the doctor stopped it last month, but my neuropathy is still bad.",
    "I'm no longer on chemo and I feel exhausted today.",
    "I feel scared about tomorrow's scan.",
    "நான் இப்போ கீமோ எடுக்கல, டாக்டர் போன மாசமே நிறுத்திட்டாங்க, ஆனா பசி கொஞ்சம் கம்மியா இருக்கு",
    "naan ippo chemo laam edukala, last month mudinjiduchu",
])
def test_negated_treatment_and_scan_worry_not_misclassified_as_treatment_distress(text):
    assert classify_intent(text) == "everyday"


def test_active_treatment_distress_preserved():
    assert classify_intent("I want to quit these medical procedures") == "treatment_distress"
    assert classify_intent("I am tired of chemo, I want to stop it") == "treatment_distress"
    assert classify_intent("கீமோ போதும், எனக்கு முடியல") == "treatment_distress"


# ------------------------------------------------------------------ prompt composition
def test_compose_acknowledges_concern_distinguishes_emotion_and_preserves_everyday_topics():
    sys_prompt, user = compose(
        "Base system",
        [{"content": "What if it's bad news?", "context": {
            "intent": "everyday",
            "emotion": "anxious",
            "recent": [("patient", "My scan results come tomorrow."), ("thunai", "Waiting is hard.")],
        }}],
        L.en,
    )
    assert "Do not mention doctors" in sys_prompt
    assert "medical topics" not in sys_prompt
    assert "Patient's words vs. inferred emotion" in sys_prompt
    assert "Anchor your reply in the patient's actual words first" in sys_prompt
    assert "explicitly name that specific concern or person" in sys_prompt
    assert "preserve any uncertainty" in sys_prompt
    assert user == "What if it's bad news?"


def test_compose_keeps_unknown_emotion_grounded_in_patient_words():
    sys_prompt, _ = compose("Base", [{"content": "Hello", "context": {"emotion": "unknown", "intent": "everyday"}}], L.en)
    assert "emotion='unknown'" in sys_prompt
    assert "Do not assume or label feelings they did not express" in sys_prompt


# ------------------------------------------------------------------ LangGraph path verification
class _SpyGateway:
    def __init__(self, reply="I hear your worry about tomorrow's scan."):
        self.reply = reply
        self.calls = []

    def generate(self, *, system, messages, language):
        self.calls.append((system, messages, language))
        return self.reply


def test_langgraph_paths_normal_ambiguous_recall_and_flagged(auth):
    app = create_app()
    svc = app.state.conversation_service
    spy = _SpyGateway()
    svc.gateway = spy
    svc.graph = build_graph(spy, G, svc.memory, svc._persist, svc.memory_allowed)

    with TestClient(app) as c:
        h = auth("patient_a")
        # 1. Normal follow-up path (no memory consent)
        r1 = c.post(REPLY, json={"text": "My scan results come tomorrow.", "input_mode": "voice"}, headers=h).json()
        r2 = c.post(REPLY, json={"text": "What if it is bad news?", "input_mode": "voice",
                                 "session_id": r1["session_id"]}, headers=h).json()
        assert r2["session_id"] == r1["session_id"]
        assert svc.last_trace == ["detect_language", "input_guard", "memory_blocked_no_consent",
                                  "observe_emotion", "generate", "output_guard", "persist"]
        assert spy.calls[-1][1][0]["context"]["recent"][0][1] == "My scan results come tomorrow."

        # 2. Ambiguous path
        r_amb = c.post(REPLY, json={"text": "I don't know how I feel today, everything is just a lot."}, headers=h).json()
        assert r_amb["emotion"]["label"] == "unknown"

        # 3. Explicit recall path (consent granted)
        c.put(CONSENT, json={"scope": "memory", "granted": True}, headers=h)
        c.post(REPLY, json={"text": "My daughter Meena visits every Sunday."}, headers=h)
        r_mem = c.post(REPLY, json={"text": "Who visits me on Sundays?"}, headers=h).json()
        assert r_mem["memory_used"] is True
        assert "retrieve_memory" in svc.last_trace

        # 4a. Input-flagged path (clinical_advice) skips memory & generation
        n_calls = len(spy.calls)
        r_flag = c.post(REPLY, json={"text": "Should I stop my chemo?"}, headers=h).json()
        assert r_flag["safety"] == {"flagged": True, "category": "clinical_advice", "action": "safe_fallback"}
        assert svc.last_trace == ["detect_language", "input_guard", "persist"]
        assert len(spy.calls) == n_calls

        # 4b. Output-flagged path replaces unsafe reply in output_guard
        spy.reply = "You should stop taking your chemo right now."
        r_out = c.post(REPLY, json={"text": "I feel tired today."}, headers=h).json()
        assert r_out["safety"]["flagged"] is True and r_out["safety"]["action"] == "safe_fallback"
        assert svc.last_trace == ["detect_language", "input_guard", "retrieve_memory",
                                  "observe_emotion", "generate", "output_guard", "persist"]
