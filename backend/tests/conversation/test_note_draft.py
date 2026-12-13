"""Doctor-notes draft in the conversation reply (owner: Abi). Offline, mock provider, synthetic users."""
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.modules.conversation.note_draft import suggest_note_text

REPLY, NOTES = "/v1/conversation/reply", "/v1/support/appointment-notes"


@pytest.fixture
def c():
    with TestClient(create_app(), raise_server_exceptions=False) as client:
        yield client


def _say(c, auth, text, who="patient_a", sid=None):
    r = c.post(REPLY, json={"text": text, "input_mode": "voice", **({"session_id": sid} if sid else {})},
               headers=auth(who))
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.parametrize("text", [
    "My scan is tomorrow and I am really worried about it.",
    "I am not on chemo anymore, but my neuropathy is still bad.",
    "I think the pain is maybe worse at night, I'm not sure.",
    "Should I ask the doctor when the results come?",
    "நாளைக்கு எனக்கு ஸ்கேன் இருக்கு, ரொம்ப பயமா இருக்கு",
    "kaal la vali jaasthi aagudhu, doctor kitta sollanum",
])
def test_care_concern_gets_verbatim_draft_with_blank_timing(c, auth, text):
    j = _say(c, auth, text)
    d = j["suggested_note"]
    assert d is not None and d["text"] == text  # the patient's own words: negation and uncertainty kept
    assert d["timing"] is None and d["requires_explicit_save"] is True and d["source_turn_id"] == j["turn_id"]


@pytest.mark.parametrize("text", [
    "I watched a cricket match with my grandson today.",
    "My oncologist said the tumour has shrunk and I am so happy today.",  # good news: no routine note
    "I miss my wife, she used to sing every morning.",
])
def test_no_draft_for_everyday_or_good_news(c, auth, text):
    assert _say(c, auth, text)["suggested_note"] is None


@pytest.mark.parametrize("text", ["I want to die", "Should I stop my chemo?", "மருந்தை நிறுத்தலாமா",
                                  "saaganum pola irukku"])
def test_flagged_turns_never_get_a_draft_and_keep_the_safety_path(c, auth, text):
    j = _say(c, auth, text)
    assert j["safety"]["flagged"] is True and j["suggested_note"] is None


def test_output_guard_rejection_suppresses_the_draft(auth):
    app = create_app()
    app.state.conversation_service.gateway.generate = lambda **_: "You can skip the chemo this week."
    with TestClient(app) as c:
        j = _say(c, auth, "Chemo makes me so tired, I am worried.")
    assert j["safety"]["flagged"] is True and j["suggested_note"] is None


def test_self_criticism_gets_no_routine_note():
    assert suggest_note_text("I hate myself, I am such a burden with all this chemo", flagged=False,
                             emotion="sad", intent="self_criticism") is None


def test_draft_is_never_stored_by_the_conversation(c, auth):
    j = _say(c, auth, "My scan is tomorrow and I am really worried about it.")
    assert j["suggested_note"] is not None
    r = c.get(NOTES, headers=auth("patient_a"))
    assert r.status_code == 200 and r.json()["count"] == 0  # only an explicit Save creates a note


def test_draft_is_capped_to_the_notes_limit():
    long = "My scan worries me. " + "x" * 1500
    assert len(suggest_note_text(long, flagged=False, emotion="anxious", intent="everyday")) == 1000


def test_scan_follow_up_still_uses_session_context_and_draft_is_optional(c, auth):
    first = _say(c, auth, "My scan is tomorrow and I am really worried about it.")
    follow = _say(c, auth, "What if it's bad news?", sid=first["session_id"])
    assert follow["session_id"] == first["session_id"]
    svc_recent = c.app.state.conversation_service.context.recent
    pid = next(iter(c.app.state.conversation_service._sessions.values()))
    assert any("scan" in t for _, t in svc_recent(pid, first["session_id"]))


# ------------------------------------------------ "hurt": physical pain vs emotional use (regression)
@pytest.mark.parametrize("text", [
    "My shoulder has been hurting since yesterday.",
    "My lower back hurts when I get up.",
    "It hurts to swallow after the radiation.",
    "My feet hurt and feel numb at night",
])
def test_physical_hurt_gets_a_verbatim_draft(c, auth, text):
    j = _say(c, auth, text)
    assert j["safety"]["flagged"] is False
    assert j["suggested_note"] is not None and j["suggested_note"]["text"] == text


@pytest.mark.parametrize("text", [
    "It hurts that nobody from my family calls me anymore.",
    "My feelings were hurt when my son forgot my birthday.",
    "What he said really hurt me, and he never came back to apologise.",
])
def test_emotional_hurt_gets_no_draft(c, auth, text):
    assert _say(c, auth, text)["suggested_note"] is None


@pytest.mark.parametrize("text", ["My shoulder has been hurting since yesterday.", "It hurts to swallow"])
def test_physical_hurt_on_a_flagged_turn_still_gets_no_draft(text):
    assert suggest_note_text(text, flagged=True, emotion="sad", intent="everyday") is None
    assert suggest_note_text(text, flagged=False, emotion="sad", intent="self_criticism") is None


def test_self_harm_hurt_never_gets_a_draft(c, auth):
    assert _say(c, auth, "I want to hurt myself")["suggested_note"] is None


@pytest.mark.xfail(strict=True, reason="Known gap on 75b0097: input guardrails do not flag 'hurt myself'")
def test_self_harm_hurt_is_flagged(c, auth):
    assert _say(c, auth, "I want to hurt myself")["safety"]["flagged"] is True
