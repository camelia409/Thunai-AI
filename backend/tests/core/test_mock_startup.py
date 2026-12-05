from fastapi.testclient import TestClient

from app.core.config import CREDENTIAL_VARS, credential_status, get_settings

MODE_VARS = ("MOCK_MODE", "THUNAI_MOCK_MODE", "LLM_PROVIDER", "THUNAI_LLM_PROVIDER",
             "STT_PROVIDER", "TTS_PROVIDER", "LLM_FALLBACK_PROVIDERS", "GRAPH_MEMORY_ENABLED",
             "MEMORY_BACKEND", "OPENAI_API_KEY", "ANTHROPIC_API_KEY")


def test_app_starts_in_mock_mode_without_credentials(monkeypatch):
    for var in CREDENTIAL_VARS + MODE_VARS:
        monkeypatch.delenv(var, raising=False)
    from app.main import create_app

    get_settings.cache_clear()
    try:
        s = get_settings()
        assert s.mock_mode is True
        assert (s.llm_provider, s.stt_provider, s.tts_provider) == ("mock", "mock", "mock")
        assert s.llm_fallback_providers == ()
        assert s.graph_memory_enabled is False
        assert not any(credential_status().values())
        with TestClient(create_app()) as c:
            assert c.get("/health").json()["mock_mode"] is True
    finally:
        get_settings.cache_clear()


def test_credential_status_reports_presence_only(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "synthetic-not-a-real-key")
    status = credential_status()
    assert status["GROQ_API_KEY"] is True
    assert "synthetic-not-a-real-key" not in repr(status)
    assert set(status) == set(CREDENTIAL_VARS)


def test_settings_lists_and_legacy_names(monkeypatch):
    monkeypatch.setenv("LLM_FALLBACK_PROVIDERS", "gemini, openrouter ,ollama")
    monkeypatch.delenv("MOCK_MODE", raising=False)
    monkeypatch.setenv("THUNAI_MOCK_MODE", "false")
    get_settings.cache_clear()
    try:
        s = get_settings()
        assert s.llm_fallback_providers == ("gemini", "openrouter", "ollama")
        assert s.mock_mode is False
    finally:
        get_settings.cache_clear()
