"""Appointment notes: patient-entered records only. Synthetic data."""
import ast
import pathlib

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core import errors
from app.core.auth.demo_users import DEMO_USERS
from app.core.auth.tokens import issue_token
from app.modules.notes.repository import NotesRepository
from app.modules.notes.router import build_router
from app.modules.notes.schemas import MAX_NOTES
from app.modules.notes.service import NotesService

URL = "/v1/support/appointment-notes"


def make_app(path=":memory:"):
    app = FastAPI()
    errors.install(app)
    app.include_router(build_router(NotesService(NotesRepository(path))))
    return app


def headers(name, **kw):
    u = DEMO_USERS[name]
    return {"Authorization": f"Bearer {issue_token(u['user_id'], u['role'], u['patient_id'], **kw)}"}


@pytest.fixture
def client():
    return TestClient(make_app())


A = headers("patient_a")
B = headers("patient_b")


def add(client, text="My knee hurts when I climb stairs.", timing=None, h=None):
    body = {"text": text}
    if timing is not None:
        body["timing"] = timing
    return client.post(URL, json=body, headers=h or A)


def test_manual_flow_add_list_edit_delete(client):
    assert client.get(URL, headers=A).json() == {"items": [], "count": 0}
    created = add(client, "Knee pain on stairs", "since last week")
    assert created.status_code == 201
    note = created.json()
    assert note["id"].startswith("apn_") and note["timing"] == "since last week"
    assert note["created_at"] and note["updated_at"]
    assert client.get(URL, headers=A).json()["count"] == 1
    edited = client.put(f"{URL}/{note['id']}", json={"text": "Knee pain on stairs, worse at night"}, headers=A)
    assert edited.status_code == 200
    assert edited.json()["text"].endswith("worse at night") and edited.json()["timing"] is None
    assert edited.json()["created_at"] == note["created_at"]
    assert client.delete(f"{URL}/{note['id']}", headers=A).status_code == 204
    assert client.get(URL, headers=A).json()["count"] == 0
    assert client.delete(f"{URL}/{note['id']}", headers=A).status_code == 404


def test_text_is_stored_exactly_with_uncertainty_and_negation(client):
    text = "I might have had a fever, but I did NOT cough. Not sure if the pain is from the tablets."
    got = add(client, text).json()
    assert got["text"] == text
    assert client.get(URL, headers=A).json()["items"][0]["text"] == text


def test_summary_is_faithful_and_adds_nothing(client):
    add(client, "I might have had a fever, but no cough.", "two nights ago")
    add(client, "Knee pain on stairs")
    s = client.get(f"{URL}/summary", headers=A).json()
    assert s["count"] == 2 and len(s["note_ids"]) == 2
    text = s["text"]
    assert "1. I might have had a fever, but no cough." in text
    assert "When: two nights ago" in text
    assert "2. Knee pain on stairs" in text
    assert text.count("When:") == 1  # the second note has no timing, so none is invented
    for banned in ("diagnos", "cause", "treat", "suggest", "recommend", "likely", "probably"):
        assert banned not in text.lower()


def test_empty_summary(client):
    s = client.get(f"{URL}/summary", headers=A).json()
    assert s["count"] == 0 and s["note_ids"] == [] and "not saved any notes" in s["text"]


@pytest.mark.parametrize("body", [
    {}, {"text": ""}, {"text": "   "}, {"text": "x" * 1001}, {"text": "ok", "timing": "y" * 121},
    {"text": "bad\x00char"}, {"text": "ok", "patient_id": "pat_demo02"}, {"text": "ok", "id": "apn_forged0001"},
    {"text": "ok", "extra": 1}, {"text": 5},
])
def test_invalid_input_is_rejected_and_nothing_stored(client, body):
    assert client.post(URL, json=body, headers=A).status_code == 400
    assert client.get(URL, headers=A).json()["count"] == 0


def test_blank_timing_is_stored_as_none_not_guessed(client):
    assert add(client, "Headache", "   ").json()["timing"] is None


