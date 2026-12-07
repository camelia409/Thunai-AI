import os
import socket

# A02 test isolation - runs BEFORE app.main is imported (it builds an app at import):
# never load the developer's root .env, and drop any shell credentials, live-mode
# switches or persistent-database paths so every test starts mock + in-memory.
os.environ["THUNAI_DOTENV"] = "0"
_ISOLATE = ("GROQ_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY", "SARVAM_API_KEY", "AZURE_SPEECH_KEY",
            "AZURE_SPEECH_REGION", "NEO4J_URI", "NEO4J_USERNAME", "NEO4J_PASSWORD", "MOCK_MODE",
            "THUNAI_MOCK_MODE", "LLM_PROVIDER", "THUNAI_LLM_PROVIDER", "LLM_FALLBACK_PROVIDERS",
            "STT_PROVIDER", "TTS_PROVIDER", "THUNAI_SQLITE_PATH", "THUNAI_SUPPORT_DB")
for _var in _ISOLATE:
    os.environ.pop(_var, None)

import pytest  # noqa: E402
from fastapi.testclient import TestClient

from app.core.auth.demo_users import DEMO_USERS
from app.core.auth.tokens import issue_token
from app.main import create_app


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


@pytest.fixture
def auth():
    """auth('patient_a') -> Authorization headers for a synthetic demo user."""
    def _headers(name: str, **kw) -> dict:
        u = DEMO_USERS[name]
        return {"Authorization": f"Bearer {issue_token(u['user_id'], u['role'], u['patient_id'], **kw)}"}
    return _headers


class NetworkBlocked(RuntimeError):
    pass


LOCAL = {"127.0.0.1", "::1", "localhost"}


@pytest.fixture
def no_network(monkeypatch):
    """Fail on any EXTERNAL connection or DNS lookup. Loopback stays allowed
    (Windows asyncio uses a loopback socketpair internally)."""
    real_connect, real_connect_ex, real_gai = socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo

    def _check(address):
        host = address[0] if isinstance(address, tuple) else address
        if host not in LOCAL:
            raise NetworkBlocked(f"external network access attempted in mock mode: {host}")

    def connect(self, address):
        _check(address)
        return real_connect(self, address)

    def connect_ex(self, address):
        _check(address)
        return real_connect_ex(self, address)

    def getaddrinfo(host, *args, **kwargs):
        _check((host,))
        return real_gai(host, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    return NetworkBlocked
