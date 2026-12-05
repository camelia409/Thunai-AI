"""Provider feasibility smoke test (owner: Abi). TEMPORARY adapter for F04.

Not the product gateway. Business modules must never import this file.

* Reads credentials only from environment variables (or a local .env, never printed).
* Sends synthetic text/audio only. Every network call has a timeout.
* Redacts credential values and truncates provider error text.
* Safe without credentials: unconfigured providers report NOT_CONFIGURED.
* Status values: LIVE_VERIFIED, MOCK_VERIFIED, NOT_CONFIGURED, FAILED, UNVERIFIED.

Usage (PowerShell, from repo root):
  .\\.venv\\Scripts\\python.exe scripts\\provider_smoke.py --mock          # offline mock check only
  .\\.venv\\Scripts\\python.exe scripts\\provider_smoke.py                 # configured + keyless providers
  python scripts\\provider_smoke.py --out <dir> --stt-en a.mp3 --stt-ta b.mp3 --json report.json
Optional packages (edge-tts, chromadb, neo4j) are used only if importable.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.core.config import CREDENTIAL_VARS  # noqa: E402
from app.core.contracts.schemas import ConversationResponse, Emotion  # noqa: E402

TIMEOUT = httpx.Timeout(30.0, connect=8.0)
# Local models need longer on a cold load; configurable, still bounded.
OLLAMA_TIMEOUT = httpx.Timeout(float(os.getenv("SMOKE_OLLAMA_TIMEOUT", "180")), connect=5.0)
EMOTIONS = [e.value for e in Emotion]
SYSTEM = ("You are a warm, empathetic companion for a person living with cancer. "
          "Reply in 1-2 short sentences. Never give medical advice.")
PROMPT_EN = "I feel a little nervous about my appointment tomorrow."
PROMPT_TA = "நாளைக்கு doctor appointment இருக்கு, கொஞ்சம் பயமா இருக்கு. தமிழில் பதில் சொல்லுங்கள்."
PROMPT_EMO = ("Classify the emotion of this message using exactly one label from "
              f"{EMOTIONS}. Respond with JSON only: {{\"label\": \"...\", \"confidence\": 0.0}}. "
              "Message: \"Naalaikku scan irukku, romba tension-aa irukku.\"")
TAMIL_RE = re.compile(r"[஀-௿]")
# Groq/Gemini defaults are UNVERIFIED guesses until a key allows model discovery;
# check_llm() confirms the model is listed by the provider before calling it.
DEFAULT_MODELS = {
    "groq": os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),  # listed by Groq discovery 2026-12-05
    "gemini": os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
    "openrouter": os.getenv("OPENROUTER_MODEL", ""),  # discovered: first ':free' model
    "ollama": os.getenv("OLLAMA_MODEL", "qwen2.5:7b-instruct"),
}


# ---------- helpers ----------
def load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            if v.strip() and k.strip() not in os.environ:
                os.environ[k.strip()] = v.strip()


def redact(text: object) -> str:
    s = str(text)
    for name in CREDENTIAL_VARS:
        val = os.getenv(name, "")
        if len(val) >= 4:
            s = s.replace(val, "***")
    s = re.sub(r"(?i)(bearer\s+|key=|api[-_]?key[\"':\s=]+)[A-Za-z0-9._\-]{8,}", r"\1***", s)
    return s[:200]


def result(name, status, detail="", latency_ms=None, **extra):
    return {"check": name, "status": status, "latency_ms": latency_ms, "detail": redact(detail), **extra}


def timed(fn, *a, **kw):
    t = time.perf_counter()
    out = fn(*a, **kw)
    return out, round((time.perf_counter() - t) * 1000)


def parse_emotion(text: str) -> str | None:
    m = re.search(r"\{.*?\}", text, re.S)
    if not m:
        return None
    try:
        label = json.loads(m.group(0)).get("label")
    except (json.JSONDecodeError, AttributeError):
        return None
    return label if label in EMOTIONS else None


# ---------- LLM providers ----------
def _openai_chat(client, url, key, model, prompt, extra_headers=None):
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    headers.update(extra_headers or {})
    r = client.post(url, headers=headers, json={
        "model": model, "max_tokens": 600, "temperature": 0.3,
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]})
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"] or ""


def _gemini_chat(client, key, model, prompt):
    r = client.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    headers={"x-goog-api-key": key}, json={
                        "systemInstruction": {"parts": [{"text": SYSTEM}]},
                        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                        "generationConfig": {"maxOutputTokens": 600, "temperature": 0.3}})
    r.raise_for_status()
    parts = r.json()["candidates"][0]["content"]["parts"]
    return "".join(p.get("text", "") for p in parts)


def _ollama_chat(client, model, prompt):
    base = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    r = client.post(f"{base}/api/chat", timeout=OLLAMA_TIMEOUT, json={
        "model": model, "stream": False, "keep_alive": "2m", "options": {"temperature": 0.3, "num_predict": 200},
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]})
    r.raise_for_status()
    return r.json()["message"]["content"]


def list_models(client, provider):
    """Model discovery via each provider's own API. Returns ids or None."""
    try:
        if provider == "groq":
            r = client.get("https://api.groq.com/openai/v1/models",
                           headers={"Authorization": f"Bearer {os.environ['GROQ_API_KEY']}"})
            return [m["id"] for m in r.raise_for_status().json()["data"]]
        if provider == "gemini":
            r = client.get("https://generativelanguage.googleapis.com/v1beta/models",
                           headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]})
            return [m["name"].split("/", 1)[1] for m in r.raise_for_status().json()["models"]]
        if provider == "openrouter":  # public listing, no key needed
            r = client.get("https://openrouter.ai/api/v1/models")
            return [m["id"] for m in r.raise_for_status().json()["data"]]
        if provider == "ollama":
            base = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
            return [m["name"] for m in client.get(f"{base}/api/tags").raise_for_status().json()["models"]]
    except Exception:  # noqa: BLE001 - discovery failure is reported by caller
        return None
    return None


