"""I06: server-side environment guard for SIMULATED legacy release. Synthetic data only, no network.

Only local demo environments (development, test, demo) may simulate a release. Staging, production and any
unknown environment name must refuse, whatever MOCK_MODE says and even when approval + check-in exist.
"""
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from app.core.auth.tokens import verify_token
from app.core.config import get_settings
from app.main import create_app
from app.modules.support import simulation_cli
from app.modules.support.service import ENV_BLOCK_REASON, RELEASE_BLOCK_REASON
from app.modules.voice.providers import tone_wav

LEGACY = "/v1/support/legacy"
CONFIRM = {"attestation": True, "simulation": True}
STRONG = "synthetic-i06-signing-key-for-tests-only-0123456789"


@pytest.fixture
def make_app(monkeypatch, tmp_path):
    def _make(env: str, mock: bool):
        monkeypatch.setenv("THUNAI_ENV", env)
        monkeypatch.setenv("MOCK_MODE", "true" if mock else "false")
        monkeypatch.setenv("LLM_PROVIDER", "mock")
        monkeypatch.setenv("THUNAI_AUTH_SECRET", STRONG)  # non-demo envs require a strong secret
        monkeypatch.setenv("THUNAI_SQLITE_PATH", str(tmp_path / "i06.sqlite3"))
        get_settings.cache_clear()
        return create_app()
    yield _make
    get_settings.cache_clear()


def _approved_sealed_message(client, auth):
    patient = auth("patient_a")
    draft = client.post(LEGACY, headers=patient,
                        data={"title": "Synthetic I06", "language": "en", "original_recording": "true",
                              "trusted_contact_id": "tct_demo0001"},
                        files={"audio": ("synthetic.wav", tone_wav(1), "audio/wav")})
    assert draft.status_code == 201, draft.text
    legacy_id = draft.json()["id"]
    assert client.patch(f"{LEGACY}/{legacy_id}", headers=patient, json={"action": "seal"}).status_code == 200
    support = client.app.state.support_service
    who = verify_token(patient["Authorization"].removeprefix("Bearer "))
    support.set_legacy_simulation_consent(who, legacy_id, True)  # existing approval
    support.record_legacy_simulation_check_in(who, legacy_id)     # and a later check-in
    return legacy_id


def _confirm(client, auth, legacy_id):
    r = client.post(f"{LEGACY}/{legacy_id}/confirm", headers=auth("trusted_a"), json=CONFIRM)
    assert r.status_code == 200, r.text
    body = r.json()
    assert all(e["simulated"] is True for e in body["events"])
    return body


ALLOWED = [(e, m) for e in ("development", "test", "demo", "DEMO", "") for m in (True, False)]
BLOCKED = [(e, m) for e in ("staging", "production", "Production", "prod", "qa", " staging ") for m in (True, False)]


@pytest.mark.parametrize("env,mock", ALLOWED)
def test_demo_environments_may_simulate_after_approval_and_check_in(make_app, auth, no_network, env, mock):
    app = make_app(env, mock)
    with closing(app.state.support_service.repo.db), TestClient(app) as client:
        legacy_id = _approved_sealed_message(client, auth)
        body = _confirm(client, auth, legacy_id)
        assert body["status"] == "released_simulated"
        assert [e["event_type"] for e in body["events"]] == ["confirmation_received", "release_simulated"]


@pytest.mark.parametrize("env,mock", BLOCKED)
def test_staging_and_production_never_simulate_even_with_mock_mode_and_approvals(make_app, auth, no_network,
                                                                                  env, mock):
    # Seed valid decisions in demo and reopen the same SQLite file in the target environment.
    demo = make_app("demo", True)
    with closing(demo.state.support_service.repo.db), TestClient(demo) as client:
        legacy_id = _approved_sealed_message(client, auth)

    app = make_app(env, mock)
    assert get_settings().mock_mode is mock
    with closing(app.state.support_service.repo.db), TestClient(app) as client:
        for _ in range(2):  # repeated confirmations stay blocked
            body = _confirm(client, auth, legacy_id)
            assert body["status"] == "sealed"
            assert [e["event_type"] for e in body["events"]] == ["confirmation_received", "release_blocked"]
            assert body["events"][1]["reason"] == ENV_BLOCK_REASON
        support = client.app.state.support_service
        assert "release_simulated" not in support.events(legacy_id)  # audit trail kept, no release
        assert support.events(legacy_id).count("release_blocked") == 2
        assert client.get(LEGACY, headers=auth("patient_a")).json()["items"][0]["status"] == "sealed"
        # trusted-contact verification and patient isolation still apply first
        assert client.post(f"{LEGACY}/{legacy_id}/confirm", headers=auth("patient_a"), json=CONFIRM).status_code == 403
        assert client.get(LEGACY, headers=auth("patient_b")).json()["items"] == []


def test_approvals_made_in_demo_do_not_release_after_switch_to_production(make_app, auth, no_network, monkeypatch):
    app = make_app("demo", True)
    with closing(app.state.support_service.repo.db), TestClient(app) as client:
        legacy_id = _approved_sealed_message(client, auth)
        monkeypatch.setenv("THUNAI_ENV", "production")  # same database, server now production
        body = _confirm(client, auth, legacy_id)
        assert body["status"] == "sealed" and body["events"][1]["reason"] == ENV_BLOCK_REASON
        monkeypatch.setenv("THUNAI_ENV", "demo")  # back in demo, the stored approval still works
        assert _confirm(client, auth, legacy_id)["status"] == "released_simulated"


def test_demo_without_check_in_still_blocked_for_the_original_reason(make_app, auth, no_network):
    app = make_app("demo", True)
    with closing(app.state.support_service.repo.db), TestClient(app) as client:
        patient = auth("patient_a")
        draft = client.post(LEGACY, headers=patient,
                            data={"title": "Synthetic I06", "language": "en", "original_recording": "true",
                                  "trusted_contact_id": "tct_demo0001"},
                            files={"audio": ("synthetic.wav", tone_wav(1), "audio/wav")})
        legacy_id = draft.json()["id"]
        client.patch(f"{LEGACY}/{legacy_id}", headers=patient, json={"action": "seal"})
        body = _confirm(client, auth, legacy_id)
        assert body["status"] == "sealed" and body["events"][1]["reason"] == RELEASE_BLOCK_REASON


@pytest.mark.parametrize("env", ["staging", "production"])
@pytest.mark.parametrize("mock", ["true", "false"])
def test_cli_stays_strictly_demo_only_even_in_mock_mode(monkeypatch, capsys, env, mock):
    monkeypatch.setenv("THUNAI_ENV", env)
    monkeypatch.setenv("MOCK_MODE", mock)
    monkeypatch.setenv("THUNAI_DOTENV", "0")
    get_settings.cache_clear()
    try:
        with pytest.raises(SystemExit) as rejected:
            simulation_cli.main(["approve", "lgm_synthetic"])
        assert rejected.value.code == 2
        assert "local synthetic demo environments" in capsys.readouterr().err
    finally:
        get_settings.cache_clear()
