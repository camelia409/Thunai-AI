"""Appointment-note models. Kept inside the feature module; the shared contracts file stays untouched."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

NOTE_ID = r"^apn_[A-Za-z0-9_]{4,40}$"
MAX_NOTE_CHARS = 1000
MAX_TIMING_CHARS = 120
MAX_NOTES = 200
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _clean(value: str) -> str:
    if _CONTROL.search(value):
        raise ValueError("control characters are not allowed")
    return value.strip()


class NoteInput(BaseModel):
    """What the patient types. Text is stored exactly as entered (trimmed at the ends only)."""
    model_config = ConfigDict(extra="forbid")

    text: Annotated[str, StringConstraints(min_length=1, max_length=4000)]
    timing: Annotated[str, StringConstraints(max_length=1000)] | None = None

    @field_validator("text")
    @classmethod
    def _text(cls, value: str) -> str:
        value = _clean(value)
        if not value or len(value) > MAX_NOTE_CHARS:
            raise ValueError(f"text must be 1 to {MAX_NOTE_CHARS} characters")
        return value

    @field_validator("timing")
    @classmethod
    def _timing(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = _clean(value)
        if len(value) > MAX_TIMING_CHARS:
            raise ValueError(f"timing must be at most {MAX_TIMING_CHARS} characters")
        return value or None


class Note(BaseModel):
    id: Annotated[str, Field(pattern=NOTE_ID)]
    text: str
    timing: str | None
    created_at: datetime
    updated_at: datetime


class NoteList(BaseModel):
    items: list[Note]
    count: int


class Summary(BaseModel):
    """A readable list of the patient's own saved notes. Nothing is added, inferred or interpreted."""
    text: str
    count: int
    note_ids: list[str]