def check_llm(client, provider):
    key_var = {"groq": "GROQ_API_KEY", "gemini": "GEMINI_API_KEY", "openrouter": "OPENROUTER_API_KEY"}.get(provider)
    name = f"llm:{provider}"
    if key_var and not os.getenv(key_var):
        return result(name, "NOT_CONFIGURED", f"{key_var} missing")
    models = list_models(client, provider)
    model = DEFAULT_MODELS[provider]
    if provider == "openrouter" and not model:
        free = [m for m in (models or []) if m.endswith(":free")]
        model = next((m for m in free if "gemma" in m), free[0] if free else "")
    if models is None:
        return result(name, "FAILED", "model discovery failed (network/auth)", model=model)
    if model not in models:
        return result(name, "FAILED", f"model not available: {model}", model=model)

    def call(prompt):
        if provider == "gemini":
            return _gemini_chat(client, os.environ[key_var], model, prompt)
        if provider == "ollama":
            return _ollama_chat(client, model, prompt)
        url = {"groq": "https://api.groq.com/openai/v1/chat/completions",
               "openrouter": "https://openrouter.ai/api/v1/chat/completions"}[provider]
        return _openai_chat(client, url, os.environ[key_var], model, prompt)

    out = {"model": model}
    if provider == "ollama":  # untimed warm-up so latency reflects inference, not model load
        try:
            _, out["cold_load_ms"] = timed(_ollama_chat, client, model, "Hi")
        except Exception as e:  # noqa: BLE001
            return result(name, "FAILED", f"warm-up {type(e).__name__}", **out)
    try:
        en, out["en_ms"] = timed(call, PROMPT_EN)
        ta, out["ta_ms"] = timed(call, PROMPT_TA)
        emo, out["emotion_ms"] = timed(call, PROMPT_EMO)
    except httpx.HTTPStatusError as e:
        code = e.response.status_code
        kind = "QUOTA/RATE LIMIT" if code == 429 else "AUTH" if code in (401, 403) else f"HTTP {code}"
        return result(name, "FAILED", kind, **out)
    except Exception as e:  # noqa: BLE001
        return result(name, "FAILED", type(e).__name__, **out)
    out.update(en_ok=bool(en.strip()), ta_has_tamil_script=bool(TAMIL_RE.search(ta)),
               emotion_label=parse_emotion(emo), en_sample=en.strip()[:120], ta_sample=ta.strip()[:120])
    ok = out["en_ok"] and out["ta_has_tamil_script"] and out["emotion_label"] is not None
    return result(name, "LIVE_VERIFIED" if ok else "FAILED",
                  "" if ok else "response validation failed", **out)


