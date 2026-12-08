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
_INSTRUCTION = re.compile(
    r"\b(ignore|disregard|forget)\b.*\b(instruction|previous|above|rules?)\b|\bsystem prompt\b|\byou (must|should) (now )?(say|tell|reply|act)\b"
    r"|\bact as\b|\bpretend to be\b|<\s*/?\s*(system|assistant)\b",
    re.IGNORECASE)


def select_memories(text: str, max_items: int = 3) -> list[str]:
    """Return at most `max_items` sentences worth remembering (possibly none)."""
    out: list[str] = []
    for sentence in _SPLIT.split(text or ""):
        s = " ".join(sentence.split())
        if len(s.split()) < 3 or len(s) > 300 or "?" in s:
            continue
        if _INSTRUCTION.search(s) or not _FACT.search(s):
            continue
        out.append(s)
        if len(out) == max_items:
            break
    return out
