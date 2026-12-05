"""End-to-end POC + contract conformance + no-network guarantee (owner: Abi)."""
import sys
from pathlib import Path

import httpx
import pytest
import yaml
from jsonschema import Draft202012Validator, FormatChecker

from app.main import create_app

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
from poc_demo import run_demo  # noqa: E402

SPEC = yaml.safe_load((ROOT / "contracts" / "openapi.yaml").read_text(encoding="utf-8"))


def _valid(schema: str, body) -> None:
    Draft202012Validator({"$ref": f"#/components/schemas/{schema}", "components": SPEC["components"]},
                         format_checker=FormatChecker()).validate(body)


def test_full_demo_flow_without_network(client, no_network):
    r = run_demo(client, log=lambda *_: None)
    assert r["transcribe"][0] == 200 and r["transcribe"][1]["mock"] is True
    s, t1 = r["turn1"]
    assert s == 200 and t1["emotion"]["label"] == "fearful" and t1["mock"] is True
    assert r["mood_denied"][1]["code"] == "CONSENT_REQUIRED"
    assert [i["label"] for i in r["mood_granted"][1]["items"]] == ["fearful"]
    assert r["speak"][1]["mock"] is True and r["audio"][0] == 200 and r["audio"][2] == "true"
    assert r["turn2"][1]["memory_used"] is True and "Meena" in r["turn2"][1]["reply_text"]
    assert r["b_reply"][1]["memory_used"] is False and "Meena" not in r["b_reply"][1]["reply_text"]
    assert r["b_session"] == 404 and r["b_mood"]["count"] == 0
    assert r["legacy"] == (201, 200, "For Meena, on her wedding day", 404, 204, 0)
    sealed, before, still, code, status, events = r["absence"]
    assert (sealed, before, still, code, status) == ("sealed", [], "sealed", 200, "sealed")
    assert events == ["confirmation_received", "release_blocked"]
    # contract conformance of every captured response body
    _valid("TranscriptionResponse", r["transcribe"][1])
    _valid("ConversationResponse", t1)
    _valid("ConversationResponse", r["turn2"][1])
    _valid("Error", r["mood_denied"][1])
    _valid("MoodListResponse", r["mood_granted"][1])
    _valid("SpeechResponse", r["speak"][1])


def test_network_guard_catches_attempts(no_network):
    with pytest.raises(no_network):
        httpx.get("https://example.com", timeout=2)


def test_app_routes_match_frozen_contract():
    spec_ops = {(m, p) for p, item in SPEC["paths"].items() for m in item if m in {"get", "post", "put", "patch", "delete"}}
    app_ops = {(m, p) for p, item in create_app().openapi()["paths"].items() for m in item}
    assert app_ops == spec_ops


def test_error_and_support_shapes_conform(client, auth):
    A = auth("patient_a")
    _valid("EmotionEvent", client.post("/v1/support/mood", headers=A, json={"label": "calm", "intensity": 2}).json())
    _valid("ConsentListResponse", client.get("/v1/support/consent", headers=A).json())
    _valid("ConsentState", client.put("/v1/support/consent", headers=A, json={"scope": "mood_sharing", "granted": True}).json())
    _valid("Error", client.get("/v1/support/legacy", headers={}).json())
    from app.modules.voice.providers import tone_wav
    lg = client.post("/v1/support/legacy", headers=A, data={"title": "t", "language": "en", "original_recording": "true",
                     "trusted_contact_id": "tct_demo0001"}, files={"audio": ("n.wav", tone_wav(1.0), "audio/wav")}).json()
    _valid("LegacyMessage", lg)
    _valid("LegacyListResponse", client.get("/v1/support/legacy", headers=A).json())
    client.patch(f"/v1/support/legacy/{lg['id']}", headers=A, json={"action": "seal"})
    _valid("LegacyConfirmResponse", client.post(f"/v1/support/legacy/{lg['id']}/confirm", headers=auth("trusted_a"),
                                                json={"attestation": True, "simulation": True}).json())