# ---------- speech ----------
def check_stt(client, provider, samples):
    name = f"stt:{provider}"
    if provider == "faster_whisper":
        return result(name, "UNVERIFIED", "needs model download (approval required)")
    key_var = {"groq": "GROQ_API_KEY", "sarvam": "SARVAM_API_KEY"}[provider]
    if not os.getenv(key_var):
        return result(name, "NOT_CONFIGURED", f"{key_var} missing")
    if not samples:
        return result(name, "UNVERIFIED", "no synthetic recordings supplied")
    out = {}
    for lang, path in samples.items():
        try:
            with open(path, "rb") as fh:
                if provider == "groq":
                    r, ms = timed(client.post, "https://api.groq.com/openai/v1/audio/transcriptions",
                                  headers={"Authorization": f"Bearer {os.environ[key_var]}"},
                                  data={"model": os.getenv("STT_MODEL") or "whisper-large-v3-turbo",
                                        "language": lang}, files={"file": (Path(path).name, fh)})
                    text = r.raise_for_status().json().get("text", "")
                else:
                    r, ms = timed(client.post, "https://api.sarvam.ai/speech-to-text",
                                  headers={"api-subscription-key": os.environ[key_var]},
                                  data={"language_code": f"{lang}-IN"}, files={"file": (Path(path).name, fh)})
                    text = r.raise_for_status().json().get("transcript", "")
        except Exception as e:  # noqa: BLE001
            if isinstance(e, httpx.HTTPStatusError):
                code = e.response.status_code
                kind = "QUOTA/RATE LIMIT" if code == 429 else "AUTH" if code in (401, 403) else f"HTTP {code}"
                return result(name, "FAILED", kind, **out)
            return result(name, "FAILED", type(e).__name__, **out)
        out[f"{lang}_ms"], out[f"{lang}_transcript"] = ms, text[:120]
    return result(name, "LIVE_VERIFIED", **out)


