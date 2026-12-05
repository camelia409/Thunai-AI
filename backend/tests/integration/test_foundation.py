import ast
import sys
from pathlib import Path

from app.main import create_app

BACKEND = Path(__file__).resolve().parents[2]
FROZEN_PREFIXES = ("/v1/conversation/", "/v1/voice/", "/v1/support/")


def test_only_frozen_api_prefixes():
    paths = set(create_app().openapi()["paths"])
    for p in paths:
        assert p == "/health" or p.startswith(FROZEN_PREFIXES), p
    for prefix in FROZEN_PREFIXES:
        assert any(p.startswith(prefix) for p in paths), prefix


def test_no_companionai_imports_in_source():
    offenders = []
    for py in (BACKEND / "app").rglob("*.py"):
        tree = ast.parse(py.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            offenders += [f"{py}:{n}" for n in names if "companion" in n.lower()]
    assert offenders == []


def test_no_companionai_on_path_or_loaded():
    create_app()
    assert not any("companionai" in p.lower() for p in sys.path)
    for mod in list(sys.modules.values()):
        f = (getattr(mod, "__file__", None) or "").lower()
        assert "companionai" not in f, f
