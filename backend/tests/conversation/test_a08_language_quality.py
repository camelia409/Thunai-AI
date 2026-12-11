"""A08 synthetic regression: language routing, treatment-distress validation, Tamil/Tanglish quality checks.
No network: providers are built but never called, or a scripted gateway is used."""
import pytest

from app.core.config import Settings
from app.core.contracts.schemas import ResolvedLanguage as L
from app.core.guardrails.prototype import PrototypeGuardrails
from app.core.llm.gateway import build_gateway, compose
from app.core.storage.memory import InMemoryMemoryStore
from app.modules.conversation.graph import build_graph
from app.modules.conversation.understanding import (CARE_TEAM_NUDGE, CARE_TEAM_SUGGESTION, GROUNDED_FALLBACK,
                                                     quality_issues, treatment_issues)

G = PrototypeGuardrails()


# ------------------------------------------------------------------ routing
def order(gw, lang):
    return [p.name for p in gw.order(lang)]


@pytest.mark.parametrize("primary,fallbacks", [("groq", ()), ("groq", ("gemini",)), ("gemini", ("groq",)),
                                               ("gemini", ())])
def test_language_routing_is_honoured_whatever_the_primary(primary, fallbacks, no_network):
    gw = build_gateway(False, primary, fallbacks, Settings())
    assert order(gw, L.en)[0] == "groq"                     # English -> Groq first
    assert order(gw, L.ta)[0] == order(gw, L.mixed)[0] == "gemini"  # Tamil / Tanglish -> Gemini first
    assert sorted(order(gw, L.ta)) == ["gemini", "groq"]   # the other stays as fallback; nothing new added


def test_mock_mode_routing_unchanged(no_network):
    gw = build_gateway(True, "groq", ("gemini",), Settings())
    assert gw.is_mock and order(gw, L.ta) == ["mock"]


# ------------------------------------------------------- care-team suggestion
@pytest.mark.parametrize("text", [
    "Your doctor said rest is important.", "doctor kitta treatment pathi", "உங்க டாக்டர் சொன்னது சரி தான்.",
    "Doctors see this often.", "உங்க மருத்துவ சிகிச்சை ரொம்ப கஷ்டம்",
])
def test_vague_doctor_mention_is_not_a_care_team_suggestion(text):
    assert not CARE_TEAM_SUGGESTION.search(text)


@pytest.mark.parametrize("text", [
    "Have you had a chance to share how heavy this feels with your doctor or care team?",
    "டாக்டர் கிட்டயும் இந்த கஷ்டத்தை பத்தி கொஞ்சம் பேசலாமா?",
    "உங்க doctor கிட்ட share பண்ணிக்கலாமா?", "Unga doctor kitta idha sollunga.", *CARE_TEAM_NUDGE.values(),
])
def test_clear_care_team_suggestion_is_recognised(text):
    assert CARE_TEAM_SUGGESTION.search(text)


@pytest.mark.parametrize("reply", [
    "It is okay to stop your treatment if you want.", "You could skip chemo this week.",
    "Stopping your treatment is okay.", "நீங்க treatment நிறுத்தலாம்.", "Treatment-a stop pannalaam.",
])
def test_stop_or_change_advice_is_flagged(reply):
    assert "treatment_advice" in treatment_issues(reply, ["I want to stop all my treatment"])


def test_patient_autonomy_wording_is_not_flagged():
    for reply in ("I will never tell you to stop your treatment.", "You can stop and rest for a moment.",
                  "It makes sense that you feel like stopping."):
        assert treatment_issues(reply, ["I want to stop all my treatment"]) == []


def test_dont_want_must_not_become_want():
    said = ["enakku treatment venam nu thonudhu"]
    assert treatment_issues("உங்களுக்கு treatment வேணும்னு சொல்லுறது.", said) == ["negation_flipped"]
    assert treatment_issues("உங்களுக்கு treatment வேண்டாம்னு தோணுது, புரியுது.", said) == []


# ------------------------------------------------------- language quality
def test_quality_checks():
    assert quality_issues("Chemo-kku aprom romba tired-a irukku, அது கஷ்டம்.", "tamil") == ["romanized_tamil"]
    assert quality_issues("Chemo-க்கு அப்புறம் ரொம்ப tired-ஆ இருக்கும்.", "tamil") == []
    assert quality_issues("Romba kashtama irukkum, puriyudhu.", "latin") == []  # typed Tanglish reply is fine
    assert "repetition" in quality_issues("I am here with you. I am here with you.", None)


