"""Prototype keyword emotion observer (owner: Abi). Observation, not diagnosis.
Returns `unknown` with confidence 0 when nothing matches."""
from app.core.contracts.schemas import Emotion

LEXICON = [
    (Emotion.fearful, ["scared", "afraid", "fear", "பயம", "பயமா", "bayam", "bayama", "payama"]),
    (Emotion.anxious, ["nervous", "anxious", "worried", "tension", "கவலை", "padhattam", "kavalai"]),
    (Emotion.sad, ["sad", "cry", "crying", "சோகம", "அழுக", "kashtama", "sogama", "aluga", "azhuga", "kastama"]),
    (Emotion.lonely, ["lonely", "alone", "தனிமை", "thanimai", "thaniya", "miss panren", "மிஸ் பண்ற"]),
    (Emotion.tired, ["tired", "exhausted", "சோர்வ", "sorvaa", "tired-aa"]),
    (Emotion.angry, ["angry", "frustrated", "கோபம", "kobam"]),
    (Emotion.overwhelmed, ["overwhelmed", "too much", "தாங்க முடியல", "thaanga mudiyala"]),
    (Emotion.hopeful, ["hopeful", "hope", "நம்பிக்கை", "nambikkai"]),
    (Emotion.grateful, ["thank", "grateful", "நன்றி", "nandri"]),
    (Emotion.happy, ["happy", "glad", "சந்தோஷ", "santhosham"]),
    (Emotion.calm, ["calm", "peaceful", "அமைதி", "amaidhi"]),
]


def observe(text: str) -> tuple[Emotion, float]:
    t = text.lower()
    for label, words in LEXICON:
        hits = sum(1 for w in words if w in t)
        if hits:
            return label, min(0.6 + 0.15 * hits, 0.9)
    return Emotion.unknown, 0.0
