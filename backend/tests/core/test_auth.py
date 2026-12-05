import subprocess
import sys
import time
from pathlib import Path

import jwt
import pytest

from app.core.auth.tokens import DEMO_INSECURE_SECRET, issue_token, signing_secret

ROOT = Path(__file__).resolve().parents[3]
REPLY = "/v1/conversation/reply"


def _err(r, status, code):
    assert r.status_code == status, r.text
    body = r.json()
    assert body["code"] == code and body["request_id"].startswith("req_")
    assert set(body) == {"code", "message", "request_id"}


def test_missing_token(client):
    _err(client.post(REPLY, json={"text": "hi"}), 401, "UNAUTHENTICATED")


def test_malformed_and_wrong_scheme(client):
    _err(client.post(REPLY, json={"text": "hi"}, headers={"Authorization": "Bearer not.a.jwt"}), 401, "UNAUTHENTICATED")
    _err(client.post(REPLY, json={"text": "hi"}, headers={"Authorization": "Basic abc"}), 401, "UNAUTHENTICATED")


def test_tampered_token(client, auth):
    token = auth("patient_a")["Authorization"].split()[1]
    head, payload, sig = token.split(".")
    tampered = f"{head}.{payload}.{sig[:-2]}{'AA' if sig[-2:] != 'AA' else 'BB'}"
    _err(client.post(REPLY, json={"text": "hi"}, headers={"Authorization": f"Bearer {tampered}"}), 401, "UNAUTHENTICATED")


def test_forged_with_other_secret(client):
    forged = jwt.encode({"sub": "usr_demo_pat01", "role": "patient", "patient_id": "pat_demo01", "iss": "thunai-demo",
                         "iat": int(time.time()), "exp": int(time.time()) + 60}, "x" * 40, algorithm="HS256")
    _err(client.post(REPLY, json={"text": "hi"}, headers={"Authorization": f"Bearer {forged}"}), 401, "UNAUTHENTICATED")


def test_expired_token(client, auth):
    h = auth("patient_a", ttl_seconds=60, now=int(time.time()) - 3600)
    _err(client.post(REPLY, json={"text": "hi"}, headers=h), 401, "UNAUTHENTICATED")


def test_signed_token_not_matching_role_assignment(client):
    t = issue_token("usr_demo_pat01", "patient", "pat_demo02")  # validly signed, wrong patient scope
    _err(client.post(REPLY, json={"text": "hi"}, headers={"Authorization": f"Bearer {t}"}), 401, "UNAUTHENTICATED")


def test_client_cannot_override_patient_identity(client, auth):
    _err(client.post(REPLY, json={"text": "hi", "patient_id": "pat_demo02"}, headers=auth("patient_a")), 400,
         "VALIDATION_ERROR")
    r = client.post("/v1/support/mood", json={"label": "calm", "intensity": 2},
                    headers={**auth("patient_a"), "X-Patient-Id": "pat_demo02"})
    assert r.status_code == 201
    assert client.get("/v1/support/mood", headers=auth("patient_b")).json()["count"] == 0
    assert client.get("/v1/support/mood", headers=auth("patient_a")).json()["count"] == 1


def test_role_not_permitted(client, auth):
    _err(client.post(REPLY, json={"text": "hi"}, headers=auth("caregiver_a")), 403, "FORBIDDEN")


def test_insecure_secret_rejected_outside_demo(monkeypatch):
    monkeypatch.setenv("THUNAI_ENV", "production")
    monkeypatch.delenv("THUNAI_AUTH_SECRET", raising=False)
    with pytest.raises(RuntimeError):
        signing_secret()
    monkeypatch.setenv("THUNAI_AUTH_SECRET", DEMO_INSECURE_SECRET)
    with pytest.raises(RuntimeError):
        signing_secret()
    monkeypatch.setenv("THUNAI_AUTH_SECRET", "s" * 48)
    assert signing_secret() == "s" * 48


def test_issue_demo_token_script():
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / "issue_demo_token.py"), "patient_b", "--ttl", "60"],
                         capture_output=True, text=True, check=True).stdout.strip()
    claims = jwt.decode(out, signing_secret(), algorithms=["HS256"], issuer="thunai-demo")
    assert (claims["sub"], claims["role"], claims["patient_id"]) == ("usr_demo_pat02", "patient", "pat_demo02")