def test_other_patient_cannot_see_edit_or_delete(client):
    note_id = add(client).json()["id"]
    assert client.get(URL, headers=B).json()["count"] == 0
    assert client.get(f"{URL}/summary", headers=B).json()["count"] == 0
    assert client.put(f"{URL}/{note_id}", json={"text": "tampered"}, headers=B).status_code == 404
    assert client.delete(f"{URL}/{note_id}", headers=B).status_code == 404
    assert client.get(URL, headers=A).json()["items"][0]["text"] != "tampered"


@pytest.mark.parametrize("who", ["caregiver_a", "trusted_a"])
def test_caregiver_and_trusted_contact_have_no_access(client, who):
    add(client)
    h = headers(who)
    assert client.get(URL, headers=h).status_code == 403
    assert client.get(f"{URL}/summary", headers=h).status_code == 403
    assert client.post(URL, json={"text": "x"}, headers=h).status_code == 403
    assert client.delete(f"{URL}/apn_whatever0001", headers=h).status_code == 403


def test_mood_consent_does_not_grant_note_access():
    from app.main import create_app
    full = create_app()
    full.include_router(build_router(NotesService(NotesRepository())))
    c = TestClient(full)
    assert c.get("/v1/support/mood", headers=headers("caregiver_a")).status_code == 403  # no consent yet
    granted = c.put("/v1/support/consent", json={"scope": "mood_sharing", "granted": True}, headers=A)
    assert granted.status_code == 200
    assert c.get("/v1/support/mood", headers=headers("caregiver_a")).status_code == 200  # consent really works
    c.post(URL, json={"text": "private to the patient"}, headers=A)
    caregiver = headers("caregiver_a")
    assert c.get(URL, headers=caregiver).status_code == 403
    assert c.get(f"{URL}/summary", headers=caregiver).status_code == 403


def test_no_session_or_expired_session(client):
    assert client.get(URL).status_code == 401
    assert client.get(URL, headers={"Authorization": "Bearer nonsense"}).status_code == 401
    expired = headers("patient_a", ttl_seconds=60, now=1_000_000)
    for call in (lambda: client.get(URL, headers=expired), lambda: client.post(URL, json={"text": "x"}, headers=expired)):
        assert call().status_code == 401
    assert client.get(URL, headers=A).json()["count"] == 0


def test_bad_id_shapes_are_not_found(client):
    assert client.put(f"{URL}/not-an-id", json={"text": "x"}, headers=A).status_code == 404
    assert client.delete(f"{URL}/apn_%27%3Bdrop", headers=A).status_code == 404


def test_notes_persist_across_restart_and_deleted_text_is_overwritten(tmp_path):
    db = str(tmp_path / "notes.db")
    first = TestClient(make_app(db))
    keep = add(first, "Synthetic keep-me note about sleep", "last night").json()
    gone = add(first, "Synthetic-erase-marker-9f3a").json()
    assert b"Synthetic-erase-marker-9f3a" in pathlib.Path(db).read_bytes()
    first.delete(f"{URL}/{gone['id']}", headers=A)
    second = TestClient(make_app(db))  # a fresh app on the same file = a restart
    items = second.get(URL, headers=A).json()["items"]
    assert [n["id"] for n in items] == [keep["id"]] and items[0]["timing"] == "last night"
    assert b"Synthetic-erase-marker-9f3a" not in pathlib.Path(db).read_bytes()


def test_note_limit(client):
    for i in range(MAX_NOTES):
        assert add(client, f"note {i}").status_code == 201
    assert add(client, "one too many").status_code == 409


def test_module_is_separate_from_memory_and_other_features():
    root = pathlib.Path(__file__).resolve().parents[2] / "app" / "modules" / "notes"
    imported = set()
    for file in root.glob("*.py"):
        for node in ast.walk(ast.parse(file.read_text())):
            if isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module)
            elif isinstance(node, ast.Import):
                imported.update(a.name for a in node.names)
    assert not any(m.startswith(("app.core.storage", "app.modules.conversation", "app.modules.support",
                                 "app.modules.voice", "chromadb")) for m in imported), imported
