"""SQLite storage for appointment notes. Own table, own connection; never touches memory or Chroma."""
from __future__ import annotations

import sqlite3
import threading
from datetime import datetime
from pathlib import Path

SCHEMA = """
create table if not exists appointment_notes (id text primary key, patient_id text not null, text text not null,
  timing text, created_at text not null, updated_at text not null);
create index if not exists appointment_notes_patient on appointment_notes (patient_id, created_at, id);
"""


class NotesRepository:
    def __init__(self, path: str = ":memory:"):
        persistent = bool(path) and path != ":memory:"
        if persistent:
            target = Path(path).expanduser()
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            path = str(target)
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None, timeout=5)
        self.lock = threading.RLock()
        try:
            self.db.row_factory = sqlite3.Row
            self.db.execute("PRAGMA secure_delete = ON")  # deleted text is overwritten, not left in free pages
            self.db.executescript(SCHEMA)
        except sqlite3.Error:
            self.db.close()
            raise

    def list(self, patient_id: str, limit: int) -> list[sqlite3.Row]:
        with self.lock:
            return self.db.execute(
                "select * from appointment_notes where patient_id=? order by created_at, rowid limit ?",
                (patient_id, limit)).fetchall()

    def get(self, patient_id: str, note_id: str) -> sqlite3.Row | None:
        with self.lock:  # ownership is part of the query: another patient's id is simply "not found"
            return self.db.execute("select * from appointment_notes where patient_id=? and id=?",
                                   (patient_id, note_id)).fetchone()

    def count(self, patient_id: str) -> int:
        with self.lock:
            return self.db.execute("select count(*) from appointment_notes where patient_id=?",
                                   (patient_id,)).fetchone()[0]

    def insert(self, note_id: str, patient_id: str, text: str, timing: str | None, now: datetime) -> None:
        with self.lock:
            self.db.execute("insert into appointment_notes values (?,?,?,?,?,?)",
                            (note_id, patient_id, text, timing, now.isoformat(), now.isoformat()))

    def update(self, patient_id: str, note_id: str, text: str, timing: str | None, now: datetime) -> bool:
        with self.lock:
            cur = self.db.execute("update appointment_notes set text=?, timing=?, updated_at=? "
                                  "where patient_id=? and id=?", (text, timing, now.isoformat(), patient_id, note_id))
            return cur.rowcount == 1

    def delete(self, patient_id: str, note_id: str) -> bool:
        with self.lock:
            return self.db.execute("delete from appointment_notes where patient_id=? and id=?",
                                   (patient_id, note_id)).rowcount == 1
