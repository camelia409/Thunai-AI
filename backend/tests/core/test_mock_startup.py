import os

from fastapi.testclient import TestClient

CREDENTIAL_VARS = ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GOOGLE_API_KEY",
                   "GROQ_API_KEY", "THUNAI_LLM_API_KEY", "THUNAI_MOCK_MODE",
                   "THUNAI_LLM_PROVIDER")


def test_app_starts_in_mock_mode_without_credentials(monkeypatch):
    for var in CREDENTIAL_VARS:
        monkeypatch.delenv(var, raising=False)
    from app.core.config import get_settings
    from app.main import create_app

    get_settings.cache_clear()
    try:
        settings = get_settings()
        assert settings.mock_mode is True
        assert settings.llm_provider == "mock"
        with TestClient(create_app()) as c:
            assert c.get("/health").status_code == 200
    finally:
        get_settings.cache_clear()
    assert not any(os.getenv(v) for v in CREDENTIAL_VARS)
