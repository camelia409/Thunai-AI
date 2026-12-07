"""A02: .env loading, DB path unification, live gateway (fake transports only - no network)."""
import json

import httpx
import pytest

from app.core.config import Settings, load_env_file, support_db_path
from app.core.contracts.schemas import ResolvedLanguage as L
from app.core.errors import ApiError
from app.core.llm.gateway import GeminiProvider, GroqProvider, build_gateway

MSG = [{"role": "user", "content": "I feel scared", "context": {"emotion": "fearful", "memory": ["Meena"]}}]


# ---------- .env loading ----------
def test_env_file_never_overrides_shell_and_parses(monkeypatch, tmp_path):
    env = tmp_path / ".env"
    env.write_text('# c\nA02_X=from_file\nA02_Y="quoted value"\nexport A02_Z=z # note\nBAD LINE\n', encoding="utf-8")
    monkeypatch.setenv("THUNAI_DOTENV", "1")
    monkeypatch.setenv("A02_X", "from_shell")
    for k in ("A02_Y", "A02_Z"):
        monkeypatch.delenv(k, raising=False)
    assert load_env_file(env) == 2
    import os
    assert os.environ["A02_X"] == "from_shell"
    assert os.environ["A02_Y"] == "quoted value" and os.environ["A02_Z"] == "z"
    for k in ("A02_Y", "A02_Z"):
        monkeypatch.delenv(k)


def test_env_file_disabled_in_tests(tmp_path):
    env = tmp_path / ".env"
    env.write_text("A02_NEVER=1\n", encoding="utf-8")
    assert load_env_file(env) == 0  # conftest sets THUNAI_DOTENV=0


# ---------- DB path ----------
def test_db_path_canonical_legacy_and_default(monkeypatch, tmp_path):
    monkeypatch.delenv("THUNAI_SQLITE_PATH", raising=False)
    monkeypatch.delenv("THUNAI_SUPPORT_DB", raising=False)
    assert support_db_path() == ":memory:"
    monkeypatch.setenv("THUNAI_SUPPORT_DB", str(tmp_path / "legacy.sqlite3"))
    assert support_db_path() == str(tmp_path / "legacy.sqlite3")          # R02 name still works
    monkeypatch.setenv("THUNAI_SQLITE_PATH", str(tmp_path / "canon.db"))
    assert support_db_path() == str(tmp_path / "canon.db")                # canonical wins
    monkeypatch.setenv("THUNAI_SQLITE_PATH", "data/x.db")
    from app.core.config import ROOT
    assert support_db_path() == str(ROOT / "data/x.db")                   # relative -> repo root


def test_documented_path_persists_across_app_restart(monkeypatch, tmp_path, auth):
    from fastapi.testclient import TestClient

    from app.main import create_app
    monkeypatch.setenv("THUNAI_SQLITE_PATH", str(tmp_path / "thunai.db"))
    a = create_app()
    with TestClient(a) as c:
        assert c.put("/v1/support/consent", headers=auth("patient_a"),
                     json={"scope": "memory", "granted": True}).json()["version"] == 2
    a.state.support_service.repo.db.close()
    b = create_app()
    with TestClient(b) as c:
        st = {i["scope"]: i for i in c.get("/v1/support/consent", headers=auth("patient_a")).json()["items"]}
        assert st["memory"]["granted"] is True and st["memory"]["version"] == 2
    b.state.support_service.repo.db.close()


# ---------- gateway ----------
def _transport(log, replies):
    it = iter(replies)

    def handler(req: httpx.Request):
        log.append(req)
        status, body = next(it)
        return httpx.Response(status, json=body)
    return httpx.MockTransport(handler)


GROQ_OK = (200, {"choices": [{"message": {"content": "<think>plan</think>I'm here with you."}}]})
GEMINI_OK = (200, {"candidates": [{"content": {"parts": [{"text": "நான் உங்களுடன் இருக்கிறேன்."}]}}]})
LIVE = Settings(mock_mode=False, llm_provider="groq", llm_fallback_providers=("gemini",))


def test_english_routes_to_groq_with_configured_model(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "synthetic-groq")
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-gem")
    log = []
    gw = build_gateway(False, "groq", ("gemini",), Settings(mock_mode=False, groq_model="m-en"),
                       _transport(log, [GROQ_OK]))
    assert gw.generate(system="S", messages=MSG, language=L.en) == "I'm here with you."  # <think> stripped
    assert gw.is_mock is False and gw.last_provider == "groq" and len(log) == 1
    body = json.loads(log[0].content)
    assert log[0].url.host == "api.groq.com" and body["model"] == "m-en"
    assert log[0].headers["authorization"] == "Bearer synthetic-groq"
    assert "Meena" in body["messages"][0]["content"] and body["messages"][1]["content"] == "I feel scared"


