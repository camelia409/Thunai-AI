"""Safety-only text normalisation (owner: Abi). A06. PROTOTYPE, not clinically validated.

Patients may write English in Tamil script ("ஐ வாண்ட் டு டை" = "I want to die") or
romanize Tamil with many spellings. The guardrails therefore compare phrases on a
loose *phonetic skeleton* shared by English, romanized text and Tamil script:

1. Tamil script is transliterated to rough Latin letters.
2. Letters Tamil script cannot distinguish are merged (d/t, b/p, g/k, w/v, f/ph/p, z/j/s).
3. Vowel runs become one of three classes (a/e -> A, i/y/ai -> I, o/u -> U); doubled
   consonants collapse; an English silent final "e" is dropped.

The skeleton is used ONLY for safety classification. The patient's original text is what
the conversation sees, stores and answers.
"""
from __future__ import annotations

import re

_V = {"அ": "a", "ஆ": "aa", "இ": "i", "ஈ": "ii", "உ": "u", "ஊ": "uu", "எ": "e", "ஏ": "ee", "ஐ": "ai",
      "ஒ": "o", "ஓ": "oo", "ஔ": "au"}
_C = {"க": "k", "ங": "ng", "ச": "s", "ஞ": "nj", "ட": "t", "ண": "n", "த": "th", "ந": "n", "ப": "p", "ம": "m",
      "ய": "y", "ர": "r", "ல": "l", "வ": "v", "ழ": "zh", "ள": "l", "ற": "r", "ன": "n", "ஜ": "j", "ஷ": "sh",
      "ஸ": "s", "ஹ": "h", "க்ஷ": "ksh", "ஃப": "f"}
_SIGN = {"ா": "aa", "ி": "i", "ீ": "ii", "ு": "u", "ூ": "uu", "ெ": "e", "ே": "ee", "ை": "ai", "ொ": "o", "ோ": "oo",
         "ௌ": "au", "்": ""}
TAMIL_SCRIPT = _TAMIL = re.compile(r"[஀-௿]")


def transliterate(text: str) -> str:
    """Rough Tamil-script -> Latin transliteration; other characters pass through."""
    out, i = [], 0
    while i < len(text):
        two = text[i:i + 2]
        if two in _C:                       # ஃப (f)
            cons, i = _C[two], i + 2
        elif text[i] in _C:
            cons, i = _C[text[i]], i + 1
        elif text[i] in _V:
            out.append(_V[text[i]]); i += 1; continue
        elif text[i] == "ஃ":
            i += 1; continue
        else:
            out.append(text[i]); i += 1; continue
        if i < len(text) and text[i] in _SIGN:
            out.append(cons + _SIGN[text[i]]); i += 1
        else:
            out.append(cons + "a")          # inherent vowel
    return "".join(out)


_MERGE = [("ph", "p"), ("th", "t"), ("sh", "s"), ("zh", "l"), ("ck", "k"), ("q", "k"), ("x", "ks"),
          ("d", "t"), ("b", "p"), ("g", "k"), ("w", "v"), ("f", "p"), ("z", "s"), ("j", "s"), ("c", "k")]
_VOWEL_RUN = re.compile(r"[aeiouy]+")
_SPLIT = {"myself": "my self", "yourself": "your self", "wanna": "want to", "gonna": "going to", "im": "i am",
          "i'm": "i am"}
# Contractions are JOINED (Tamil script writes "don't" as one word: டோண்ட்).
_JOIN = [(re.compile(r"\bdo\s+not\b|\bdon'?t\b", re.I), "dont"),
         (re.compile(r"\bcan\s*not\b|\bcan'?t\b", re.I), "kant")]


def _vowel_class(run: str) -> str:
    if run in ("ai", "ay", "ie", "y", "ei", "ey") or run[0] in "iy":
        return "I"
    if run[0] in "ou":
        return "U"
    return "A"


def _word(w: str, latin_source: bool) -> str:
    if latin_source and len(w) >= 4 and w.endswith("e") and w[-2] not in "aeiouy":
        w = w[:-1]                           # silent final e: hate -> hat, live -> liv
    w = re.sub(r"c(?=[eiy])", "s", w)        # suicide -> suiside
    for a, b in _MERGE:
        w = w.replace(a, b)
    w = re.sub(r"(.)\1+", r"\1", w)          # doubled letters
    return _VOWEL_RUN.sub(lambda m: _vowel_class(m.group()), w)


def skeleton(text: str) -> str:
    """Loose phonetic form of English / romanized / Tamil-script text, space separated."""
    parts = []
    text = text or ""
    for rx, repl in _JOIN:
        text = rx.sub(repl, text)
    for chunk in re.findall(r"[஀-௿]+|[A-Za-z']+", text or ""):
        tamil = bool(_TAMIL.search(chunk))
        words = transliterate(chunk).lower() if tamil else chunk.lower()
        for w in _SPLIT.get(words, words).split():
            w = w.replace("'", "")
            if w:
                parts.append(_word(w, latin_source=not tamil))
    return " " + " ".join(parts) + " "


def phrase(text: str) -> str:
    """Skeleton of a pattern phrase, padded for whole-word containment checks."""
    return skeleton(text)


def contains_phrase(text_skeleton: str, phrase_skeleton: str) -> bool:
    return phrase_skeleton in text_skeleton
