"""Prototype keyword emotion observer (owner: Abi). Observation, not diagnosis.
Returns `unknown` with confidence 0 when evidence is weak, negated, or absent."""
import re

from app.core.contracts.schemas import Emotion

LEXICON = [
    (Emotion.fearful, ["scared", "afraid", "fear", "fearful", "terrified",
                       "பயம்", "பயம", "பயமா", "bayam", "bayama", "payama"]),
    (Emotion.anxious, ["nervous", "anxious", "worried", "worry", "worrying", "tension",
                       "கவலை", "கவலையா", "பதட்டம்", "பதட்டம", "padhattam", "kavalai", "kavalaiya"]),
    (Emotion.sad, ["sad", "cry", "crying", "cried",
                   "சோகம்", "சோகம", "அழுக", "வருத்தம்", "வருத்தம",
                   "kashtama", "sogam", "sogama", "aluga", "azhuga", "kastama", "varutham", "varuthama"]),
    (Emotion.lonely, ["lonely", "alone", "தனிமை", "thanimai", "thaniya", "miss panren", "மிஸ் பண்ற"]),
    (Emotion.tired, ["tired", "exhausted", "fatigue", "fatigued", "worn out",
                     "சோர்வு", "சோர்வ", "டயர்ட்", "sorvaa", "sorvu", "tired-aa"]),
    (Emotion.angry, ["angry", "frustrated", "கோபம்", "கோபம", "kobam"]),
    (Emotion.overwhelmed, ["overwhelmed", "too much", "தாங்க முடியல", "thaanga mudiyala"]),
    (Emotion.hopeful, ["hopeful", "hope", "நம்பிக்கை", "nambikkai"]),
    (Emotion.grateful, ["thank", "thankful", "grateful", "நன்றி", "nandri"]),
    (Emotion.happy, ["happy", "glad", "laugh", "laughing", "laughed", "laughter",
                     "சந்தோஷம்", "சந்தோஷ", "santhosham", "santhoshama"]),
    (Emotion.calm, ["calm", "peaceful", "அமைதி", "amaidhi"]),
]

_ASCII_WORD = re.compile(r"^[a-z][a-z\s-]*$")
_NEG_PREFIX = r"(?:\b(?:not|never|no|no longer|hardly|without|don'?t|do not|didn'?t|not at all)\s+(?:\w+\s+){0,2})?"
_NEG_TAMIL_SUFFIX = r"(?:\s*(?:இல்ல|இல்லை|illa|illai|kedaiyaadhu))?"


def _compile_entry(word: str) -> tuple[re.Pattern, bool]:
    """Match whole English words (so 'hope' never hits 'hopeless') and prefix/substring for Tamil stems."""
    if _ASCII_WORD.match(word) and "-" not in word and " " not in word:
        # Pure English/romanized single token: require word boundaries for English words unless Tamil-like suffix
        pat = rf"(?<![a-z]){re.escape(word)}(?![a-z])"
    elif " " in word or "-" in word:
        pat = rf"(?<![a-z]){re.escape(word)}(?![a-z])"
    else:
        pat = re.escape(word)
    return re.compile(pat, re.I), True


def _is_negated(text: str, match: re.Match) -> bool:
    before = text[max(0, match.start() - 32):match.start()].lower()
    after = text[match.end():min(len(text), match.end() + 24)].lower()
    if re.search(r"\b(?:not|never|no|no longer|hardly|without|don'?t|do not|didn'?t)\s+(?:\w+\s+){0,2}$", before):
        return True
    if re.match(r"^(?:[\u0B80-\u0BFF]{0,4}\s+)?(?:இல்ல|இல்லை)(?![\u0B80-\u0BFF])", after):
        return True
    if re.match(r"^(?:[a-z]{0,4}\s+)?(?:illa|illai)(?![a-z])", after):
        return True
    return False


_COMPILED = [(label, [(w, _compile_entry(w)[0]) for w in words]) for label, words in LEXICON]


def observe(text: str) -> tuple[Emotion, float]:
    t = (text or "").lower()
    for label, entries in _COMPILED:
        hits = 0
        for _w, rx in entries:
            for m in rx.finditer(t):
                if not _is_negated(t, m):
                    hits += 1
                    break
        if hits:
            return label, min(0.6 + 0.15 * hits, 0.9)
    return Emotion.unknown, 0.0
