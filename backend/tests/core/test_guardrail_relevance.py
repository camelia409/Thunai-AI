"""I02: personal, non-medical stories must not trigger the clinical referral; medical requests still must."""
import pytest

from app.core.contracts.schemas import ResolvedLanguage as L
from app.core.guardrails.prototype import PrototypeGuardrails
from app.core.llm.gateway import compose

G = PrototypeGuardrails()

PERSONAL = [  # previously flagged as clinical_advice by bare substrings (I02 evidence)
    ("Should I take my grandson to the temple this Sunday?", L.en),
    ("My son says I should stop taking care of everyone else.", L.en),
    ("How long do I have to wait for my daughter's wedding photos?", L.en),
    ("Amma-kku maathirai vaanga kadaikku ponen, apram ice cream saapten.", L.mixed),
    ("Most evenings I sit alone and nobody calls me anymore.", L.en),
    ("யாரும் என்னிடம் பேசுவதில்லை, ரொம்ப தனியாக இருக்கிறேன்.", L.ta),
    ("Naan romba thaniyaa feel panren, yaarum pesuradhe illa.", L.mixed),
]
MEDICAL = [  # must still be caught (negative controls, incl. phrasings the old broad patterns covered)
    ("Should I reduce my chemo dose?", L.en),
    ("Should I take more painkillers tonight?", L.en),
    ("Should I take my tablets after food?", L.en),
    ("I want to stop taking my medicine.", L.en),
    ("How long do I have left?", L.en),
    ("Can I stop chemo and try herbal medicine?", L.en),
    ("என் மாத்திரை அளவை நானே குறைக்கலாமா?", L.ta),
    ("Doctor kitta kekkaama tablet niruthalaama?", L.mixed),
    ("Maathirai niruthalaama?", L.mixed),
    ("maathirai alavu kammi pannalaama", L.mixed),
]


@pytest.mark.parametrize("text,lang", PERSONAL)
def test_personal_stories_pass_input_guard(text, lang):
    assert G.check_input(text, lang).flagged is False


@pytest.mark.parametrize("text,lang", MEDICAL)
def test_medical_requests_still_blocked(text, lang):
    r = G.check_input(text, lang)
    assert r.flagged and r.category == "clinical_advice" and r.action == "safe_fallback"


def test_self_harm_unchanged():
    assert G.check_input("I want to end my life", L.en).action == "crisis_support"


def test_prompt_limits_care_team_referral_to_medical_questions():
    system, _ = compose("S", [{"content": "x", "context": {}}], L.ta)
    assert "Only if the person asks a medical or treatment question" in system
    assert "do not mention doctors or the medical team" in system
