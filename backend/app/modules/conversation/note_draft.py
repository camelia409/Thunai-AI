"""Doctor-notes draft suggestion (owner: Abi). Deterministic; no model call; nothing is stored here.

A draft is offered only for a non-flagged turn that raises a care-related concern (a symptom, or worry or a
question about a scan, test, result, treatment or appointment). The draft text is the patient's OWN words,
verbatim (whitespace tidied, length-capped), so negation ("not on chemo anymore") and uncertainty ("I think",
"maybe") are kept exactly and nothing is added. Unreported details (timing) stay blank for the patient to fill.
Saving is a separate, explicit patient action in the Notes module (/v1/support/appointment-notes).
"""
from __future__ import annotations

import re

MAX_TEXT = 1000  # Notes API limit (NoteInput.text)

# Care topics: scans/tests/results, treatment, the care team / appointments, medicines (as a topic, not advice).
_TOPIC = re.compile(
    r"\b(scans?|tests?|results?|reports?|x-?rays?|mri|ct|pet|biopsy|blood ?work|check-?ups?|"
    r"treatments?|chemo\w*|radiation|radiotherapy|surgery|operation|therapy|infusion|"
    r"doctors?|oncologists?|nurses?|care ?team|appointments?|clinic|hospital|"
    r"medicines?|medications?|tablets?|pills?)\b"
    r"|ஸ்கேன்|டெஸ்ட்|ரிப்போர்ட்|ரிசல்ட்|பரிசோதனை|கீமோ|சிகிச்சை|ஆபரேஷன்|டாக்டர்|மருத்துவர்|ஹாஸ்பிட்டல்|"
    r"மருத்துவமனை|மருந்து|மாத்திரை|"
    r"\b(marundhu|maathirai|aaspathri)\b",
    re.I,
)
# Symptoms are a concern worth noting on their own.
_SYMPTOM = re.compile(
    r"\b(pain\w*|aches?|aching|sore|nause\w*|vomit\w*|dizz\w*|numb\w*|tingl\w*|neuropathy|swell\w*|swollen|"
    r"fever|cough\w*|breathless\w*|short of breath|rash|bleed\w*|can'?t sleep|cannot sleep|insomnia|"
    r"no appetite|can'?t eat|cannot eat|side ?effects?|exhausted|fatigue)\b"
    r"|வலி|வாந்தி|மரத்து|காய்ச்சல்|தூக்கம் வர|சாப்பிட முடிய|மூச்சு"
    r"|\b(vali|vaandhi|vanthi|kaaichal|thookam varala|saapida mudiyala)\b",
    re.I,
)
# "Hurt" is physical only next to a body part or a bodily action ("my shoulder has been hurting",
# "it hurts to swallow"). Emotional uses ("it hurts that nobody calls", "my feelings are hurt") get no draft.
_HURT = re.compile(r"\b(hurt|hurts|hurting)\b", re.I)
_BODY = re.compile(
    r"\b(my|lower|upper)\s+(back|side)\b|\b(head|neck|shoulders?|chest|stomach|belly|tummy|abdomen|ribs?|legs?|arms?|knees?|hips?|"
    r"feet|foot|toes?|hands?|fingers?|wrists?|ankles?|elbows?|throat|mouth|gums?|teeth|tooth|jaw|eyes?|ears?|"
    r"joints?|bones?|muscles?|skin|breasts?|port|scar|wound|incision|bladder|kidneys?)\b"
    r"|\bhurts?\s+(to|when)\s+(swallow|breathe|eat|walk|move|pee|urinate|sit|stand|lie|cough|bend)", re.I)
_QUESTION = re.compile(r"\?|\b(what|why|how|when|should|will|could|can|is it|do i|does)\b"
                       r"|என்ன|எப்போ|ஏன்|எப்படி|\b(enna|eppo|yen|eppadi)\b", re.I)
_CONCERN_EMOTIONS = {"anxious", "fearful", "sad", "tired", "overwhelmed", "angry"}
_NO_ROUTINE_NOTE_INTENTS = {"self_criticism"}  # serious distress: no routine suggestions on these turns


def suggest_note_text(text: str, *, flagged: bool, emotion: str, intent: str | None) -> str | None:
    """Return the verbatim draft text, or None when no note should be suggested."""
    if flagged or intent in _NO_ROUTINE_NOTE_INTENTS:
        return None
    words = " ".join((text or "").split())
    if not words:
        return None
    symptom = bool(_SYMPTOM.search(words)) or bool(_HURT.search(words) and _BODY.search(words))
    topic = bool(_TOPIC.search(words))
    concern = symptom or intent == "treatment_distress" or emotion in _CONCERN_EMOTIONS or bool(_QUESTION.search(words))
    if not (symptom or (topic and concern)):
        return None
    return words[:MAX_TEXT]
