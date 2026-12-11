"""Demo readiness check (owner: Abi). Used by check_demo.cmd and start_demo_live.cmd.

Reports AVAILABILITY only: key names are checked for presence, values are never printed or sent anywhere.
Network use is limited to localhost (Ollama on 127.0.0.1 and the local backend port).

  .venv\\Scripts\\python.exe scripts\\demo_check.py [--live] [--port 8010] [--preflight]
--preflight: only the checks the live backend needs; exit 1 on a blocking failure.
"""
import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
results: list[tuple[str, str, str]] = []  # (status, item, detail)


def add(status, item, detail=""):
    results.append((status, item, detail))


def run(cmd: list[str], timeout=60) -> str | None:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                             shell=os.name == "nt" and cmd[0] in ("flutter", "dart"))
        return (out.stdout or "") + (out.stderr or "")
    except (OSError, subprocess.TimeoutExpired):
        return None


def local_json(url: str, timeout=3):
    with urllib.request.urlopen(url, timeout=timeout) as r:  # localhost only
        return json.loads(r.read().decode("utf-8"))


def find_adb() -> str | None:
    found = shutil.which("adb")
    if found:
        return found
    for base in (os.getenv("ANDROID_HOME"), os.getenv("ANDROID_SDK_ROOT"),
                 os.path.join(os.getenv("LOCALAPPDATA", ""), "Android", "Sdk")):
        if base and (Path(base) / "platform-tools" / "adb.exe").is_file():
            return str(Path(base) / "platform-tools" / "adb.exe")
    return None


def check_python():
    add("OK", "Python", sys.version.split()[0] + f" ({sys.executable})")
    missing = []
    for mod in ("fastapi", "uvicorn", "httpx", "langgraph", "chromadb", "pydantic"):
        try:
            __import__(mod)
        except ImportError:
            missing.append(mod)
    add("FAIL" if missing else "OK", "Backend dependencies", "missing: " + ", ".join(missing) if missing else
        "fastapi, uvicorn, httpx, langgraph, chromadb, pydantic")
    try:
        __import__("edge_tts")
        add("OK", "Backup voice (edge-tts)", "installed (free, used when Sarvam fails or has no credits)")
    except ImportError:
        add("WARN", "Backup voice (edge-tts)", 'missing: .venv\\Scripts\\python -m pip install "edge-tts>=7.4"')
    return not missing


def check_keys():
    from app.core.config import load_env_file
    has_env = (ROOT / ".env").is_file()
    if has_env:
        load_env_file()  # fills os.environ in THIS process only; values are never printed
    add("OK" if has_env else "WARN", ".env file", "present (git-ignored)" if has_env else "absent: live mode needs it")
    ok = True
    for name, needed in (("GROQ_API_KEY", True), ("GEMINI_API_KEY", True), ("SARVAM_API_KEY", False)):
        present = bool(os.getenv(name, "").strip())
        status = "OK" if present else ("FAIL" if needed else "WARN")
        add(status, name, "present" if present else "missing" + ("" if needed else " (Groq STT backup only; no TTS)"))
        ok = ok and (present or not needed)
    add("OK", "THUNAI_AUTH_SECRET", "set (custom)" if os.getenv("THUNAI_AUTH_SECRET", "").strip()
        else "not set: demo default (allowed only because THUNAI_ENV=demo)")
    return ok


def check_ollama():
    base = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    try:
        tags = local_json(f"{base}/api/tags")
    except Exception as exc:  # noqa: BLE001
        add("WARN", "Ollama", f"not reachable at {base} ({type(exc).__name__}): memory recall will be off")
        return False
    names = [m.get("name", "") for m in tags.get("models", [])]
    model = os.getenv("EMBED_MODEL", "nomic-embed-text")
    has = any(n.split(":")[0] == model for n in names)
    add("OK", "Ollama", f"running at {base}")
    add("OK" if has else "WARN", f"Embedding model {model}", "installed" if has else
        f"missing: run  ollama pull {model}  (about 270 MB, needs internet)")
    return has


def check_port(port: int, preflight: bool):
    try:
        health = local_json(f"http://127.0.0.1:{port}/health", timeout=2)
        add("FAIL" if preflight else "OK", f"Port {port}",
            f"backend already running (mock_mode={health.get('mock_mode')})" + (": stop it first" if preflight else ""))
        return not preflight
    except Exception:  # noqa: BLE001
        pass
    with socket.socket() as s:
        busy = s.connect_ex(("127.0.0.1", port)) == 0
    add("FAIL" if busy else "OK", f"Port {port}", "in use by another program" if busy else "free")
    return not busy


def check_tools():
    out = run(["flutter", "--version"])
    add("OK" if out and "Flutter" in out else "WARN", "Flutter / Dart",
        " ".join(out.split()[:2] + ["Dart", out.split("Dart")[1].split()[0]]) if out and "Dart" in out else "not on PATH")
    out = run(["java", "-version"])
    ver = out.split('"')[1] if out and '"' in out else ""
    major = int(ver.split(".")[1] if ver.startswith("1.") else (ver.split(".")[0] or 0)) if ver else 0
    add("OK" if major >= 17 else "WARN", "Java (JDK)", f"{ver or 'not found'}" +
        ("" if major >= 17 else ": Android builds need JDK 17 (Android Studio ships one)"))
    sdk = os.getenv("ANDROID_HOME") or os.getenv("ANDROID_SDK_ROOT") or ""
    local = Path(os.getenv("LOCALAPPDATA", "")) / "Android" / "Sdk"
    sdk = sdk or (str(local) if local.is_dir() else "")
    add("OK" if sdk else "WARN", "Android SDK", sdk or "not found: install Android Studio (SDK + platform-tools)")
    adb = find_adb()
    if not adb:
        add("WARN", "ADB", "not found: needed for USB connection")
        return
    devices = [line.split() for line in (run([adb, "devices"]) or "").splitlines()[1:] if line.strip()]
    ready = [d[0] for d in devices if len(d) > 1 and d[1] == "device"]
    add("OK", "ADB", adb)
    add("OK" if ready else "WARN", "Android devices", ", ".join(ready) if ready else
        "none ready (plug in USB, allow USB debugging)" + (f"; states: {devices}" if devices else ""))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--port", type=int, default=int(os.getenv("THUNAI_PORT", "8010")))
    ap.add_argument("--preflight", action="store_true")
    a = ap.parse_args()
    ok = check_python()
    if a.live:
        ok = check_keys() and ok
        check_ollama()
    ok = check_port(a.port, a.preflight) and ok
    if not a.preflight:
        check_tools()
    width = max(len(i) for _, i, _ in results)
    for status, item, detail in results:
        print(f"  [{status:4}] {item:<{width}}  {detail}")
    print("  Result:", "ready" if ok else "NOT ready (see FAIL lines)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
