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
create table if not exists legacy_simulation_decisions (
  sequence integer primary key, legacy_id text not null, patient_id text not null, trusted_contact_id text not null,
  trigger text not null check (trigger='trusted_contact_confirmation'),
  action text not null check (action in ('approve', 'revoke', 'check_in')),
  actor_user_id text not null, occurred_at text not null);
create index if not exists legacy_simulation_decisions_message
  on legacy_simulation_decisions (patient_id, legacy_id, sequence);
"""


class SupportRepository:
    def __init__(self, path: str = ":memory:"):
        persistent = bool(path) and path != ":memory:"
        if persistent:
            database_path = Path(path).expanduser()
            database_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            path = str(database_path)
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        try:
            self.db.row_factory = sqlite3.Row
            self.db.execute("PRAGMA secure_delete = ON")
            if persistent:
                self._prepare_persistent_storage()
            self.db.executescript(SCHEMA)
        except sqlite3.Error:
            self.db.close()
            raise
        self.lock = threading.RLock()

    def _prepare_persistent_storage(self) -> None:
        # A WAL delete can leave the previous audio in the main database until a checkpoint.
        mode = self.db.execute("PRAGMA journal_mode = DELETE").fetchone()[0]
        if mode != "delete":
            raise sqlite3.OperationalError("Support storage requires DELETE journal mode")
        if self.db.execute("PRAGMA user_version").fetchone()[0] == 0:
            # Rebuild once to remove free pages left by older versions without secure_delete.
            self.db.execute("VACUUM")
            self.db.execute("PRAGMA user_version = 1")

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
