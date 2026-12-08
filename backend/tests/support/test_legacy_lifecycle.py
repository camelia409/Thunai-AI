import io
import sqlite3
import wave
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

LEGACY = "/v1/support/legacy"
CONTACT = "tct_demo0001"
AUDIO_MARKER = b"synthetic-r04-audio-erase-marker"


def recording():
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(AUDIO_MARKER * 500)
    return buf.getvalue()


def upload(client, headers, audio, **fields):
    return client.post(
        LEGACY,
        headers=headers,
        data={"title": "For family", "language": "en", "original_recording": "true", **fields},
        files={"audio": ("recording.wav", audio, "audio/wav")},
    )


def test_legacy_lifecycle_erases_recording_from_persistent_sqlite(monkeypatch, tmp_path, auth):
    path = tmp_path / "support.sqlite3"
    monkeypatch.setenv("THUNAI_SUPPORT_DB", str(path))
    patient = auth("patient_a")
    app = create_app()
    with closing(app.state.support_service.repo.db), TestClient(app) as client:
        created = upload(client, patient, recording())
        assert created.status_code == 201
        assert created.json()["status"] == "draft"
        message = f"{LEGACY}/{created.json()['id']}"
        assert AUDIO_MARKER in path.read_bytes()

        assert client.get(LEGACY, headers=auth("patient_b")).json()["items"] == []
        assert client.get(LEGACY, headers=auth("caregiver_a")).status_code == 403
        assert upload(client, auth("caregiver_a"), recording()).status_code == 403
        assert client.patch(message, headers=auth("patient_b"), json={"title": "Other"}).status_code == 404
        assert client.delete(message, headers=auth("patient_b")).status_code == 404
        assert client.delete(message, headers=auth("caregiver_a")).status_code == 403

        edited = client.patch(message, headers=patient,
                              json={"title": "For my family", "trusted_contact_id": CONTACT})
        assert edited.status_code == 200
        assert (edited.json()["title"], edited.json()["trusted_contact_id"]) == ("For my family", CONTACT)
        sealed = client.patch(message, headers=patient, json={"action": "seal"})
        assert sealed.status_code == 200 and sealed.json()["status"] == "sealed"
        assert client.patch(message, headers=patient, json={"title": "Too late"}).status_code == 409
        confirmed = client.post(f"{message}/confirm", headers=auth("trusted_a"),
                                json={"attestation": True, "simulation": True})
        assert [event["event_type"] for event in confirmed.json()["events"]] == [
            "confirmation_received", "release_blocked",
        ]

        assert client.delete(message, headers=patient).status_code == 204
        assert client.get(LEGACY, headers=patient).json()["items"] == []
        assert client.post(f"{message}/confirm", headers=auth("trusted_a"),
                           json={"attestation": True, "simulation": True}).status_code == 404

    assert AUDIO_MARKER not in path.read_bytes()
    restarted = create_app()
    with closing(restarted.state.support_service.repo.db), TestClient(restarted) as client:
        assert client.get(LEGACY, headers=patient).json()["items"] == []
        assert client.patch(message, headers=patient, json={"action": "seal"}).status_code == 404


def test_legacy_rejects_malformed_or_truncated_wav(client, auth):
    patient = auth("patient_a")
    for audio in (b"not a wav file", recording()[:-16]):
        response = upload(client, patient, audio)
        assert response.status_code == 400
        assert response.json()["code"] == "VALIDATION_ERROR"
    assert client.get(LEGACY, headers=patient).json()["items"] == []


@pytest.mark.parametrize("journal_mode", ["delete", "wal"])
def test_upgrade_erases_preexisting_audio_after_delete(monkeypatch, tmp_path, auth, journal_mode):
    path = tmp_path / "support.sqlite3"
    monkeypatch.setenv("THUNAI_SUPPORT_DB", str(path))
    marker = b"pre-r04-audio-" + AUDIO_MARKER
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        wav.writeframes(marker * 20_000)

    old = create_app()
    with closing(old.state.support_service.repo.db) as db, TestClient(old) as client:
        # Reproduce the published version's storage settings and an edit that moves the audio.
        db.execute("PRAGMA secure_delete = OFF")
        db.execute("PRAGMA user_version = 0")
        assert db.execute(f"PRAGMA journal_mode = {journal_mode}").fetchone()[0] == journal_mode
        patient = auth("patient_a")
        draft = upload(client, patient, buf.getvalue())
        assert draft.status_code == 201
        message = f"{LEGACY}/{draft.json()['id']}"
        assert client.patch(message, headers=patient,
                            json={"title": "A larger title before upgrading the database"}).status_code == 200
        other = upload(client, auth("patient_b"), recording(), title="Keep this draft")
        assert other.status_code == 201

    assert marker in path.read_bytes()
    if journal_mode == "wal":
        # Reopening a WAL database preserves its journal mode across application versions.
        with closing(sqlite3.connect(path)) as db:
            assert db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"

    upgraded = create_app()
    with closing(upgraded.state.support_service.repo.db), TestClient(upgraded) as client:
        assert client.delete(message, headers=patient).status_code == 204
        assert client.get(LEGACY, headers=patient).json()["items"] == []
        assert client.get(LEGACY, headers=auth("patient_b")).json()["items"] == [other.json()]
        assert marker not in path.read_bytes()
