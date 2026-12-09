from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from app.core.auth.tokens import verify_token
from app.core.errors import ApiError
from app.main import create_app
from app.modules.support import simulation_cli
from app.modules.voice.providers import tone_wav

LEGACY = "/v1/support/legacy"
CONFIRM = {"attestation": True, "simulation": True}


def sealed_message(client, auth):
    patient = auth("patient_a")
    draft = client.post(
        LEGACY, headers=patient,
        data={"title": "Synthetic R05 demo", "language": "en", "original_recording": "true",
              "trusted_contact_id": "tct_demo0001"},
        files={"audio": ("synthetic.wav", tone_wav(1), "audio/wav")},
    )
    assert draft.status_code == 201
    legacy_id = draft.json()["id"]
    sealed = client.patch(f"{LEGACY}/{legacy_id}", headers=patient, json={"action": "seal"})
    assert sealed.status_code == 200
    return legacy_id


def caller(auth, name):
    return verify_token(auth(name)["Authorization"].removeprefix("Bearer "))


def confirm(client, auth, legacy_id):
    return client.post(f"{LEGACY}/{legacy_id}/confirm", headers=auth("trusted_a"), json=CONFIRM)


def event_types(response):
    assert response.status_code == 200
    assert all(event["simulated"] is True for event in response.json()["events"])
    return [event["event_type"] for event in response.json()["events"]]


def test_requires_explicit_approval_and_check_in_before_simulating(client, auth, no_network):
    legacy_id = sealed_message(client, auth)
    patient = caller(auth, "patient_a")
    support = client.app.state.support_service

    assert support.events(legacy_id) == []  # Sealing and absence cannot trigger anything.
    assert event_types(confirm(client, auth, legacy_id)) == ["confirmation_received", "release_blocked"]

    support.set_legacy_simulation_consent(patient, legacy_id, True)
    assert event_types(confirm(client, auth, legacy_id)) == ["confirmation_received", "release_blocked"]
    assert client.get(LEGACY, headers=auth("patient_a")).json()["items"][0]["status"] == "sealed"

    support.record_legacy_simulation_check_in(patient, legacy_id)
    assert "release_simulated" not in support.events(legacy_id)  # Check-in alone cannot trigger anything.
    release = confirm(client, auth, legacy_id)
    assert event_types(release) == ["confirmation_received", "release_simulated"]
    assert release.json()["status"] == "released_simulated"
    assert client.get(LEGACY, headers=auth("patient_a")).json()["items"][0]["status"] == "released_simulated"
    assert confirm(client, auth, legacy_id).json() == release.json()
    assert support.events(legacy_id).count("release_simulated") == 1


def test_consent_revocation_and_message_revocation_block_simulation(client, auth):
    legacy_id = sealed_message(client, auth)
    patient = caller(auth, "patient_a")
    support = client.app.state.support_service
    support.set_legacy_simulation_consent(patient, legacy_id, True)
    support.record_legacy_simulation_check_in(patient, legacy_id)

    support.set_legacy_simulation_consent(patient, legacy_id, False)
    assert event_types(confirm(client, auth, legacy_id))[-1] == "release_blocked"
    support.set_legacy_simulation_consent(patient, legacy_id, True)
    assert event_types(confirm(client, auth, legacy_id))[-1] == "release_blocked"  # Old check-in is stale.

    support.record_legacy_simulation_check_in(patient, legacy_id)
    assert client.patch(f"{LEGACY}/{legacy_id}", headers=auth("patient_a"),
                        json={"action": "revoke"}).status_code == 200
    assert confirm(client, auth, legacy_id).status_code == 409
    assert "release_simulated" not in support.events(legacy_id)


def test_simulation_approval_and_check_in_are_patient_scoped(client, auth):
    legacy_id = sealed_message(client, auth)
    support = client.app.state.support_service
    for identity, code in (("caregiver_a", "FORBIDDEN"), ("trusted_a", "FORBIDDEN"), ("patient_b", "NOT_FOUND")):
        other = caller(auth, identity)
        with pytest.raises(ApiError, match=code):
            support.set_legacy_simulation_consent(other, legacy_id, True)
        with pytest.raises(ApiError, match=code):
            support.record_legacy_simulation_check_in(other, legacy_id)

    with pytest.raises(ApiError, match="CONSENT_REQUIRED"):
        support.record_legacy_simulation_check_in(caller(auth, "patient_a"), legacy_id)
    assert event_types(confirm(client, auth, legacy_id))[-1] == "release_blocked"


def test_parallel_confirmations_produce_one_simulation(client, auth):
    legacy_id = sealed_message(client, auth)
    patient = caller(auth, "patient_a")
    support = client.app.state.support_service
    support.set_legacy_simulation_consent(patient, legacy_id, True)
    support.record_legacy_simulation_check_in(patient, legacy_id)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: confirm(client, auth, legacy_id), range(4)))
    assert all(event_types(response) == ["confirmation_received", "release_simulated"] for response in results)
    assert all(response.json() == results[0].json() for response in results)
    assert support.events(legacy_id) == ["confirmation_received", "release_simulated"]


def test_demo_command_configures_simulation_on_shared_sqlite(monkeypatch, tmp_path, auth, no_network):
    monkeypatch.setenv("THUNAI_SQLITE_PATH", str(tmp_path / "demo.sqlite3"))
    app = create_app()
    with closing(app.state.support_service.repo.db), TestClient(app) as client:
        legacy_id = sealed_message(client, auth)
        token = auth("patient_a")["Authorization"].removeprefix("Bearer ")
        monkeypatch.setattr(simulation_cli, "getpass", lambda _: token)
        simulation_cli.main(["approve", legacy_id])
        simulation_cli.main(["check-in", legacy_id])
        assert event_types(confirm(client, auth, legacy_id)) == ["confirmation_received", "release_simulated"]
