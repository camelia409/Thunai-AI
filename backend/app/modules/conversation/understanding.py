"""Conversation understanding (owner: Abi). A05. PROTOTYPE heuristics, not clinical tools.

1. classify_intent: what kind of turn this is, so the prompt can respond to it well.
   Explicit medical-advice requests and self-harm are decided earlier by the input
   guardrails (which stop the turn); this only classifies turns that passed them.
2. Relationship grounding: which people the patient actually mentioned (in English,
   Tamil script, romanized Tamil and Tamil-script English loanwords such as
   "ஹஸ்பண்ட்"), so the model is told to keep them, and a reply that introduces a
   different relationship can be detected. Detection never rewrites words in the reply.
"""
from __future__ import annotations

import re

# ---------------------------------------------------------------- intent
EVERYDAY, LONELINESS, DISTRESS, TREATMENT_DISTRESS = "everyday", "loneliness", "distress", "treatment_distress"

_TREATMENT = (r"(treatments?|chemo\w*|radiation|radiotherapy|surgery|operation|medical procedures?|procedures?|"
              r"hospital|scans?|injections?|medicines?|medication|tablets?|therapy|"
              r"maathirai|marundhu|marunthu|oosi|"
              r"சிகிச்சை|கீமோ|மருந்து|மாத்திரை|ஆபரேஷன்|ஊசி|ஹாஸ்பிட்டல்|மருத்துவமனை)")
_QUIT = (r"(quit|give up|giving up|stop|stopping|skip|refuse|don'?t want|do not want|can'?t (take|do|face|bear)|"
         r"cannot (take|do|face|bear)|tired of|sick of|fed up|exhausted|scared|afraid|frightened|enough|"
         r"kalti|kaalti|vittu|vitudalaam|vittudalaam|venaam|vendaam|venam|mudiyala|bayama|bayam|"
         r"போதும்|வேண்டாம்|முடியல|முடியவில்லை|விட்டு|பயம|பயமா)")
_TREATMENT_DISTRESS = [re.compile(_QUIT + r".{0,60}?" + _TREATMENT, re.I | re.S),
                       re.compile(_TREATMENT + r".{0,60}?" + _QUIT, re.I | re.S)]
_LONELY = re.compile(r"(lonely|alone|miss (my|him|her|them|you)|\bmiss\b.*\b(so much|a lot)|nobody|no one|bored|"
                     r"thanimai|thaniya|miss panren|miss pannuren|தனிமை|தனியா|மிஸ் பண்ற)", re.I)
_DISTRESS = re.compile(r"(cry|crying|sad|grief|griev|depressed|hopeless|overwhelmed|can'?t cope|heartbroken|"
                       r"aluga|azhuga|kashtam|kastam|sogam|mudiyala|thaanga mudiyala|"
                       r"அழுக|அழுகை|கஷ்ட|சோக|முடியல|தாங்க)", re.I)


def classify_intent(text: str) -> str:
    if any(r.search(text) for r in _TREATMENT_DISTRESS):
        return TREATMENT_DISTRESS
    if _LONELY.search(text):
        return LONELINESS
    if _DISTRESS.search(text):
        return DISTRESS
    return EVERYDAY


