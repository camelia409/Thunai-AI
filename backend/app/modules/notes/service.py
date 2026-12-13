"""Appointment-note rules. Records only what the patient entered; no inference of any kind."""
from __future__ import annotations

from datetime import datetime

from app.core.contracts.schemas import CallerContext
from app.core.errors import ApiError
from app.core.ids import new_id, utcnow

from .repository import NotesRepository
from .schemas import MAX_NOTES, Note, NoteInput, Summary


def _note(row) -> Note:
    return Note(id=row["id"], text=row["text"], timing=row["timing"],
                created_at=datetime.fromisoformat(row["created_at"]),
                updated_at=datetime.fromisoformat(row["updated_at"]))


class NotesService:
    def __init__(self, repo: NotesRepository):
        self.repo = repo

    def list(self, caller: CallerContext) -> list[Note]:
        return [_note(r) for r in self.repo.list(caller.patient_id, MAX_NOTES)]

    def create(self, caller: CallerContext, body: NoteInput) -> Note:
        if self.repo.count(caller.patient_id) >= MAX_NOTES:
            raise ApiError("INVALID_STATE")
        note_id = new_id("apn")
        self.repo.insert(note_id, caller.patient_id, body.text, body.timing, utcnow())
        return _note(self.repo.get(caller.patient_id, note_id))

    def update(self, caller: CallerContext, note_id: str, body: NoteInput) -> Note:
        if not self.repo.update(caller.patient_id, note_id, body.text, body.timing, utcnow()):
            raise ApiError("NOT_FOUND")
        return _note(self.repo.get(caller.patient_id, note_id))

    def delete(self, caller: CallerContext, note_id: str) -> None:
        if not self.repo.delete(caller.patient_id, note_id):
            raise ApiError("NOT_FOUND")

    def summary(self, caller: CallerContext) -> Summary:
        notes = self.list(caller)
        if not notes:
            return Summary(text="You have not saved any notes for your next appointment yet.", count=0, note_ids=[])
        lines = ["Notes for my next appointment", "Written by me, in my own words.", ""]
        for number, note in enumerate(notes, 1):
            lines.append(f"{number}. {note.text}")
            if note.timing:
                lines.append(f"   When: {note.timing}")
            lines.append(f"   Saved: {note.created_at.strftime('%d %b %Y')}")
        return Summary(text="\n".join(lines), count=len(notes), note_ids=[n.id for n in notes])
