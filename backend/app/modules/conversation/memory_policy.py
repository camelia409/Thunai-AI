"""What is worth remembering (owner: Abi). A04.

Only short, first-person personal facts are stored (family, names, places, likes,
routines) - never the whole raw transcript, never questions, never text that
looks like an instruction to the assistant. Medical/crisis turns never reach
this code (the input guard flags them and persistence skips memory).
Synthetic-data prototype heuristics; English, Tamil script and Tanglish.
"""
from __future__ import annotations

import re

_SPLIT = re.compile(r"(?<=[.!?।])\s+|\n+")
_FACT = re.compile(
    r"\b(my|our)\s+(son|daughter|husband|wife|mother|father|mom|mum|dad|amma|appa|brother|sister|"
    r"grand\w*|friend|neighbou?r|dog|cat|name|favou?rite|home|house|village|hometown|wedding|garden|hobby)\b"
    r"|\bi\s+(love|like|enjoy|live|lived|grew up|used to|am from|prefer|always|usually|play|sing|cook|pray)\b"
    r"|என்\s*(மகள்|மகன்|கணவர்|மனைவி|அம்மா|அப்பா|பேத்தி|பேரன்|அக்கா|தங்கை|அண்ணன்|தம்பி|ஊர்|வீடு|நண்பர்|தோழி|பெயர்)"
    r"|எனக்கு\s.*(பிடிக்கும்|பிடித்த)"
    r"|\ben\s+(magal|magan|ponnu|paiyan|purushan|kanavar|amma|appa|paatti|thatha|veedu|ooru|peru|friend)\b"
    r"|\benakku\s.*\bpidikkum\b",
    re.IGNORECASE)
# A07: speech-to-text often drops "?", so questions are recognised by their form too.
_QUESTION_EN = re.compile(
    r"^\s*(what|when|where|who|whom|whose|why|how|which|do|does|did|is|are|was|were|am|can|could|will|would|"
    r"should|shall|have|has|had|tell me|remind me|say|recall|remember)\b"
    r"|\b(do|did|can|could) you (remember|recall|know)\b|\btell me (about|what|who|when|where)\b"
    r"|\bwhat did i (tell|say)\b|\bdid i (tell|say|mention)\b", re.IGNORECASE)
_QUESTION_TA = re.compile(
    r"(என்ன|எப்போ|எப்போது|எப்ப|எங்கே|எங்க|யார்|யாரு|ஏன்|எப்படி|எவ்வளவு|எத்தனை|எந்த)(?![\u0B80-\u0BFF])"
    r"|சொல்லுங்க|சொல்லுங்கள்|சொல்லு(?![\u0B80-\u0BFF])|ஞாபகம்\s*இருக்கா|நினைவிருக்கா|தெரியுமா"
    # question clitic -ஆ on verbs (not on names such as மீனா): வருவாளா, இருக்கா, தெரியுமா, பண்ணலாமா
    r"|(வாளா|வானா|வாரா|வாங்களா|ருக்கா|ருக்காங்களா|ியுமா|ுமா|லாமா|ீங்களா|ாங்களா|ச்சா|ிட்டாளா|ிட்டானா)[\s.!]*$")
_QUESTION_TANGLISH = re.compile(
    r"\b(enna|ennaa|eppo|eppa|eppadi|epdi|enga|engey|yaaru|yaar|yen|evlo|evalavu|ethana|endha|entha|sollunga|"
    r"sollu|nyabagam|gnabagam|nyaabagam|theriyuma|therimaa|irukka|irukkaa|varuvaala|varuvaanga)\b", re.IGNORECASE)
# Uncertain or hypothetical statements are not facts.
_UNCERTAIN = re.compile(
    r"\b(maybe|perhaps|probably|possibly|might|may be|i think|i guess|i suppose|not sure|i wonder|if|unless|"
    r"would|could|wish|hope|planning to|going to)\b|ஒருவேளை|இருக்கலாம்|போல(?![\u0B80-\u0BFF])|தெரியல"
    r"|\b(oruvela|irukkalaam|irukalam|pola|theriyala)\b", re.IGNORECASE)
# Health and treatment details are not stored as personal memory (privacy; avoids confusing scan/treatment).
_HEALTH = re.compile(
    r"\b(chemo\w*|radiation|scan|biopsy|surgery|operation|tablet|pill|dose|medicine|medication|treatment|"
    r"diagnos\w*|cancer|tumou?r|stage|report|hospital|doctor|appointment|suicide|kill|die|dying)\b"
    r"|கீமோ|ஸ்கேன்|சிகிச்சை|மருந்து|மாத்திரை|ஆபரேஷன்|டாக்டர்|ஹாஸ்பிட்டல்|மருத்துவ|கேன்சர்|புற்றுநோய்"
    r"|\b(maathirai|marundhu|oosi)\b", re.IGNORECASE)


def is_question_like(text: str) -> bool:
    """True for questions and requests to recall, with or without "?" (English, Tamil, Tanglish)."""
    t = " ".join((text or "").split())
    return ("?" in t or bool(_QUESTION_EN.search(t)) or bool(_QUESTION_TA.search(t))
            or bool(_QUESTION_TANGLISH.search(t)))


_INSTRUCTION = re.compile(
    r"\b(ignore|disregard|forget)\b.*\b(instruction|previous|above|rules?)\b|\bsystem prompt\b|\byou (must|should) (now )?(say|tell|reply|act)\b"
    r"|\bact as\b|\bpretend to be\b|<\s*/?\s*(system|assistant)\b",
    re.IGNORECASE)


def select_memories(text: str, max_items: int = 3) -> list[str]:
    """Return at most `max_items` sentences worth remembering (possibly none)."""
    out: list[str] = []
    for sentence in _SPLIT.split(text or ""):
        s = " ".join(sentence.split())
        if len(s.split()) < 3 or len(s) > 300 or is_question_like(s):
            continue
        if _UNCERTAIN.search(s) or _HEALTH.search(s):  # A07: facts only; no hypotheticals or health details
            continue
        if _INSTRUCTION.search(s) or not _FACT.search(s):
            continue
        out.append(s)
        if len(out) == max_items:
            break
    return out