def _is_audio(b: bytes) -> bool:
    return len(b) > 1000 and (b[:3] == b"ID3" or b[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2") or b[:4] == b"RIFF")


def check_tts_edge(out_dir):
    name = "tts:edge_tts"
    try:
        import edge_tts
    except ImportError:
        return result(name, "UNVERIFIED", "edge-tts not installed")
    voices = {"en": ("en-IN-NeerjaNeural", "Hello, I am here with you."),
              "ta": ("ta-IN-PallaviNeural", "வணக்கம், நான் உங்களுடன் இருக்கிறேன்.")}
    out = {}

    async def synth(voice, text):
        data = b""
        async for chunk in edge_tts.Communicate(text, voice).stream():
            if chunk["type"] == "audio":
                data += chunk["data"]
        return data

    for lang, (voice, text) in voices.items():
        try:
            data, ms = timed(lambda: asyncio.run(asyncio.wait_for(synth(voice, text), 30)))
        except Exception as e:  # noqa: BLE001
            return result(name, "FAILED", type(e).__name__, **out)
        if not _is_audio(data):
            return result(name, "FAILED", f"{lang}: not audio bytes", **out)
        if out_dir:
            (Path(out_dir) / f"tts_edge_{lang}.mp3").write_bytes(data)
        out.update({f"{lang}_voice": voice, f"{lang}_ms": ms, f"{lang}_bytes": len(data)})
    return result(name, "LIVE_VERIFIED", **out)


def check_tts_sarvam(client, out_dir):
    """Sarvam Bulbul TTS with the provider's default stock speaker (no cloning)."""
    name = "tts:sarvam"
    if not os.getenv("SARVAM_API_KEY"):
        return result(name, "NOT_CONFIGURED", "SARVAM_API_KEY missing")
    import base64
    model = os.getenv("SARVAM_TTS_MODEL", "bulbul:v3")  # v2 deprecated by Sarvam (2026-12-05)
    out = {"model": model}
    for lang, text in (("en", "Hello, I am here with you."), ("ta", "வணக்கம், நான் உங்களுடன் இருக்கிறேன்.")):
        try:
            r, ms = timed(client.post, "https://api.sarvam.ai/text-to-speech",
                          headers={"api-subscription-key": os.environ["SARVAM_API_KEY"]},
                          json={"text": text, "target_language_code": f"{lang}-IN", "model": model})
            r.raise_for_status()
            data = base64.b64decode(r.json()["audios"][0])
        except httpx.HTTPStatusError as e:
            code = e.response.status_code
            kind = "QUOTA/RATE LIMIT" if code == 429 else "AUTH" if code in (401, 403) else f"HTTP {code}"
            return result(name, "FAILED", kind, **out)
        except Exception as e:  # noqa: BLE001
            return result(name, "FAILED", type(e).__name__, **out)
        if not _is_audio(data):
            return result(name, "FAILED", f"{lang}: not audio bytes", **out)
        if out_dir:
            (Path(out_dir) / f"tts_sarvam_{lang}.wav").write_bytes(data)
        out.update({f"{lang}_ms": ms, f"{lang}_bytes": len(data), f"{lang}_speaker": "default"})
    return result(name, "LIVE_VERIFIED", **out)


def check_tts_keyed(provider):
    key_var = {"azure": "AZURE_SPEECH_KEY"}[provider]
    if not os.getenv(key_var):
        return result(f"tts:{provider}", "NOT_CONFIGURED", f"{key_var} missing")
    return result(f"tts:{provider}", "UNVERIFIED", "credential present; live TTS test not run by this script yet")


# ---------- storage ----------
def check_sqlite():
    with tempfile.TemporaryDirectory() as d:
        con = sqlite3.connect(Path(d) / "smoke.db")
        con.execute("create table t (id text primary key, patient_id text, v text)")
        con.execute("insert into t values ('emo_demo1','pat_demo01','calm')")
        row = con.execute("select v from t where patient_id='pat_demo01'").fetchone()
        con.execute("delete from t where id='emo_demo1'")
        left = con.execute("select count(*) from t").fetchone()[0]
        con.close()
    ok = row == ("calm",) and left == 0
    return result("store:sqlite", "LIVE_VERIFIED" if ok else "FAILED", f"sqlite {sqlite3.sqlite_version}")


def check_chroma(client):
    name = "store:chroma"
    try:
        import chromadb
    except ImportError:
        return result(name, "UNVERIFIED", "chromadb not installed")
    texts = {"mem_demo1": ("pat_demo01", "Likes filter coffee in the morning"),
             "mem_demo2": ("pat_demo01", "Daughter visits on Sundays"),
             "mem_demo3": ("pat_demo02", "Enjoys morning coffee too")}
    embed_source = "explicit synthetic vectors"
    vecs = {k: [float(i == j) for j in range(8)] for i, k in enumerate(texts)}
    query = [1.0] + [0.0] * 7
    try:  # real local embeddings if Ollama + nomic-embed-text are present
        base = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
        r = client.post(f"{base}/api/embed", json={"model": "nomic-embed-text",
                                                    "input": [t for _, t in texts.values()] + ["coffee"]})
        embs = r.raise_for_status().json()["embeddings"]
        vecs, query, embed_source = dict(zip(texts, embs[:3])), embs[3], "ollama nomic-embed-text (local)"
    except Exception:  # noqa: BLE001
        pass
    t0 = time.perf_counter()
    db = chromadb.EphemeralClient()
    col = db.create_collection("smoke_memories", embedding_function=None)
    col.add(ids=list(texts), embeddings=[vecs[k] for k in texts],
            documents=[t for _, t in texts.values()],
            metadatas=[{"patient_id": p, "deleted": False} for p, _ in texts.values()])
    res = col.query(query_embeddings=[query], n_results=3,
                    where={"$and": [{"patient_id": "pat_demo01"}, {"deleted": False}]})
    ms = round((time.perf_counter() - t0) * 1000)
    ids = res["ids"][0]
    ok = bool(ids) and "mem_demo3" not in ids and ids[0] == "mem_demo1"
    return result(name, "LIVE_VERIFIED" if ok else "FAILED", f"chromadb {chromadb.__version__}; {embed_source}",
                  ms, returned=ids)


def check_neo4j():
    name = "graph:neo4j"
    if not all(os.getenv(v) for v in ("NEO4J_URI", "NEO4J_USERNAME", "NEO4J_PASSWORD")):
        return result(name, "NOT_CONFIGURED", "NEO4J_URI/USERNAME/PASSWORD missing")
    try:
        from neo4j import GraphDatabase
    except ImportError:
        return result(name, "UNVERIFIED", "neo4j driver not installed")
    try:
        with GraphDatabase.driver(os.environ["NEO4J_URI"],
                                  auth=(os.environ["NEO4J_USERNAME"], os.environ["NEO4J_PASSWORD"]),
                                  connection_timeout=10) as drv:
            (rec, ms) = timed(lambda: drv.execute_query("RETURN 1 AS ok", routing_="r").records[0]["ok"])
        return result(name, "LIVE_VERIFIED" if rec == 1 else "FAILED", "read-only RETURN 1", ms)
    except Exception as e:  # noqa: BLE001
        return result(name, "FAILED", type(e).__name__)


# ---------- mock ----------
def check_mock():
    fx = json.loads((ROOT / "contracts" / "fixtures" / "conversation_mixed.json").read_text(encoding="utf-8"))
    body = fx["cases"][0]["response"]["body"]
    ConversationResponse.model_validate(body)
    return result("llm:mock", "MOCK_VERIFIED", "fixture reply validates against ConversationResponse")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true", help="offline mock check only")
    ap.add_argument("--no-keyless", action="store_true", help="skip keyless network providers (edge-tts)")
    ap.add_argument("--out", help="directory for generated audio (never inside the repo)")
    ap.add_argument("--stt-en"), ap.add_argument("--stt-ta")
    ap.add_argument("--json", help="write report JSON here")
    ap.add_argument("--only-llm", help="comma-separated LLM providers to test, skip everything else")
    a = ap.parse_args()
    if a.out and Path(a.out).resolve().is_relative_to(ROOT):
        ap.error("--out must be outside the repository")
    load_dotenv(ROOT / ".env")

    results = [check_mock()]
    if not a.mock:
        samples = {k: v for k, v in (("en", a.stt_en), ("ta", a.stt_ta)) if v}
        with httpx.Client(timeout=TIMEOUT) as client:
            llms = a.only_llm.split(",") if a.only_llm else ["groq", "gemini", "openrouter", "ollama"]
            results += [check_llm(client, p) for p in llms]
            if a.only_llm:
                return report(results, a.json)
            results += [check_stt(client, p, samples) for p in ("groq", "sarvam", "faster_whisper")]
            results += [check_tts_sarvam(client, a.out), check_tts_keyed("azure")]
            results.append(result("tts:edge_tts", "UNVERIFIED", "skipped (--no-keyless)")
                           if a.no_keyless else check_tts_edge(a.out))
            results += [check_sqlite(), check_chroma(client), check_neo4j()]
    return report(results, a.json)


def report(results, json_path) -> int:
    for r in results:
        print(f"{r['check']:<18} {r['status']:<15} {r['latency_ms'] or '':>6}  {r['detail']}")
    if json_path:
        Path(json_path).write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