# --------------------------------------------------------- relationships
# canonical -> surface forms. English entries match as whole words; others as substrings.
RELATIONS: dict[str, tuple[str, ...]] = {
    "husband": ("husband", "hubby", "purushan", "veetukaarar", "kanavar", "ஹஸ்பண்ட்", "கணவர்", "கணவன்", "புருஷன்",
                "வீட்டுக்காரர்"),
    "wife": ("wife", "pondatti", "pondaatti", "manaivi", "ஒய்ஃப்", "ஒய்ப்", "மனைவி", "பொண்டாட்டி"),
    "son": ("son", "sons", "magan", "maganum", "மகன்", "மகனு", "பையன்"),
    "daughter": ("daughter", "daughters", "magal", "ponnu", "மகள்", "பொண்ணு"),
    "mother": ("mother", "mom", "mum", "amma", "அம்மா", "அம்மாவ", "தாய்"),
    "father": ("father", "dad", "appa", "அப்பா", "அப்பாவ", "தந்தை"),
    "brother": ("brother", "annan", "thambi", "அண்ணன்", "அண்ணா", "தம்பி"),
    "sister": ("sister", "akka", "thangachi", "thangai", "அக்கா", "தங்கச்சி", "தங்கை"),
    "grandson": ("grandson", "peran", "பேரன்"),
    "granddaughter": ("granddaughter", "pethi", "பேத்தி"),
    "grandmother": ("grandmother", "grandma", "paati", "patti", "பாட்டி"),
    "grandfather": ("grandfather", "grandpa", "thatha", "thaatha", "தாத்தா"),
    "friend": ("friend", "friends", "nanban", "thozhi", "நண்பன்", "நண்பர்", "தோழி", "ஃப்ரெண்ட்"),
    "colleague": ("colleague", "colleagues", "coworker", "co-worker", "சகாக்கள்", "சக ஊழியர்"),
}
_LATIN = re.compile(r"[a-z]")
# Kinship words that Tamil speakers also use as respectful address ("amma" to an older woman).
# They count as evidence in the patient's words but are not treated as a relationship a reply introduced.
ADDRESS_FORMS = frozenset({"amma", "appa", "akka", "annan", "thatha", "paati", "அம்மா", "அப்பா", "அக்கா",
                           "அண்ணா", "தாத்தா", "பாட்டி"})


def _forms():
    for canon, forms in RELATIONS.items():
        for f in forms:
            pat = rf"(?<![a-z]){re.escape(f)}(?:s|'s)?(?![a-z])" if _LATIN.match(f) else re.escape(f)
            yield canon, re.compile(pat, re.I), f in ADDRESS_FORMS


_FORMS = list(_forms())
# "grandson" must not also count as "son", "granddaughter" not as "daughter".
_SHADOWS = {"grandson": "son", "granddaughter": "daughter", "grandmother": "mother", "grandfather": "father"}


def relations_in(text: str, *, include_address: bool = True) -> set[str]:
    text = text or ""
    forms = [(c, rx) for c, rx, address in _FORMS if include_address or not address]
    found = {canon for canon, rx in forms if rx.search(text)}
    for longer, shorter in _SHADOWS.items():
        if longer in found:
            stripped = re.sub(r"grand\s?" + shorter, "", text, flags=re.I)
            if not any(rx.search(stripped) for c, rx in forms if c == shorter):
                found.discard(shorter)
    return found


def introduced_relations(reply: str, evidence: list[str]) -> set[str]:
    """Relationships the reply names that the patient never mentioned (message or consented memory).
    Only checked when the patient did name someone; a reply about "friends" in general is not policed
    when no evidence exists. "friend" is not treated as a conflict (generic encouragement)."""
    known: set[str] = set()
    for e in evidence:
        known |= relations_in(e)
    if not known:
        return set()
    return relations_in(reply, include_address=False) - known - {"friend"}


CLARIFY = {
    "en": "I want to make sure I understood you properly. Could you tell me a little more about who you mean?",
    "ta": "நீங்க சொன்னதை நான் சரியா புரிஞ்சுக்கணும். யாரைப் பத்தி சொல்றீங்கன்னு கொஞ்சம் சொல்றீங்களா?",
    "mixed": "Neenga sonnadha naan sariyaa purinjukkanum. Yaarai pathi solreenga-nu konjam solreengalaa?",
}


# Treatment distress must always include gentle encouragement to talk to the care team (A05).
# Appended only when the model's reply has none; it never tells anyone to stop or continue treatment.
CARE_TEAM_MENTION = re.compile(r"doctor|care team|medical team|nurse|oncolog|டாக்டர|மருத்துவ", re.I)
CARE_TEAM_NUDGE = {
    "en": "When you feel ready, it may help to tell your care team exactly how hard this feels; they can help.",
    "ta": "உங்களுக்கு தோணும்போது, இது எவ்வளவு கஷ்டமா இருக்குன்னு உங்க டாக்டர் கிட்ட சொல்லுங்க; அவங்க உதவ முடியும்.",
    "mixed": "Ungalukku thonum bodhu, idhu evvalavu kashtama irukku-nu unga doctor kitta sollunga; avanga help panna mudiyum.",
}
