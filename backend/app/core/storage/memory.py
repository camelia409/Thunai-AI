"""Synthetic in-memory MemoryStore (owner: Abi). Proves patient isolation and
recall only; NOT the ChromaDB/Neo4j implementation. Every call is patient-scoped."""
from __future__ import annotations

import re
import threading

from app.core.contracts.schemas import MemoryRecord

_WORD = re.compile(r"[\w஀-௿]{3,}", re.UNICODE)
_STOP = {"the", "and", "you", "what", "did", "tell", "about", "with", "that", "this", "for", "are", "was", "have"}


def _tokens(text: str) -> set[str]:
    return {w.lower() for w in _WORD.findall(text)} - _STOP


class InMemoryMemoryStore:
    def __init__(self) -> None:
        self._by_patient: dict[str, list[MemoryRecord]] = {}
        self._lock = threading.Lock()

    def add(self, record: MemoryRecord) -> None:
        with self._lock:
            self._by_patient.setdefault(record.patient_id, []).append(record)

    def search(self, patient_id: str, query: str, k: int = 5) -> list[MemoryRecord]:
        q = _tokens(query)
        with self._lock:
            records = list(self._by_patient.get(patient_id, []))
        scored = [(len(q & _tokens(r.text)), r) for r in records]
        return [r for s, r in sorted(scored, key=lambda x: -x[0]) if s > 0][:k]

    def delete_patient(self, patient_id: str) -> int:
        with self._lock:
            return len(self._by_patient.pop(patient_id, []))

    def recent(self, patient_id: str, limit: int = 200) -> list[MemoryRecord]:
        """A07: bounded, patient-scoped listing for lexical/entity matching."""
        with self._lock:
            return list(self._by_patient.get(patient_id, []))[-limit:]

    def count_patient(self, patient_id: str) -> int:
        with self._lock:
            return len(self._by_patient.get(patient_id, []))
