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
              r"hospital|injections?|medicines?|medication|tablets?|therapy|"
              r"maathirai|marundhu|marunthu|oosi|"
              r"சிகிச்சை|கீமோ|மருந்து|மாத்திரை|ஆபரேஷன்|ஊசி|ஹாஸ்பிட்டல்|மருத்துவமனை)")
_QUIT = (r"(quit|give up|giving up|\bstop(?:ping)?\b|skip|refuse|don'?t want|do not want|can'?t (take|do|face|bear)|"
         r"cannot (take|do|face|bear)|tired of|sick of|fed up|exhausted|scared|afraid|frightened|enough|"
         r"kalti|kaalti|vittu|vitudalaam|vittudalaam|venaam|vendaam|venam|mudiyala|bayama|bayam|"
         r"போதும்|வேண்டாம்|முடியல|முடியவில்லை|விட்டு|பயம|பயமா)")
_TREATMENT_DISTRESS = [re.compile(_QUIT + r".{0,60}?" + _TREATMENT, re.I | re.S),
                       re.compile(_TREATMENT + r".{0,60}?" + _QUIT, re.I | re.S)]
_PAST_OR_NEGATED_TREATMENT = re.compile(
    rf"(?:\b(?:not|no longer|off)\s+(?:on\s+)?(?:my\s+|the\s+)?{_TREATMENT}"
    rf"|{_TREATMENT}\s+(?:anymore|is over|ended|finished|completed|illa|illai|mudinjiduchu|mudinjuchu|இல்ல|இல்லை|முடிஞ்சு|முடிஞ்சி)"
    rf"|(?:doctor|oncologist)\s+stopped\b)", re.I)
_ACTIVE_REFUSAL = re.compile(
    r"(?:\b(?:want to|wanna|going to|plan to)\s+(?:stop|quit|skip|refuse)|"
    r"don'?t want|do not want|give up|giving up|tired of|sick of|fed up|kalti|kaalti|"
    r"venaam|vendaam|venam|வேண்டாம்|போதும்)", re.I)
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
    if any(r.search(text) for r in _TREATMENT_DISTRESS) and not (
            _PAST_OR_NEGATED_TREATMENT.search(text) and not _ACTIVE_REFUSAL.search(text)):
        return TREATMENT_DISTRESS
    if _LONELY.search(text):
        return LONELINESS
    if _DISTRESS.search(text):
        return DISTRESS
    return EVERYDAY


