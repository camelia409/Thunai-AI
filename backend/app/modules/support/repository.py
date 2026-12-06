"""Support storage. Set THUNAI_SUPPORT_DB to a SQLite file to persist records."""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
create table if not exists consent_records (id text primary key, patient_id text not null, scope text not null,
  granted integer not null, grantee_role text not null, version integer not null, created_by text not null,
  created_at text not null);
create table if not exists emotion_observations (id text primary key, patient_id text not null, label text not null,
  intensity integer not null, source text not null, note text, observed_at text not null, created_at text not null);
create table if not exists legacy_messages (id text primary key, patient_id text not null, title text not null,
  language text not null, status text not null, trusted_contact_id text, audio blob, audio_format text not null,
  duration_ms integer not null, sealed_at text, created_at text not null, updated_at text not null);
create table if not exists delivery_simulation_events (id text primary key, legacy_id text not null,
  patient_id text not null, event_type text not null, actor_user_id text not null, simulated integer not null,
  reason text, occurred_at text not null);
"""


class SupportRepository:
    def __init__(self, path: str = ":memory:"):
        if path and path != ":memory:":
            database_path = Path(path).expanduser()
            database_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            path = str(database_path)
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.lock = threading.RLock()

    def query(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        with self.lock:
            return self.db.execute(sql, args).fetchall()

    def execute(self, sql: str, args: tuple = ()) -> None:
        with self.lock:
            self.db.execute(sql, args)

    @contextmanager
    def transaction(self, *, write: bool = False):
        """Keep related statements on one snapshot and reserve writes before reading."""
        with self.lock, self.db:
            self.db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield
