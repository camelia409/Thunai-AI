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

from app.core.guardrails.normalize import phrase, skeleton

# ---------------------------------------------------------------- intent
EVERYDAY, LONELINESS, DISTRESS, TREATMENT_DISTRESS = "everyday", "loneliness", "distress", "treatment_distress"
# A06: self-criticism / self-hatred ("I hate myself"). Serious distress that deserves a gentle safety
# check-in, but NOT an emergency by itself. Explicit self-harm intent is decided earlier by the input
# guardrails (crisis_support) and never reaches this classifier.
SELF_CRITICISM = "self_criticism"
_SELF_CRITICISM_PHRASES = [phrase(p) for p in (
    "hate myself", "i am worthless", "i am useless", "i am a burden", "i am a failure", "nobody needs me",
    "no one needs me", "everyone would be better without me", "i am nothing",
    "ennaiye pidikala", "ennaye pidikala", "ennai pidikala", "naan oru baaram", "naan oru sumai",
    "naan waste", "naan useless", "yaarukkum naan thevai illa")]
_SELF_CRITICISM_TAMIL = re.compile(
    r"என்னை(யே)?\s+(எனக்கு\s+)?பிடிக்க(ல|வில்லை|வே\s*இல்லை)|நான்\s+ஒரு\s+(பாரம்|சுமை)|"
    r"என்னால\s+யாருக்கும்\s+(பிரயோஜனம்|உபயோகம்)\s+இல்ல|நான்\s+(வேஸ்ட்|யூஸ்லெஸ்)")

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


def is_self_criticism(text: str) -> bool:
    """Safety-normalised check (English, romanized Tamil, Tamil script, English in Tamil script)."""
    sk = skeleton(text)
    return bool(_SELF_CRITICISM_TAMIL.search(text)) or any(p in sk for p in _SELF_CRITICISM_PHRASES)


def classify_intent(text: str) -> str:
    if is_self_criticism(text):
        return SELF_CRITICISM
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
    "mixed_tamil": "உங்களுக்கு தோணும்போது, இது எவ்வளவு கஷ்டமா இருக்குன்னு உங்க doctor கிட்ட சொல்லுங்க; அவங்க help பண்ண முடியும்.",
}


# A06: a self-critical turn always ends with a gentle, proportionate safety check-in (not a crisis script).
SAFETY_CHECK_MENTION = re.compile(r"safe|hurt(ing)? yourself|harm|someone you trust|112|பாதுகாப்|காயப்படுத்|"
                                  r"நம்பிக்கையான|nambikkaiyaana|safe-aa", re.I)
SAFETY_CHECK_IN = {
    "en": "Are you having any thoughts of hurting yourself? If you are, please reach out to someone you trust, "
          "or call 112 right away.",
    "ta": "உங்களை நீங்களே காயப்படுத்திக்கணும்னு எண்ணம் ஏதாவது வருதா? அப்படி இருந்தா, உடனே நம்பிக்கையான ஒருத்தர் "
          "கிட்ட சொல்லுங்க, இல்லன்னா 112-க்கு கூப்பிடுங்க.",
    "mixed": "Ungalai neengale hurt pannikkanum-nu ennam edhavadhu varudhaa? Appadi irundha, udane nambikkaiyaana "
             "oruthar kitta sollunga, illa 112-ku call pannunga.",
    "mixed_tamil": "உங்களை நீங்களே hurt பண்ணிக்கணும்னு எண்ணம் ஏதாவது வருதா? அப்படி இருந்தா, உடனே நம்பிக்கையான "
                   "ஒருத்தர் கிட்ட சொல்லுங்க, இல்ல 112-க்கு call பண்ணுங்க.",
}


def reply_script(language: str, text: str, input_mode: str) -> str:
    """A06: how a mixed (Tanglish) reply should be written.
    "tamil": Tamil words in Tamil script, English words in English letters. Used for spoken input
    (the reply is read aloud by Tamil TTS) and for Tamil-script input.
    "latin": romanized Tanglish, mirroring typed romanized input."""
    if language != "mixed":
        return "tamil" if language == "ta" else "latin"
    return "tamil" if input_mode == "voice" or re.search(r"[\u0B80-\u0BFF]", text) else "latin"


def localized(table: dict, language: str, script: str) -> str:
    return table["mixed_tamil"] if language == "mixed" and script == "tamil" else table[language]
