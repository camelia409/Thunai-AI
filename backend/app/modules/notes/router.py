"""Appointment notes API. Patient-only. Ownership always comes from the verified session, never the request.

Wiring (Abi): app.include_router(build_router(NotesService(NotesRepository(support_db_path()))))
"""
from __future__ import annotations

import re

from fastapi import APIRouter, Depends, Path, Response

from app.core.auth.tokens import require_roles
from app.core.contracts.schemas import CallerContext, Role
from app.core.errors import ApiError

from .schemas import NOTE_ID, Note, NoteInput, NoteList, Summary
from .service import NotesService

patient = require_roles(Role.patient)  # caregivers and trusted contacts get 403; consent does not widen this
_ID = re.compile(NOTE_ID)


def build_router(service: NotesService) -> APIRouter:
    router = APIRouter(prefix="/v1/appointment-notes", tags=["appointment-notes"])

    def note_id(id: str = Path(...)) -> str:
        if not _ID.match(id):
            raise ApiError("NOT_FOUND")
        return id

    @router.get("", response_model=NoteList)
    def list_notes(caller: CallerContext = Depends(patient)):
        items = service.list(caller)
        return NoteList(items=items, count=len(items))

    @router.get("/summary", response_model=Summary)
    def summary(caller: CallerContext = Depends(patient)):
        return service.summary(caller)

    @router.post("", response_model=Note, status_code=201)
    def create(body: NoteInput, caller: CallerContext = Depends(patient)):
        return service.create(caller, body)

    @router.put("/{id}", response_model=Note)
    def update(body: NoteInput, id: str = Depends(note_id), caller: CallerContext = Depends(patient)):
        return service.update(caller, id, body)

    @router.delete("/{id}", status_code=204)
    def delete(id: str = Depends(note_id), caller: CallerContext = Depends(patient)):
        service.delete(caller, id)
        return Response(status_code=204)

    return router