@pytest.mark.parametrize("lang", [L.ta, L.mixed])
def test_tamil_and_mixed_route_to_gemini_key_in_header(monkeypatch, lang):
    monkeypatch.setenv("GROQ_API_KEY", "synthetic-groq")
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-gem")
    log = []
    gw = build_gateway(False, "groq", ("gemini",), Settings(mock_mode=False, gemini_model="g-ta"),
                       _transport(log, [GEMINI_OK]))
    assert gw.generate(system="S", messages=MSG, language=lang) == "நான் உங்களுடன் இருக்கிறேன்."
    assert gw.last_provider == "gemini" and "g-ta:generateContent" in str(log[0].url)
    assert "key=" not in str(log[0].url) and log[0].headers["x-goog-api-key"] == "synthetic-gem"


def test_fallback_to_second_provider_on_error(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "a")
    monkeypatch.setenv("GEMINI_API_KEY", "b")
    log = []
    gw = build_gateway(False, "groq", ("gemini",), LIVE, _transport(log, [(500, {}), GEMINI_OK]))
    assert gw.generate(system="S", messages=MSG, language=L.en).startswith("நான்")
    assert [r.url.host for r in log] == ["api.groq.com", "generativelanguage.googleapis.com"]


def test_live_mode_never_falls_back_to_mock(monkeypatch):
    for k in ("GROQ_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    log = []
    gw = build_gateway(False, "groq", ("gemini", "mock"), LIVE, _transport(log, []))
    assert gw.is_mock is False and all(not p.is_mock for p in gw.providers)
    with pytest.raises(ApiError) as e:
        gw.generate(system="S", messages=MSG, language=L.en)
    assert e.value.code == "PROVIDER_UNAVAILABLE" and log == []  # missing keys: no network at all


def test_empty_reply_and_timeout_fall_through_to_unavailable(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "a")
    monkeypatch.setenv("GEMINI_API_KEY", "b")

    def handler(req):
        if req.url.host == "api.groq.com":
            return httpx.Response(200, json={"choices": [{"message": {"content": "<think>x</think>  "}}]})
        raise httpx.ReadTimeout("slow", request=req)
    gw = build_gateway(False, "groq", ("gemini",), LIVE, httpx.MockTransport(handler))
    with pytest.raises(ApiError) as e:
        gw.generate(system="S", messages=MSG, language=L.en)
    assert e.value.code == "PROVIDER_UNAVAILABLE"


def test_timeouts_are_bounded():
    p = GroqProvider("m", timeout_s=7)
    assert p.timeout.read == 7 and p.timeout.connect == 5
    assert GeminiProvider("m").timeout.read == 20


def test_mock_mode_gateway_is_mock_and_offline(no_network):
    gw = build_gateway(True, "groq", ("gemini",))
    assert gw.is_mock and gw.generate(system="S", messages=MSG, language=L.ta)


def test_llm_model_overrides_primary_only():
    gw = build_gateway(False, "groq", ("gemini",), Settings(mock_mode=False, llm_model="x-primary"))
    assert [(p.name, p.model) for p in gw.providers] == [("groq", "x-primary"), ("gemini", "gemini-2.5-flash")]


def test_total_deadline_spans_providers(monkeypatch):
    """A slow first provider consumes the TOTAL budget; the second is skipped, no hang."""
    import time
    monkeypatch.setenv("GROQ_API_KEY", "a")
    monkeypatch.setenv("GEMINI_API_KEY", "b")
    hosts = []

    def handler(req):
        hosts.append(req.url.host)
        time.sleep(0.8)  # slower than the whole budget
        return httpx.Response(200, json={"choices": [{"message": {"content": "late"}}]})
    gw = build_gateway(False, "groq", ("gemini",), Settings(mock_mode=False, llm_deadline_s=0.6),
                       httpx.MockTransport(handler))
    t0 = time.monotonic()
    with pytest.raises(ApiError) as e:
        gw.generate(system="S", messages=MSG, language=L.en)
    assert e.value.code == "PROVIDER_UNAVAILABLE"
    assert hosts == ["api.groq.com"] and time.monotonic() - t0 < 1.5  # gemini never attempted
