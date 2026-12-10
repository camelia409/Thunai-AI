"""Shared conversation-test fixtures (owner: Abi). Synthetic data only."""
import hashlib
import math
import re

import pytest

from app.core.storage import chroma as chroma_mod

_W = re.compile(r"[\w஀-௿]{3,}", re.UNICODE)


class FakeEmbedder:
    name = "fake:bow"
    calls = 0
    fail = False

    def __init__(self, *_, **__):
        pass

    def embed(self, texts, *, query):
        type(self).calls += 1
        if type(self).fail:
            raise ConnectionError("embedding service down")
        out = []
        for t in texts:
            v = [0.0] * 256
            for w in _W.findall(t.lower()):
                v[int(hashlib.md5(w.encode()).hexdigest(), 16) % 256] += 1.0
            n = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append([x / n if n else 0.0 for x in v] if any(v) else [1.0] + [0.0] * 255)
        return out


@pytest.fixture
def chroma_env(monkeypatch, tmp_path):
    FakeEmbedder.calls, FakeEmbedder.fail = 0, False
    monkeypatch.setattr(chroma_mod, "OllamaEmbedder", FakeEmbedder)
    monkeypatch.setenv("MEMORY_BACKEND", "chroma")
    monkeypatch.setenv("MEMORY_PREWARM", "0")  # A07: no background embedding thread in tests
    monkeypatch.setenv("THUNAI_CHROMA_DIR", str(tmp_path / "chroma"))
    monkeypatch.setenv("THUNAI_SQLITE_PATH", str(tmp_path / "thunai.db"))  # consent must persist too
    monkeypatch.setenv("MEMORY_MAX_DISTANCE", "0.8")  # bag-of-words scale (nomic default: 0.33)
    from app.core.config import get_settings
    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()
