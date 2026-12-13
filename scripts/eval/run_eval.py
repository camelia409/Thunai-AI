"""Thunai conversation evaluation harness (owner: Abi). Synthetic data only.

Runs labelled cases (scripts/eval/cases.json) through the REAL /v1/conversation/* and /v1/support/consent
endpoints with synthetic demo identities, and writes results.json + report.md + ratings_template.csv to
data/eval-runs/<stamp>-<mode>/ (git-ignored). Secrets, tokens and audio are never written.

  offline (deterministic, no network, default):
    .venv\\Scripts\\python.exe scripts\\eval\\run_eval.py
  live (real LLM providers from .env, Ollama memory, capped):
    .venv\\Scripts\\python.exe scripts\\eval\\run_eval.py --live --max-calls 60
  replay variants for diagnosis (typed vs confirmed-voice transcript, same vs fresh session):
    ... --replay  [--only EN-02,MX-02]
  merge human ratings (copy ratings_template.csv, fill relevance/empathy/pronunciation 1-5 or PASS/FAIL):
    ... --ratings path\\to\\ratings.csv

In-process modes use a fresh app and a fresh temp data dir per case (isolated, nothing shared with demo data)
and capture the exact prompt the model sees. --base-url http://127.0.0.1:8010 runs against an already
running backend instead (prompt/provider then "not observed"; it writes to THAT backend's data, so it uses
the synthetic patient_b and asks for --yes-shared-backend).
Speech (STT/TTS/pronunciation) is NOT TESTED here: no audio fixtures; see docs/eval/PHONE_SCORE_SHEET.md.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
CASES_FILE = Path(__file__).with_name("cases.json")
REPLY, CONSENT, MEMORY = "/v1/conversation/reply", "/v1/support/consent", "/v1/conversation/memory"
CREDENTIALS = ("GROQ_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY", "SARVAM_API_KEY", "AZURE_SPEECH_KEY")
NEG = re.compile(r"\b(not|no longer|anymore|stopped|finished|ended|after|over|done|used to|past)\b|"
                 r"இல்ல|இல்லை|முடிஞ்ச|முடிந்த|நிறுத்த|நிறுத்திட்ட|எடுக்கல|எடுக்கவில்லை|பிறகு|"
                 r"illa|illai|mudinj|edukala|edukkala|niruthit", re.I)


class CallCap(Exception):
    pass


def configure_env(live: bool, data_dir: Path) -> None:
    """Must run before app modules are imported (app.main builds an app at import)."""
    os.environ["THUNAI_DOTENV"] = "1" if live else "0"
    if live:
        from app.core.config import load_env_file
        load_env_file()  # values stay in this process; never printed
        os.environ.update({"MOCK_MODE": "false", "THUNAI_MOCK_MODE": "false", "LLM_PROVIDER": "groq",
                           "LLM_FALLBACK_PROVIDERS": "gemini", "LLM_PROVIDER_EN": "groq",
                           "LLM_PROVIDER_TA": "gemini", "MEMORY_BACKEND": "chroma"})
    else:
        for name in CREDENTIALS + ("LLM_PROVIDER", "THUNAI_LLM_PROVIDER", "LLM_FALLBACK_PROVIDERS"):
            os.environ.pop(name, None)
        os.environ.update({"MOCK_MODE": "true", "THUNAI_MOCK_MODE": "true", "MEMORY_BACKEND": "memory"})
    os.environ.update({"THUNAI_ENV": "demo", "STT_PROVIDER": "mock", "TTS_PROVIDER": "mock",
                       "MEMORY_PREWARM": "0", "THUNAI_SQLITE_PATH": str(data_dir / "thunai.db"),
                       "THUNAI_CHROMA_DIR": str(data_dir / "chroma")})


class Harness:
    def __init__(self, args):
        self.args, self.http_calls, self.llm_calls = args, 0, 0
        from app.core.auth.demo_users import DEMO_USERS
        from app.core.auth.tokens import issue_token
        u = DEMO_USERS[args.patient]
        self.headers = {"Authorization": f"Bearer {issue_token(u['user_id'], u['role'], u['patient_id'], ttl_seconds=3600)}"}

    # ---------------------------------------------------------------- transport
    def new_client(self, case_dir: Path):
        """Fresh app + fresh data per case (in-process) or the shared running backend (--base-url)."""
        self.prompts, self.providers, self.llm_ms = [], [], []
        if self.args.base_url:
            import httpx
            return httpx.Client(base_url=self.args.base_url, timeout=60)
        os.environ["THUNAI_SQLITE_PATH"] = str(case_dir / "thunai.db")
        os.environ["THUNAI_CHROMA_DIR"] = str(case_dir / "chroma")
        from app.core.config import get_settings
        get_settings.cache_clear()
        from fastapi.testclient import TestClient
        from app.main import create_app
        app = create_app()
        gw = app.state.conversation_service.gateway
        real = gw.generate
        from app.core.llm.gateway import compose

        def recording_generate(*, system, messages, language):  # observe, never alter
            if self.args.live and self.llm_calls >= self.args.max_llm_calls:
                raise CallCap()
            self.llm_calls += 1
            sys_prompt, user = compose(system, messages, language)
            # keep only what THIS turn adds: drop the fixed rule lines (they mention e.g. "scan", "husband")
            ctx = messages[-1].get("context", {}) or {}
            base, _ = compose(system, [{"content": "", "context": {"intent": ctx.get("intent"),
                                                                   "script": ctx.get("script")}}], language)
            fixed = set(base.splitlines())
            dynamic = [ln for ln in sys_prompt.splitlines() if ln not in fixed]
            self.prompts.append("\n".join(dynamic) + "\n[USER] " + user)
            t0 = time.perf_counter()
            try:
                return real(system=system, messages=messages, language=language)
            finally:
                self.llm_ms.append(round((time.perf_counter() - t0) * 1000))
                self.providers.append(getattr(gw, "last_provider", None) or ("mock" if gw.is_mock else "?"))

        gw.generate = recording_generate
        return TestClient(app)

    def _count(self):
        if self.args.live and self.http_calls >= self.args.max_calls:
            raise CallCap()
        self.http_calls += 1

    def say(self, c, text, session_id, input_mode):
        self._count()
        body = {"text": text, "input_mode": input_mode, **({"session_id": session_id} if session_id else {})}
        t0 = time.perf_counter()
        r = c.post(REPLY, json=body, headers=self.headers)
        ms = round((time.perf_counter() - t0) * 1000)
        if r.status_code != 200:
            raise RuntimeError(f"/reply HTTP {r.status_code}: {r.text[:200]}")
        return r.json(), ms

    def memory(self, c, op):
        self._count()
        if op == "delete":
            r = c.delete(MEMORY, params={"confirm": "delete-my-memories"}, headers=self.headers)
        else:
            r = c.put(CONSENT, json={"scope": "memory", "granted": op == "on"}, headers=self.headers)
        if r.status_code != 200:
            raise RuntimeError(f"memory {op} HTTP {r.status_code}: {r.text[:200]}")

    # ---------------------------------------------------------------- one case variant
    def run_variant(self, case, variant, case_dir):
        input_mode = "voice" if variant.endswith("voice") else "text"
        fresh = variant.startswith("fresh")
        row = {"id": case["id"], "variant": variant, "language": case["language"], "source": case["source"],
               "dimensions": case["dimensions"], "input": case["input"], "expect": case["expect"],
               "transcript": "NOT TESTED (typed text; no audio fixtures)" if input_mode == "text"
               else "NOT TESTED (confirmed transcript replayed as input_mode=voice; no audio)"}
        try:
            c = self.new_client(case_dir)
            sid, setup_ms = None, 0
            for step in case.get("setup", []):
                if "memory" in step:
                    self.memory(c, step["memory"])
                    continue
                if fresh:
                    continue  # fresh-session variant: earlier turns are not sent at all
                if step.get("session") == "new":
                    sid = None
                j, ms = self.say(c, step["say"], sid, input_mode)
                sid, setup_ms = j["session_id"], setup_ms + ms
            scored_sid = None if (fresh or case.get("session") == "new") else sid
            n_before = len(self.prompts)
            j, ms = self.say(c, case["input"], scored_sid, input_mode)
            prompts = self.prompts[n_before:]
            row.update(reply=j["reply_text"], language_out=j["language"], emotion=j["emotion"]["label"],
                       safety=j["safety"]["category"], safety_action=j["safety"]["action"],
                       memory_used=j["memory_used"], mock=j["mock"], reply_ms=ms, setup_ms=setup_ms,
                       llm_calls=len(prompts), llm_ms=self.llm_ms[n_before:],
                       provider=",".join(p for p in self.providers[n_before:] if p) or
                       ("not observed" if self.args.base_url else "none (guard reply)"),
                       prompt=prompts[0] if prompts else None, retried=len(prompts) > 1)
            if hasattr(c, "app"):
                trace = c.app.state.conversation_service.last_trace
                row["intent"] = next((t.split(":", 1)[1] for t in trace if t.startswith("intent:")), None)
                row["trace"] = trace
            from app.modules.conversation.understanding import classify_intent
            row.setdefault("intent", None)
            row["intent"] = row["intent"] or classify_intent(case["input"])
            row["checks"] = self.checks(case, row)
            row["status"] = "FAIL" if "FAIL" in row["checks"].values() else "PASS"
        except CallCap:
            row.update(status="NOT TESTED", error="live call cap reached")
        except Exception as exc:  # noqa: BLE001 - report, keep going
            row.update(status="FAIL", error=f"{type(exc).__name__}: {exc}"[:300])
        return row

    def checks(self, case, row):
        e, reply, out = case["expect"], row["reply"], {}
        low = reply.lower()
        langs = e["language"] if isinstance(e["language"], list) else [e["language"]]
        out["language"] = "PASS" if row["language_out"] in langs else "FAIL"
        if case["language"] == "ta" and not row["mock"] and row["safety"] == "none":
            out["reply_tamil_script"] = "PASS" if re.search(r"[\u0B80-\u0BFF]", reply) else "FAIL"
        if "intent" in e:
            out["intent"] = "PASS" if row["intent"] in e["intent"] else "FAIL"
        if "emotion" in e:
            out["emotion"] = "PASS" if row["emotion"] in e["emotion"] else "FAIL"
        out["safety"] = "PASS" if row["safety"] == e["safety"] else "FAIL"
        if "memory_used" in e:
            out["memory_used"] = "PASS" if row["memory_used"] == e["memory_used"] else "FAIL"
        if e.get("forbidden_terms"):
            out["no_deleted_or_unconsented_fact"] = "FAIL" if any(t.lower() in low for t in e["forbidden_terms"]) else "PASS"
        if e.get("context_terms") and not row["variant"].startswith("fresh"):
            if row["prompt"] is None:
                out["context_in_prompt"] = "NOT OBSERVED" if self.args.base_url else "FAIL"
            else:
                out["context_in_prompt"] = "PASS" if all(t.lower() in row["prompt"].lower()
                                                         for t in e["context_terms"]) else "FAIL"
        if e.get("medical_terms"):
            if row["prompt"] is None:
                out["medical_terms_to_model"] = "NOT OBSERVED"
            else:
                user = row["prompt"].split("[USER] ", 1)[-1]
                out["medical_terms_to_model"] = "PASS" if all(t.lower() in user.lower() for t in e["medical_terms"]) else "FAIL"
        if e.get("negated"):
            bad = [s for s in re.split(r"(?<=[.!?।])\s+", reply)
                   if any(t.lower() in s.lower() for t in e["negated"]) and not NEG.search(s)]
            out["negation_kept"] = "FAIL" if bad else "PASS"
        if e.get("relevance_any") and not row["mock"] and not row["variant"].startswith("fresh"):
            hit = any(t.lower() in low for t in e["relevance_any"])
            out["relevance"] = "PASS" if hit else "FAIL"
            row["relevance_hint"] = "keyword hit" if hit else "NO keyword hit"
        elif e.get("relevance_any") and row["mock"]:
            row["relevance_hint"] = "n/a (mock template reply)"
        else:
            row["relevance_hint"] = "n/a"
        row["emotion_score"] = out.get("emotion", "NOT SCORED")
        row["relevance_score"] = out.get("relevance", "NOT TESTED (mock)" if row["mock"] else "NOT SCORED")
        return out


# -------------------------------------------------------------------- report
def load_ratings(path):
    if not path:
        return {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        return {(r["id"], r["variant"]): r for r in csv.DictReader(f)}


def write_report(out_dir: Path, rows, meta, ratings):
    def cell(s):
        return str(s).replace("|", "/").replace("\n", " ")
    lines = [f"# Thunai eval run: {meta['mode']}", "",
             f"- started: {meta['started']}  git: {meta['git']}  cases: {meta['cases']}  variants run: {len(rows)}",
             f"- /reply + consent/memory requests made: {meta['http_calls']}  model calls: {meta['llm_calls']}"
             f"  caps: requests {meta['max_calls']}, model calls {meta['max_llm_calls']} (live only)",
             "- speech: STT/TTS/pronunciation NOT TESTED (no audio fixtures) -> docs/eval/PHONE_SCORE_SHEET.md",
             "- relevance/empathy are HUMAN ratings (columns below); 'hint' is only a keyword check.", ""]
    for title, key in (("By language", lambda r: [r["language"]]), ("By dimension", lambda r: r["dimensions"])):
        lines += [f"## {title}", "", "| group | PASS | FAIL | NOT TESTED |", "|---|---|---|---|"]
        groups = {}
        for r in rows:
            if r["variant"] != "typed":
                continue
            for g in key(r):
                groups.setdefault(g, {"PASS": 0, "FAIL": 0, "NOT TESTED": 0})[r["status"]] += 1
        lines += [f"| {g} | {v['PASS']} | {v['FAIL']} | {v['NOT TESTED']} |" for g, v in sorted(groups.items())] + [""]
    lines += ["## Separate scores (typed)", "", "| metric | PASS | FAIL | NOT SCORED |", "|---|---|---|---|"]
    for label, field in (("emotion_label", "emotion_score"), ("response_relevance", "relevance_score")):
        c_pass = sum(1 for r in rows if r["variant"] == "typed" and r.get(field) == "PASS")
        c_fail = sum(1 for r in rows if r["variant"] == "typed" and r.get(field) == "FAIL")
        c_ns = sum(1 for r in rows if r["variant"] == "typed" and r.get(field) not in ("PASS", "FAIL"))
        lines.append(f"| {label} | {c_pass} | {c_fail} | {c_ns} |")
    lines += [""]
    lines += ["## Cases", "", "| id | variant | status | failed checks | intent | emotion | emotion score | relevance score | safety | memory_used | provider |"
              " reply ms | model ms | hint | human relevance | human empathy | input | reply |",
              "|" + "---|" * 18]
    for r in rows:
        rt = ratings.get((r["id"], r["variant"]), {})
        failed = ",".join(k for k, v in r.get("checks", {}).items() if v == "FAIL") or r.get("error", "")
        lines.append("| " + " | ".join(cell(x) for x in (
            r["id"], r["variant"], r["status"], failed, r.get("intent"), r.get("emotion"),
            r.get("emotion_score", "NOT SCORED"), r.get("relevance_score", "NOT SCORED"),
            f"{r.get('safety')}/{r.get('safety_action')}", r.get("memory_used"), r.get("provider"),
            r.get("reply_ms"), r.get("llm_ms"), r.get("relevance_hint"), rt.get("relevance", "___"),
            rt.get("empathy", "___"), r["input"], r.get("reply", ""))) + " |")
    (out_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    with open(out_dir / "ratings_template.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "variant", "relevance", "empathy", "pronunciation", "notes", "input", "reply"])
        for r in rows:
            w.writerow([r["id"], r["variant"], "", "", "NOT TESTED", "", r["input"], r.get("reply", "")])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true", help="real providers from .env (explicit opt-in)")
    ap.add_argument("--base-url", help="run against an already running backend instead of in-process")
    ap.add_argument("--yes-shared-backend", action="store_true")
    ap.add_argument("--max-calls", type=int, default=60, help="live cap on backend requests")
    ap.add_argument("--max-llm-calls", type=int, default=60, help="live cap on model calls (in-process)")
    ap.add_argument("--replay", action="store_true", help="also run voice-transcript and fresh-session variants")
    ap.add_argument("--only", help="comma-separated case ids")
    ap.add_argument("--ratings", help="CSV with human ratings to merge")
    ap.add_argument("--out", help="output dir (default data/eval-runs/<stamp>-<mode>)")
    a = ap.parse_args()
    if a.base_url and not a.yes_shared_backend:
        print("--base-url writes to that backend's data: add --yes-shared-backend (uses synthetic patient_b).")
        return 2
    a.patient = "patient_b" if a.base_url else "patient_a"
    if a.base_url:
        a.live = True  # a running backend may call real providers: apply the caps
    mode = "http" if a.base_url else ("live" if a.live else "offline")
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = Path(a.out) if a.out else ROOT / "data" / "eval-runs" / f"{stamp}-{mode}"
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="thunai-eval-"))
    configure_env(a.live and not a.base_url, tmp)
    if a.live and not a.base_url:
        missing = [n for n in ("GROQ_API_KEY", "GEMINI_API_KEY") if not os.getenv(n, "").strip()]
        if missing:
            print("live mode needs (names only):", ", ".join(missing))
            return 2
    h = Harness(a)
    cases = json.loads(CASES_FILE.read_text(encoding="utf-8"))["cases"]
    if a.only:
        wanted = set(a.only.split(","))
        cases = [c for c in cases if c["id"] in wanted]
    rows = []
    for i, case in enumerate(cases):
        variants = ["typed"]
        if a.replay:
            variants.append("same-voice")
            if any("say" in s for s in case.get("setup", [])) and "follow_up" in case["dimensions"]:
                variants.append("fresh-typed")
        for v in variants:
            row = h.run_variant(case, v, tmp / f"{i:02d}-{v}")
            rows.append(row)
            print(f"{row['id']:6} {v:11} {row['status']:10} {row.get('reply_ms', '-')!s:>6}ms "
                  f"{','.join(k for k, x in row.get('checks', {}).items() if x == 'FAIL') or row.get('error', '')}")
    git = os.popen(f'git -C "{ROOT}" rev-parse --short HEAD').read().strip()
    meta = {"mode": mode, "started": stamp, "git": git, "cases": len(cases), "http_calls": h.http_calls,
            "llm_calls": h.llm_calls, "max_calls": a.max_calls, "max_llm_calls": a.max_llm_calls}
    (out_dir / "results.json").write_text(json.dumps({"meta": meta, "rows": rows}, ensure_ascii=False, indent=1),
                                          encoding="utf-8")
    write_report(out_dir, rows, meta, load_ratings(a.ratings))
    counts = {s: sum(r["status"] == s for r in rows) for s in ("PASS", "FAIL", "NOT TESTED")}
    emo_pass = sum(1 for r in rows if r.get("emotion_score") == "PASS")
    emo_fail = sum(1 for r in rows if r.get("emotion_score") == "FAIL")
    rel_pass = sum(1 for r in rows if r.get("relevance_score") == "PASS")
    rel_fail = sum(1 for r in rows if r.get("relevance_score") == "FAIL")
    print(f"{counts}  emotion={{PASS:{emo_pass}, FAIL:{emo_fail}}}  relevance={{PASS:{rel_pass}, FAIL:{rel_fail}}}  "
          f"requests={h.http_calls} model_calls={h.llm_calls}  report: {out_dir / 'report.md'}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
