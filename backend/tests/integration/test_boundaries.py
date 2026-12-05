"""Module boundary rules (owner: Abi)."""
import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "app"
MODULES = ["conversation", "voice", "support"]
PROVIDER_SDKS = {"openai", "anthropic", "google", "groq", "ollama", "litellm", "langchain_openai", "mistralai", "cohere"}


def _imports(py: Path):
    for node in ast.walk(ast.parse(py.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from (a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            yield node.module


def test_modules_do_not_import_each_other():
    for mod in MODULES:
        for py in (APP / "modules" / mod).rglob("*.py"):
            for name in _imports(py):
                for other in set(MODULES) - {mod}:
                    assert not name.startswith(f"app.modules.{other}"), f"{py}: {name}"


def test_core_does_not_import_modules():
    for py in (APP / "core").rglob("*.py"):
        assert not any(n.startswith("app.modules") for n in _imports(py)), py


def test_no_provider_sdk_outside_gateway():
    for py in APP.rglob("*.py"):
        if (APP / "core" / "llm") in py.parents:
            continue
        for name in _imports(py):
            assert name.split(".")[0] not in PROVIDER_SDKS, f"{py}: {name}"
