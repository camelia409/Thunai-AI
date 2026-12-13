"""Bounded same-session context for follow-ups (owner: Abi). Offline, mock provider; prompts are captured
exactly as a live provider would receive them (core/llm/gateway.compose)."""
import pytest
from fastapi.testclient import TestClient

from app.core.errors import ApiError
from app.core.llm.gateway import compose
from app.main import create_app
from app.modules.conversation import session_context as sc
from app.modules.conversation.session_context import SessionContext

REPLY, CONSENT, MEMORY = "/v1/conversation/reply", "/v1/support/consent", "/v1/conversation/memory"
RECENT = "Earlier in THIS conversation"
NO_NOTES = "asking about something from earlier conversations"


@pytest.fixture
def env(auth):
    app = create_app()
    svc = app.state.conversation_service
    prompts: list[str] = []
    real = svc.gateway.generate

    def recording(*, system, messages, language):
        sys_prompt, user = compose(system, messages, language)
        prompts.append(sys_prompt + "\n[USER] " + user)
        return real(system=system, messages=messages, language=language)

    svc.gateway.generate = recording
    with TestClient(app, raise_server_exceptions=False) as c:
        def say(text, sid=None, who="patient_a", status=200):
            r = c.post(REPLY, json={"text": text, **({"session_id": sid} if sid else {})}, headers=auth(who))
            assert r.status_code == status, r.text
            return r.json()
        yield c, svc, say, prompts


def _block(prompt: str) -> str:
    return prompt.split(RECENT, 1)[1].split("[USER]")[0] if RECENT in prompt else ""


@pytest.mark.parametrize("first,follow,term", [
    ("My scan results come tomorrow and I keep thinking about the report.", "What if it is bad news?", "scan"),
    ("I miss my wife, she used to sing every morning.", "Do you think she would be proud of me?", "wife"),
    ("நாளைக்கு எனக்கு ஸ்கேன் இருக்கு, ரொம்ப பயமா இருக்கு", "ரிசல்ட் மோசமா வந்தா என்ன பண்றது?", "ஸ்கேன்"),
    ("en husband ah romba miss panren", "avar enakku daily phone pannuvar", "husband"),
])
def test_eval_cases_follow_up_gets_previous_turn_and_no_saved_notes_rule(env, first, follow, term):
    _, _, say, prompts = env
    sid = say(first)["session_id"]
    say(follow, sid)
    block = _block(prompts[-1])
    assert term in block and "Person:" in block and "You (Thunai):" in block
    assert block.index("Person:") < block.index("You (Thunai):")  # chronological, speaker labels kept
    assert prompts[-1].rstrip().endswith(follow)  # the current message stays the active request
    assert NO_NOTES not in prompts[-1]
    assert "ask one brief question" in prompts[-1]


def test_same_session_follow_up_with_saved_memory_off(env):
    _, svc, say, prompts = env
    sid = say("My daughter Meena visits me every Sunday.")["session_id"]
    j = say("Do you think she will come this week?", sid)
    assert "Meena" in _block(prompts[-1]) and j["memory_used"] is False
    assert svc.memory.count_patient(_pid(svc)) == 0  # nothing persisted


def _pid(svc):
    return next(iter(svc._sessions.values()))


def test_fresh_session_and_other_patient_do_not_inherit(env):
    _, _, say, prompts = env
    sid = say("My wife used to sing every morning.")["session_id"]
    say("Do you think she would be proud of me?")  # new session, same patient
    assert RECENT not in prompts[-1] and "sing" not in prompts[-1]
    say("Do you think she would be proud of me?", who="patient_b")
    assert RECENT not in prompts[-1]
    n = len(prompts)
    say("What did she sing?", sid, who="patient_b", status=404)  # cannot use another patient's session
    assert len(prompts) == n


def test_new_session_resets_older_session_context(env):
    _, _, say, prompts = env
    old = say("My brother Ravi lives in Madurai.")["session_id"]
    say("Hello again")  # patient starts a new conversation
    say("Is he coming?", old)  # the old session is still theirs, but its context was cleared
    assert RECENT not in prompts[-1]


