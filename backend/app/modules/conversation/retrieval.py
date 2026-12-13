"""Hybrid memory retrieval (owner: Abi). A07. Synthetic-data prototype heuristics.

1. Semantic search: unchanged and conservative (cosine distance <= MEMORY_MAX_DISTANCE).
2. Entity search: ONLY for explicit memory questions ("Tell me about my daughter",
   "Do you remember Meera", "Meera wedding eppo"). A memory matches when it names the
   same relationship (daughter, மகள், magal...) or the same person's name as the question.
   Candidates come from a bounded, patient-scoped listing of that patient's memories.
3. Results are merged, de-duplicated, question-like historical records are ignored, and
   at most `k` memories reach the prompt.

Consent is checked by the caller before any of this runs; every store call is patient-scoped.
"""
from __future__ import annotations

import re

from app.modules.conversation.memory_policy import is_question_like
from app.modules.conversation.understanding import relations_in

_LATIN_NAME = re.compile(r"\b([A-Z][a-z]{2,})(?:'s|-\w+)?\b")
_TAMIL_WORD = re.compile(r"[஀-௿]+")
_NOT_NAMES = frozenset("""
i my me the this that what when where who why how which do does did is are was were can could will would
should tell remind remember recall please my our sunday monday tuesday wednesday thursday friday saturday
january february march april may june july august september october november december today tomorrow
yesterday hello thank thanks yes okay ok amma appa
""".split())
_RECALL = re.compile(r"\b(remember|recall|remind|told you|tell you|mention(ed)?|nyabagam|gnabagam|nyaabagam)\b"
                     r"|ஞாபகம்|நினைவு", re.IGNORECASE)


def is_memory_question(text: str) -> bool:
    """An explicit question or recall request (the only case where entity search runs)."""
    return is_question_like(text) or bool(_RECALL.search(text or ""))


def is_explicit_recall(text: str) -> bool:
    """Explicitly asks to recall something saved from before ("do you remember", "nyabagam irukka")."""
    return bool(_RECALL.search(text or ""))


def names_in(text: str) -> set[str]:
    """Person names: capitalised Latin words (not question words, days or months), plus the word that
    follows a relationship term in any script ("my daughter Meera", "என் மகள் மீனா", "en magal meera")."""
    text = text or ""
    names = {m.group(1).lower() for m in _LATIN_NAME.finditer(text)} - _NOT_NAMES
    words = re.findall(r"[஀-௿]+|[A-Za-z]+", text)
    for i, w in enumerate(words[:-1]):
        if relations_in(w):
            nxt = words[i + 1]
            if nxt.lower() not in _NOT_NAMES and not relations_in(nxt) and len(nxt) >= 3:
                names.add(_stem(nxt.lower()))
    # Query side: bare lowercase romanized names ("meera wedding eppo") are compared by caller.
    return {_stem(n) for n in names}


def _stem(word: str) -> str:
    """Drop common Tamil/Tanglish case endings so "Meera-ku"/"மீனாவை" match "Meera"/"மீனா"."""
    for suffix in ("க்கு", "வுக்கு", "வை", "வோட", "வின்", "ku", "kku", "voda", "oda", "vai", "s"):
        if len(word) > len(suffix) + 2 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def _query_tokens(text: str) -> set[str]:
    return {_stem(w.lower()) for w in re.findall(r"[஀-௿]+|[A-Za-z]{3,}", text or "")} - _NOT_NAMES


def entity_matches(query: str, record_text: str) -> int:
    """Score: shared relationships + shared names (0 = unrelated)."""
    rel = len(relations_in(query) & relations_in(record_text))
    names = names_in(record_text)
    named = len(names & _query_tokens(query))
    return rel + 2 * named


def retrieve(memory, patient_id: str, text: str, k: int = 3, scan_limit: int = 200) -> tuple[list[str], list[str]]:
    """Return (memory texts, trace labels). Bounded: at most k results from at most scan_limit records."""
    labels: list[str] = []
    semantic = [r for r in memory.search(patient_id, text, k=k) if getattr(r, "patient_id", patient_id) == patient_id]
    out, seen = [], set()

    def take(rec):
        key = " ".join(rec.text.lower().split())
        if key in seen or is_question_like(rec.text):  # ignore invalid historical question-like memories
            return
        seen.add(key)
        out.append(rec.text)

    if is_memory_question(text) and hasattr(memory, "recent"):
        scored = [(entity_matches(text, r.text), i, r) for i, r in enumerate(memory.recent(patient_id, scan_limit))
                  if getattr(r, "patient_id", patient_id) == patient_id]
        hits = sorted([x for x in scored if x[0] > 0], key=lambda x: (-x[0], -x[1]))
        if hits:
            labels.append("entity_match")
        for _score, _i, rec in hits[:k]:
            take(rec)
    for rec in semantic:
        take(rec)
    return out[:k], labels
