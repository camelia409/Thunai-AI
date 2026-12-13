"""Bounded in-session conversation context (owner: Abi).

Process memory only, never persisted, never written to the memory store. Keyed by (patient_id, session_id),
so a session is only ever read back for the verified patient that owns it. Holds at most MAX_EXCHANGES
completed, unflagged exchanges per session, trimmed (oldest first) to about MAX_CHARS characters.
Bounded cleanup: idle sessions expire after IDLE_SECONDS and at most MAX_SESSIONS are kept (least recently
used dropped). A patient's older sessions are cleared when they start a new one (session reset), and all of
a patient's sessions are cleared on memory deletion, so deleted facts cannot resurface from here.
An epoch per patient lets a turn that was in flight during a reset/deletion be discarded (stale).
"""
from __future__ import annotations

import threading
import time
from collections import OrderedDict

MAX_EXCHANGES = 3
MAX_CHARS = 1500
MAX_TURN_CHARS = 500
MAX_SESSIONS = 500
IDLE_SECONDS = 2 * 60 * 60


class SessionContext:
    def __init__(self, clock=time.monotonic) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._data: OrderedDict[tuple[str, str], tuple[float, list[tuple[str, str]]]] = OrderedDict()
        self._epoch: dict[str, int] = {}

    def epoch(self, patient_id: str) -> int:
        with self._lock:
            return self._epoch.get(patient_id, 0)

    def recent(self, patient_id: str, session_id: str) -> list[tuple[str, str]]:
        """Chronological [(speaker, text)], speaker in {"patient", "thunai"}."""
        with self._lock:
            self._expire()
            item = self._data.get((patient_id, session_id))
            if not item:
                return []
            self._data[(patient_id, session_id)] = (self._clock(), item[1])
            self._data.move_to_end((patient_id, session_id))
            return [pair for exchange in item[1] for pair in exchange]

    def add(self, patient_id: str, session_id: str, user_text: str, reply: str, epoch: int) -> bool:
        """Append one completed exchange. Returns False (nothing stored) for a stale turn."""
        with self._lock:
            if self._epoch.get(patient_id, 0) != epoch:
                return False
            key = (patient_id, session_id)
            exchanges = list(self._data.get(key, (0.0, []))[1])
            exchanges.append((("patient", _clip(user_text)), ("thunai", _clip(reply))))
            exchanges = exchanges[-MAX_EXCHANGES:]
            while len(exchanges) > 1 and sum(len(t) for ex in exchanges for _, t in ex) > MAX_CHARS:
                exchanges.pop(0)
            self._data[key] = (self._clock(), exchanges)
            self._data.move_to_end(key)
            while len(self._data) > MAX_SESSIONS:
                self._data.popitem(last=False)
            return True

    def reset(self, patient_id: str, keep_session: str | None = None) -> None:
        """Clear this patient's sessions (except keep_session) and invalidate in-flight turns."""
        with self._lock:
            for key in [k for k in self._data if k[0] == patient_id and k[1] != keep_session]:
                del self._data[key]
            self._epoch[patient_id] = self._epoch.get(patient_id, 0) + 1

    def _expire(self) -> None:
        cutoff = self._clock() - IDLE_SECONDS
        while self._data:
            key, (seen, _) = next(iter(self._data.items()))
            if seen >= cutoff:
                break
            del self._data[key]


def _clip(text: str) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= MAX_TURN_CHARS else text[: MAX_TURN_CHARS - 1] + "…"