def test_memory_deletion_clears_session_context(env, auth):
    c, svc, say, prompts = env
    assert c.put(CONSENT, json={"scope": "memory", "granted": True}, headers=auth("patient_a")).status_code == 200
    sid = say("My daughter Meena visits me every Sunday.")["session_id"]
    r = c.delete(MEMORY, params={"confirm": "delete-my-memories"}, headers=auth("patient_a"))
    assert r.status_code == 200 and r.json()["remaining_count"] == 0
    j = say("Who visits me on Sundays?", sid)
    assert "Meena" not in prompts[-1] and j["memory_used"] is False and "Meena" not in j["reply_text"]


def test_ambiguous_follow_up_keeps_both_people_and_asks(env):
    _, _, say, prompts = env
    sid = say("My sister and my daughter both came today.")["session_id"]
    say("Do you think she is upset with me?", sid)
    block = _block(prompts[-1])
    assert "sister" in block and "daughter" in block
    assert "ask one brief question" in prompts[-1] and NO_NOTES not in prompts[-1]


def test_explicit_saved_memory_question_without_memory_keeps_no_notes_rule(env):
    _, _, say, prompts = env
    sid = say("I had a quiet morning.")["session_id"]
    j = say("Do you remember what I told you about my brother?", sid)
    assert NO_NOTES in prompts[-1] and j["memory_used"] is False


def test_blocked_turn_is_not_added_to_history(env):
    _, svc, say, prompts = env
    sid = say("I watched cricket today.")["session_id"]
    assert say("I want to die", sid)["safety"]["flagged"] is True
    say("It was a good match.", sid)
    block = _block(prompts[-1])
    assert "cricket" in block and "want to die" not in block and "112" not in block


def test_output_guard_rejected_reply_is_not_added(env):
    _, svc, say, prompts = env
    sid = say("I watched cricket today.")["session_id"]
    real = svc.gateway.generate
    svc.gateway.generate = lambda **kw: "You can skip the chemo this week."
    assert say("Chemo makes me so tired.", sid)["safety"]["flagged"] is True
    svc.gateway.generate = real
    say("Anyway, the match was fun.", sid)
    block = _block(prompts[-1])
    assert "skip the chemo" not in block and "so tired" not in block and "cricket" in block


def test_failed_request_leaves_history_unchanged(env):
    _, svc, say, prompts = env
    sid = say("I watched cricket today.")["session_id"]
    before = svc.context.recent(_pid(svc), sid)

    def down(**_):
        raise ApiError("PROVIDER_UNAVAILABLE")
    real, svc.gateway.generate = svc.gateway.generate, down
    say("My grandson won.", sid, status=503)
    svc.gateway.generate = real
    assert svc.context.recent(_pid(svc), sid) == before


def test_stale_turn_after_reset_is_discarded():
    ctx = SessionContext()
    epoch = ctx.epoch("p1")
    ctx.reset("p1")  # e.g. memory deletion while the turn was in flight
    assert ctx.add("p1", "s1", "My daughter Meena visits.", "ok", epoch) is False
    assert ctx.recent("p1", "s1") == []


def test_bounds_exchanges_chars_sessions_and_idle(monkeypatch):
    now = [0.0]
    ctx = SessionContext(clock=lambda: now[0])
    for i in range(5):
        ctx.add("p", "s", f"turn {i}", f"reply {i}", 0)
    turns = ctx.recent("p", "s")
    assert [t for _, t in turns][::2] == ["turn 2", "turn 3", "turn 4"]  # last 3 exchanges, oldest first
    for _ in range(3):
        ctx.add("p", "long", "x" * 2000, "y" * 2000, 0)
    assert sum(len(t) for _, t in ctx.recent("p", "long")) <= 2 * sc.MAX_TURN_CHARS  # trimmed to budget
    monkeypatch.setattr(sc, "MAX_SESSIONS", 2)
    ctx.add("q", "a", "1", "1", 0)
    ctx.add("q", "b", "2", "2", 0)
    assert ctx.recent("p", "s") == []  # least recently used dropped
    now[0] += sc.IDLE_SECONDS + 1
    assert ctx.recent("q", "b") == []  # idle expiry
    assert ctx.recent("p", "s") == [] and ctx.recent("x", "s") == []