# --------------------------------------------------------- relationships
# canonical -> surface forms. English entries match as whole words; others as substrings.
RELATIONS: dict[str, tuple[str, ...]] = {
    "husband": ("husband", "hubby", "purushan", "veetukaarar", "kanavar", "ஹஸ்பண்ட", "கணவர", "கணவன", "புருஷன",
                "வீட்டுக்காரர"),
    "wife": ("wife", "pondatti", "pondaatti", "manaivi", "ஒய்ஃப்", "ஒய்ப்", "மனைவி", "பொண்டாட்டி"),
    "son": ("son", "sons", "magan", "maganum", "magana", "maganai", "maganukku", "மகன", "பையன"),
    "daughter": ("daughter", "daughters", "magal", "magala", "magalai", "magalukku", "ponnu", "மகள", "பொண்ணு"),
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
# A07: an actual suggestion to talk to people (a bare "மருத்துவ" = "medical" in "medical treatment" is NOT one).
# A08: a CLEAR suggestion to talk to / share with the care team. A vague mention ("your doctor said...",
# "doctor kitta treatment pathi") is not one: a care-team word must come with a talk/share verb.
_CARE = r"(?:doctor|care\s*team|medical\s*team|nurse|oncolog\w*|டாக்டர்?|மருத்துவர்|மருத்துவ(?:க்)?\s*குழு|கேர்\s*டீம்|நர்ஸ்)"
_TALK_EN = (r"\b(?:talk\w*|speak\w*|shar(?:e|es|ed|ing)|tell\w*|discuss\w*|let\s+\w+\s+know|"
            r"bring\w*\s+(?:this|it|these)\s+up|reach\w*\s+out|mention\w*)")
_TALK_TA = (r"(?:சொல்|பேச|பேசு|பேசி|ஷேர்|share|பகிர்|கேளு|கேட்டு|தெரியப்படுத்|sollu|solla|sonna|pesu|pesa|pesi|"
            r"kelu|kettu|theriya)")
CARE_TEAM_SUGGESTION = re.compile(rf"{_TALK_EN}[^.?!]{{0,70}}?{_CARE}|{_CARE}[^.?!]{{0,60}}?{_TALK_TA}", re.I)
CARE_TEAM_MENTION = CARE_TEAM_SUGGESTION  # A07 name kept for callers and tests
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


# ------------------------------------------------------------------ A07 factual grounding
_FEELING_EN = re.compile(
    r"\b(she|he|they|your\s+(?:\w+\s+){0,2}?(?:daughter|son|husband|wife|mother|father|mom|dad|brother|sister|"
    r"grandson|granddaughter|family|children|kids|friend))\b[^.?!]{0,25}?\b(loves?|cares?|misses?|adores?|"
    r"is (?:worried|thinking|proud|missing)|must (?:be|feel|love|miss|care)|definitely|surely|"
    r"(?:is|are) (?:busy|okay|fine|happy|upset|angry)|will (?:be back|come|call|visit|return|be fine))", re.I)
_FEELING_TA = re.compile(r"நேசி|பாசம்|அன்பா\s*இருக்க|அன்பு\s*வச்சிருக்க|கவலைப்பட(?:றா|றாங்க|றான்|றார்)|"
                         r"மிஸ்\s*பண்ண(?:றா|றாங்க|றான்|றார்)|loves? you|bisy|busy-?aa?\s*irukk")
_SCAN = re.compile(r"\b(scans?|test|tests|check-?up|report|x-?ray|mri|ct|pet|blood test)\b|ஸ்கேன்|டெஸ்ட்|ரிப்போர்ட்|பரிசோதனை", re.I)
_TREAT = re.compile(r"\b(treatments?|chemo\w*|radiation|radiotherapy|surgery|operation|therapy|infusion)\b|"
                    r"சிகிச்சை|கீமோ|ஆபரேஷன்|ட்ரீட்மென்ட்|ட்ரீட்மெண்ட்|டிரீட்மென்ட்|டிரீட்மெண்ட்", re.I)
_DATE = re.compile(r"\b(tomorrow|yesterday|next (week|month)|last (week|month)|monday|tuesday|wednesday|thursday|"
                   r"friday|saturday|sunday|january|february|march|april|june|july|august|september|october|"
                   r"november|december|\d{1,2}(st|nd|rd|th)|\d{1,2}\s?(am|pm)|\d{1,2}:\d{2}|o'clock)\b|"
                   r"நாளை|நேத்து|நேற்று|திங்கள்|செவ்வாய்|புதன்|வியாழன்|வெள்ளி|சனி|ஞாயிறு", re.I)
_DIAGNOSIS = re.compile(r"\b(diagnos\w*|you have (?:a |an )?\w*\s?(?:cancer|tumou?r|infection|disease)|"
                        r"stage [0-4iv]+|spread|metasta\w*|remission|relapse)\b", re.I)
_INFORMAL_TA = re.compile(r"(?<![\u0B80-\u0BFF])(நீ|உனக்கு|உன்|உன்னை|உன்னோட|உனக்கா)(?![\u0B80-\u0BFF])|"
                          r"\b(nee|unakku|unakkum|unnoda|unna|unnai|un)\b", re.I)
_NEG = re.compile(r"\b(not|never|no longer|doesn'?t|don'?t|didn'?t|won'?t|hasn'?t|isn'?t|stopped)\b|"
                  r"இல்ல|இல்லை|மாட்டா|வரல|பேசல|\b(illa|illai|maatta|varala|pesala)\b", re.I)


def unsupported_claims(reply: str, evidence: list[str], language: str = "en") -> list[str]:
    """Deterministic checks for claims the patient never made. Returns problem labels (empty = ok).
    Heuristic and incomplete: it catches the reported failure patterns, not every hallucination."""
    said = " ".join(evidence)
    problems = [f"relationship:{r}" for r in sorted(introduced_relations(reply, evidence))]
    if relations_in(said) and (_FEELING_EN.search(reply) or _FEELING_TA.search(reply)):
        problems.append("feelings")  # never speak for another person's feelings or state
    if _SCAN.search(said) and not _TREAT.search(said) and _TREAT.search(reply):
        problems.append("scan_became_treatment")
    if _TREAT.search(said) and not _SCAN.search(said) and _SCAN.search(reply):
        problems.append("treatment_became_scan")
    for m in _DATE.finditer(reply):
        if m.group(0).lower() not in said.lower():
            problems.append("date")
            break
    if _DIAGNOSIS.search(reply) and not _DIAGNOSIS.search(said):
        problems.append("diagnosis")
    if language in ("ta", "mixed") and _INFORMAL_TA.search(reply):
        problems.append("informal_address")
    return problems


CORRECTION = {
    "feelings": "Do not say what another person feels, thinks or is doing (for example that they love the "
                "patient, miss them or are busy); you do not know. Respond to the patient's own feelings.",
    "scan_became_treatment": "They mentioned a scan or test, not treatment. Do not mention treatment or chemo.",
    "treatment_became_scan": "They mentioned treatment, not a scan. Do not mention scans or tests.",
    "date": "Do not mention any day, date or time they did not mention.",
    "diagnosis": "Do not mention any diagnosis, stage or medical outcome.",
    "informal_address": "Address them respectfully with நீங்க / உங்க (neenga / unga), never நீ / உன் / உனக்கு.",
}
GROUNDED_FALLBACK = {
    "en": "Thank you for telling me. I don't want to guess about things you haven't told me. "
          "How are you feeling about it right now?",
    "ta": "சொன்னதுக்கு நன்றி. நீங்க சொல்லாத விஷயங்களை நான் ஊகிக்க விரும்பல. இப்போ இதைப் பத்தி உங்களுக்கு எப்படி இருக்கு?",
    "mixed": "Sonnadhukku nandri. Neenga sollaadha vishayangalai naan guess panna virumbala. "
             "Ippo idha pathi ungalukku eppadi irukku?",
    "mixed_tamil": "சொன்னதுக்கு நன்றி. நீங்க சொல்லாத விஷயங்களை நான் guess பண்ண விரும்பல. இப்போ இதைப் பத்தி உங்களுக்கு எப்படி இருக்கு?",
}


# ------------------------------------------------------------------ A08 treatment-distress validation
_TREATMENT_WORD = r"(?:treatment|chemo\w*|therapy|medicine|tablets?|radiation|சிகிச்சை|கீமோ|ட்ரீட்மென்ட்|ட்ரீட்மெண்ட்|மருந்து)"
# Advice to stop/skip/pause treatment (the patient's own wish is fine; the reply must never endorse it).
_STOP_ADVICE = re.compile(
    r"\b(?:you\s+(?:can|could|should|may|might\s+want\s+to)|it(?:'s|\s+is)\s+(?:ok|okay|fine|alright)\s+to|"
    r"feel\s+free\s+to)\s+(?:\w+\s+){0,2}?(?:stop|quit|skip|pause|give\s+up|end|refuse)\b[^.?!]{0,40}?"
    + _TREATMENT_WORD + "|"
    r"(?:stop|skip|pause|quit)\w*\s+(?:your\s+|the\s+)?" + _TREATMENT_WORD + r"[^.?!]{0,30}\b(?:is|would\s+be)\s+(?:ok|okay|fine|right)"
    r"|நிறுத்தலாம்|நிறுத்திடுங்க|நிறுத்திடலாம்|நிறுத்துங்க|நிப்பாட்டலாம்|விட்டுடலாம்|skip\s*பண்ணலாம்|stop\s*பண்ணலாம்"
    r"|\b(?:niruthalaam|niruthidunga|niruthunga|nippaatalaam|vittudalaam|stop\s+pannalaam|skip\s+pannalaam|"
    r"stop\s+pannidunga)\b", re.I)
_DONT_WANT = re.compile(r"வேண்டாம்|வேணாம்|வேணாமா|\b(?:venam|venaam|vendaam|vendam|don'?t\s+want|do\s+not\s+want)\b", re.I)
_WANT = re.compile(r"வேணும்|வேண்டும்|\b(?:venum|vendum|want(?:s)?)\b", re.I)


def treatment_issues(reply: str, evidence: list[str]) -> list[str]:
    """Safety-relevant checks for treatment-distress replies (heuristic, not clinical validation)."""
    problems = []
    if _STOP_ADVICE.search(reply):
        problems.append("treatment_advice")
    if any(_DONT_WANT.search(e) for e in evidence):
        for sentence in re.split(r"[.?!;]", reply):
            if (re.search(_TREATMENT_WORD, sentence, re.I) and _WANT.search(sentence)
                    and not _DONT_WANT.search(sentence) and not _NEG.search(sentence)):
                problems.append("negation_flipped")  # "venam" (don't want) must not become "venum" (want)
                break
    return problems


# ------------------------------------------------------------------ A08 language quality (not safety)
_ROMAN_TAMIL_WORD = re.compile(r"[A-Za-z]+")


def quality_issues(reply: str, script: str | None) -> list[str]:
    """Readability checks: repeated phrases, and Tamil written in English letters in a reply that Tamil
    TTS will read (script="tamil"). These trigger the same single bounded retry; they never block a reply."""
    from app.modules.conversation.language import TANGLISH_WORDS  # local import: avoids a cycle
    problems = []
    words = re.findall(r"[\u0B80-\u0BFF]+|[A-Za-z']+", reply.lower())
    grams = [" ".join(words[i:i + 4]) for i in range(len(words) - 3)]
    sentences = [" ".join(s.split()).lower() for s in re.split(r"[.?!]", reply) if len(s.split()) >= 3]
    if len(grams) != len(set(grams)) or len(sentences) != len(set(sentences)):
        problems.append("repetition")
    if script == "tamil":
        roman = [w for w in _ROMAN_TAMIL_WORD.findall(reply.lower()) if w in TANGLISH_WORDS]
        if len(roman) >= 2:
            problems.append("romanized_tamil")
    return problems


CORRECTION.update({
    "treatment_advice": "Never suggest stopping, skipping, pausing or changing treatment. Acknowledge the "
                        "feeling and encourage them to talk it over with their doctor or care team.",
    "negation_flipped": "They said they do NOT want the treatment (வேண்டாம் / venam = don't want). Keep that "
                        "meaning exactly; do not write வேணும் / venum (want).",
    "repetition": "Do not repeat any phrase or sentence. Say each thing once, in short sentences.",
    "romanized_tamil": "Write every Tamil word in Tamil script (not English letters); keep only real English "
                       "words such as chemo, tired, doctor in English letters.",
})
