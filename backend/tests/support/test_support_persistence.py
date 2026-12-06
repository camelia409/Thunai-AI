from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from threading import Barrier

from fastapi.testclient import TestClient

from app.main import create_app
from app.modules.voice.providers import tone_wav

MOOD = "/v1/support/mood"
CONSENT = "/v1/support/consent"
LEGACY = "/v1/support/legacy"


@contextmanager
def support_client():
    app = create_app()
    with closing(app.state.support_service.repo.db), TestClient(app) as client:
        yield client


def set_mood_sharing(client, headers, granted):
    response = client.put(CONSENT, headers=headers, json={"scope": "mood_sharing", "granted": granted})
    assert response.status_code == 200
    assert response.json()["granted"] is granted
    return response.json()["version"]


def test_support_data_survives_restart_with_configured_database(monkeypatch, tmp_path, auth):
    monkeypatch.setenv("THUNAI_SUPPORT_DB", str(tmp_path / "local" / "support.sqlite3"))
    patient_a, patient_b, caregiver_a = (auth(name) for name in ("patient_a", "patient_b", "caregiver_a"))

    with support_client() as client:
        mood = client.post(MOOD, headers=patient_a, json={"label": "calm", "intensity": 2})
        assert mood.status_code == 201
        other_mood = client.post(MOOD, headers=patient_b, json={"label": "tired", "intensity": 3})
        assert other_mood.status_code == 201
        draft = client.post(
            LEGACY, headers=patient_a,
            data={"title": "Test draft", "language": "en", "original_recording": "true"},
            files={"audio": ("tone.wav", tone_wav(1.0), "audio/wav")},
        )
        assert draft.status_code == 201
        assert set_mood_sharing(client, patient_a, True) == 2

    with support_client() as restarted:
        shared = restarted.get(MOOD, headers=caregiver_a)
        assert shared.status_code == 200
        assert shared.json()["items"] == [mood.json()]
        assert restarted.get(MOOD, headers=patient_b).json()["items"] == [other_mood.json()]
        assert restarted.get(LEGACY, headers=patient_a).json()["items"] == [draft.json()]
        assert restarted.get(LEGACY, headers=patient_b).json()["items"] == []
        forbidden_draft = restarted.patch(
            f"{LEGACY}/{draft.json()['id']}", headers=patient_b, json={"title": "Wrong patient"},
        )
        assert forbidden_draft.status_code == 404
        assert forbidden_draft.json()["code"] == "NOT_FOUND"

        with support_client() as second_instance:
            assert set_mood_sharing(second_instance, patient_a, False) == 3
            denied = restarted.get(MOOD, headers=caregiver_a)
            assert denied.status_code == 403
            assert denied.json()["code"] == "CONSENT_REQUIRED"

    with support_client() as restarted:
        denied = restarted.get(MOOD, headers=caregiver_a)
        assert denied.status_code == 403
        assert denied.json()["code"] == "CONSENT_REQUIRED"
        state = next(item for item in restarted.get(CONSENT, headers=patient_a).json()["items"]
                     if item["scope"] == "mood_sharing")
        assert state["version"] == 3
        assert state["granted"] is False


def test_concurrent_consent_updates_get_distinct_versions(monkeypatch, tmp_path, auth):
    monkeypatch.setenv("THUNAI_SUPPORT_DB", str(tmp_path / "support.sqlite3"))
    patient = auth("patient_a")
    update_count = 8
    ready = Barrier(update_count, timeout=10)

    def update(client, granted):
        ready.wait()
        return set_mood_sharing(client, patient, granted)

    with support_client() as first, support_client() as second:
        clients = (first, second)
        with ThreadPoolExecutor(max_workers=update_count) as executor:
            writes = [
                executor.submit(update, clients[index % 2], index % 3 != 0)
                for index in range(update_count)
            ]
            versions = sorted(write.result() for write in writes)

    assert versions == list(range(2, update_count + 2))