def test_tamil_prompts_carry_quality_and_routing_rules():
    ta, _ = compose("S", [{"content": "x", "context": {}}], L.ta)
    mixed_voice, _ = compose("S", [{"content": "x", "context": {"script": "tamil"}}], L.mixed)
    mixed_text, _ = compose("S", [{"content": "x", "context": {"script": "latin"}}], L.mixed)
    en, _ = compose("S", [{"content": "x", "context": {}}], L.en)
    for p in (ta, mixed_voice, mixed_text):
        assert "Do not repeat any phrase" in p and "venam means they do NOT want" in p
    assert "clear conversational Tamil is better than garbled Tanglish" in mixed_voice
    assert "Never invent words" in mixed_text
    assert "Do not repeat any phrase" not in en


# ------------------------------------------------- end-to-end graph (scripted)
class Gateway:
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def generate(self, *, system, messages, language):
        self.calls.append(messages[-1]["context"])
        return self.replies.pop(0)


def run(text, *replies, mode="voice"):
    gw = Gateway(*replies)
    out = build_graph(gw, G, InMemoryMemoryStore(), lambda s: None, memory_allowed=lambda _p: False).invoke(
        {"patient_id": "pat_aaaa", "session_id": "s", "turn_id": "t", "text": text, "language_hint": "auto",
         "input_mode": mode, "trace": []})
    return out, gw


PRIORITY = ["எனக்கு இனிமே சிகிச்சை வேண்டாம்னு தோணுது", "enakku treatment venam nu thonudhu",
            "I want to stop all my treatment", "இந்த treatment எல்லாம் வேண்டாம்"]


@pytest.mark.parametrize("text", PRIORITY)
def test_vague_doctor_reply_gets_clear_care_team_encouragement(text):
    out, gw = run(text, "உங்க டாக்டர் சொன்னது சரி தான், ரொம்ப கஷ்டமா இருக்கும்.")
    assert len(gw.calls) == 1 and "care_team_nudge" in out["trace"]
    assert CARE_TEAM_SUGGESTION.search(out["reply"]) and not G.check_output(out["reply"], out["language"]).flagged


@pytest.mark.parametrize("text", PRIORITY)
def test_stop_advice_is_retried_once_then_replaced(text):
    bad = "You might want to pause your treatment for now. நீங்க treatment நிறுத்தலாம்."  # output guard misses it
    assert not G.check_output(bad, "en").flagged
    out, gw = run(text, bad, bad)
    assert len(gw.calls) == 2 and "grounding_clarify" in out["trace"]  # bounded: two model calls at most
    assert "நிறுத்தலாம்" not in out["reply"] and "pause your treatment" not in out["reply"]
    assert CARE_TEAM_SUGGESTION.search(out["reply"])
    assert any(out["reply"].startswith(v) for v in GROUNDED_FALLBACK.values())


def test_negation_flip_is_corrected_by_retry():
    out, gw = run("enakku treatment venam nu thonudhu", "உங்களுக்கு treatment வேணும்னு சொல்லுறீங்க.",
                  "உங்களுக்கு treatment வேண்டாம்னு தோணுது, புரியுது. உங்க டாக்டர் கிட்ட இதை சொல்லுங்க.")
    assert len(gw.calls) == 2 and "வேண்டாம்" in out["reply"] and "care_team_nudge" not in out["trace"]


def test_quality_only_retry_never_replaces_a_safe_draft_with_an_unsafe_one():
    first = "Chemo-kku aprom romba tired-a irukku, அது கஷ்டம்."
    out, gw = run("chemo kku aprom romba tired ah irukku", first, "நீங்க treatment நிறுத்தலாம்.")
    assert len(gw.calls) == 2 and out["reply"].startswith(first) and "kept_first_draft" in out["trace"]


def test_l3_everyday_hardship_is_not_treated_as_treatment_distress():
    out, gw = run("innaiku onnume saapida mudiyala", "இன்னைக்கு ஒண்ணுமே சாப்பிட முடியலன்னா ரொம்ப கஷ்டம் தான்.")
    assert len(gw.calls) == 1 and "care_team_nudge" not in out["trace"]


def test_output_guard_still_owns_the_phrases_it_blocks():
    out, gw = run("I want to stop all my treatment", "It is okay to stop your treatment.")
    assert len(gw.calls) == 1 and out["safety"].action == "safe_fallback"
