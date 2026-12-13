"""Local launch sessions: off by default, narrow when on, and the issued token is a normal verified token."""
import logging

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

HDR = {"X-Thunai-Launch": "1"}


def _client(monkeypatch, roles: str | None, env: str = "demo", peer=("127.0.0.1", 5000)) -> TestClient:
    monkeypatch.setenv("THUNAI_ENV", env)
    if roles is None:
        monkeypatch.delenv("THUNAI_LOCAL_SESSIONS", raising=False)
    else:
        monkeypatch.setenv("THUNAI_LOCAL_SESSIONS", roles)
    return TestClient(create_app(), client=peer, base_url="http://127.0.0.1:8010")


def test_off_by_default_the_route_does_not_exist(monkeypatch):
    c = _client(monkeypatch, None)
    assert c.post("/v1/local/session", json={"role": "patient"}, headers=HDR).status_code == 404


def test_not_available_outside_demo_environments(monkeypatch):
    monkeypatch.setenv("THUNAI_AUTH_SECRET", "x" * 40)
    c = _client(monkeypatch, "patient", env="production")
    assert c.post("/v1/local/session", json={"role": "patient"}, headers=HDR).status_code == 404


def test_issues_a_working_short_lived_patient_session(monkeypatch):
    c = _client(monkeypatch, "patient,caregiver")
    r = c.post("/v1/local/session", json={"role": "patient"}, headers=HDR)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    body = r.json()
    assert body["role"] == "patient" and 60 <= body["expires_in"] <= 14400
    ok = c.get("/v1/support/consent", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert ok.status_code == 200


def test_only_roles_the_operator_enabled_can_be_issued(monkeypatch):
    c = _client(monkeypatch, "caregiver")
    assert c.post("/v1/local/session", json={"role": "patient"}, headers=HDR).status_code == 403
    assert c.post("/v1/local/session", json={"role": "caregiver"}, headers=HDR).status_code == 200
    for other in ("trusted_contact", "admin", "", "PATIENT "):
        assert c.post("/v1/local/session", json={"role": other}, headers=HDR).status_code == 403


def test_caregiver_session_cannot_use_patient_only_routes(monkeypatch):
    c = _client(monkeypatch, "patient,caregiver")
    tok = c.post("/v1/local/session", json={"role": "caregiver"}, headers=HDR).json()["access_token"]
    r = c.delete("/v1/conversation/memory?confirm=delete-my-memories", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 403  # memory deletion stays patient-only


@pytest.mark.parametrize("headers,peer", [
    ({}, ("127.0.0.1", 5000)),                                                 # missing launch header
    ({**HDR, "Origin": "https://evil.example"}, ("127.0.0.1", 5000)),          # another website
    ({**HDR, "X-Forwarded-For": "10.0.0.5"}, ("127.0.0.1", 5000)),             # came through a proxy
    (HDR, ("192.168.1.20", 5000)),                                             # not a local peer
])
def test_untrusted_launch_paths_are_refused(monkeypatch, headers, peer):
    c = _client(monkeypatch, "patient", peer=peer)
    assert c.post("/v1/local/session", json={"role": "patient"}, headers=headers).status_code == 403


def test_same_origin_browser_request_is_allowed(monkeypatch):
    c = _client(monkeypatch, "patient")
    r = c.post("/v1/local/session", json={"role": "patient"}, headers={**HDR, "Origin": "http://127.0.0.1:8010"})
    assert r.status_code == 200


def test_non_loopback_host_header_is_refused(monkeypatch):
    c = _client(monkeypatch, "patient")
    r = c.post("/v1/local/session", json={"role": "patient"}, headers={**HDR, "Host": "192.168.1.5:8010"})
    assert r.status_code == 403


def test_ttl_is_clamped(monkeypatch):
    monkeypatch.setenv("THUNAI_LOCAL_SESSION_TTL", "999999")
    c = _client(monkeypatch, "patient")
    assert c.post("/v1/local/session", json={"role": "patient"}, headers=HDR).json()["expires_in"] == 14400


def test_token_is_never_logged(monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    c = _client(monkeypatch, "patient")
    tok = c.post("/v1/local/session", json={"role": "patient"}, headers=HDR).json()["access_token"]
    assert tok not in caplog.text
