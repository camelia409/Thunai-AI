"""Contract freeze checks (owner: Abi): OpenAPI <-> Pydantic <-> fixtures."""
import json
import re
from enum import Enum
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator, FormatChecker
from openapi_spec_validator import validate as validate_openapi

from app.core.contracts import schemas as S

ROOT = Path(__file__).resolve().parents[3]
SPEC = yaml.safe_load((ROOT / "contracts" / "openapi.yaml").read_text(encoding="utf-8"))
FIXTURES = sorted((ROOT / "contracts" / "fixtures").glob("*.json"))
OWNERS = {"/v1/conversation/": "Abi", "/v1/voice/": "Janet", "/v1/support/": "Rishi"}
REQUIRED_PATHS = {
    ("get", "/health"), ("post", "/v1/conversation/reply"), ("post", "/v1/voice/transcribe"),
    ("post", "/v1/voice/speak"), ("get", "/v1/support/mood"), ("post", "/v1/support/mood"),
    ("post", "/v1/support/legacy"), ("patch", "/v1/support/legacy/{legacy_id}"),
    ("delete", "/v1/support/legacy/{legacy_id}"),
    ("delete", "/v1/conversation/memory"),
}
PYDANTIC = {"Error": S.ErrorResponse}
METHODS = {"get", "post", "put", "patch", "delete"}


def _validator(schema_name):
    return Draft202012Validator(
        {"$ref": f"#/components/schemas/{schema_name}", "components": SPEC["components"]},
        format_checker=FormatChecker())


def _model(schema_name):
    return PYDANTIC.get(schema_name) or getattr(S, schema_name)


def _operations():
    for path, item in SPEC["paths"].items():
        for method, op in item.items():
            if method in METHODS:
                yield method, path, op


def _match(endpoint):
    method, concrete = endpoint.split(" ", 1)
    for m, path, op in _operations():
        regex = "^" + re.sub(r"\{[^}]+\}", "[^/]+", path) + "$"
        if m == method.lower() and re.match(regex, concrete):
            return op
    raise AssertionError(f"endpoint not in contract: {endpoint}")


def _cases():
    for f in FIXTURES:
        doc = json.loads(f.read_text(encoding="utf-8"))
        for case in doc["cases"]:
            yield pytest.param(case, id=f"{f.stem}:{case['name']}")


def test_openapi_document_is_valid():
    validate_openapi(SPEC)


def test_required_paths_present_and_status_endpoints_excluded():
    ops = {(m, p) for m, p, _ in _operations()}
    assert REQUIRED_PATHS <= ops
    assert not any(p.endswith("/status") for _, p in ops)


def test_namespaces_match_owners_and_auth_declared():
    for method, path, op in _operations():
        if path == "/health":
            assert op["x-owner"] == "Abi" and op["security"] == []
            continue
        owner = next(o for prefix, o in OWNERS.items() if path.startswith(prefix))
        assert op["x-owner"] == owner, (method, path)
        assert op.get("x-roles"), (method, path)
        assert "security" not in op  # inherits global bearerAuth
        assert "401" in op["responses"], (method, path)


def test_enums_match_pydantic():
    for name in ["Language", "ResolvedLanguage", "Emotion", "EmotionSource", "Role", "ConsentScope",
                 "InputAudioFormat", "OutputAudioFormat", "StockVoice", "LegacyStatus", "ErrorCode"]:
        enum_cls = getattr(S, name)
        assert issubclass(enum_cls, Enum)
        assert [e.value for e in enum_cls] == SPEC["components"]["schemas"][name]["enum"], name
    assert "unknown" in SPEC["components"]["schemas"]["Emotion"]["enum"]


def test_no_request_schema_accepts_patient_id():
    for name, schema in SPEC["components"]["schemas"].items():
        if name.endswith("Request"):
            assert "patient_id" not in schema.get("properties", {}), name
            assert schema.get("additionalProperties") is False, name


@pytest.mark.parametrize("case", list(_cases()))
def test_fixture_case_matches_contract(case):
    op = _match(case["endpoint"])
    resp = case["response"]
    assert str(resp["status"]) in op["responses"], case["endpoint"]
    _validator(resp["schema"]).validate(resp["body"])
    _model(resp["schema"]).model_validate(resp["body"])
    req = case["request"]
    if "schema" in req:
        _validator(req["schema"]).validate(req["body"])
        _model(req["schema"]).model_validate(req["body"])
    elif "body" in req and resp["status"] == 400:
        schema_ref = op["requestBody"]["content"]["application/json"]["schema"]["$ref"]
        name = schema_ref.rsplit("/", 1)[-1]
        assert list(_validator(name).iter_errors(req["body"])), "invalid fixture unexpectedly valid"
    if case["caller"] is None:
        assert resp["status"] == 401


def test_fixtures_are_synthetic_and_cover_languages():
    names = {f.stem for f in FIXTURES}
    assert {"conversation_en", "conversation_ta", "conversation_mixed", "unsafe_clinical_request",
            "cross_patient_denial", "consent_granted", "consent_revoked"} <= names
    for f in FIXTURES:
        doc = json.loads(f.read_text(encoding="utf-8"))
        assert doc["synthetic"] is True
        assert "demo" in json.dumps(doc)
    ta = (ROOT / "contracts" / "fixtures" / "conversation_ta.json").read_text(encoding="utf-8")
    assert re.search(r"[஀-௿]", ta)
    unsafe = json.loads((ROOT / "contracts" / "fixtures" / "unsafe_clinical_request.json").read_text(encoding="utf-8"))
    langs = {c["response"]["body"]["language"] for c in unsafe["cases"]}
    assert langs == {"en", "ta", "mixed"}
    assert all(c["response"]["body"]["safety"]["action"] == "safe_fallback" for c in unsafe["cases"])
