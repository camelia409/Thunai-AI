"""F05 end-to-end proof-of-concept demo (owner: Abi). In-process, mock mode,
synthetic data, no network. Every step uses frozen contract paths.

  .\\.venv\\Scripts\\python.exe scripts\\poc_demo.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("MOCK_MODE", "true")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from fastapi.testclient import TestClient  # noqa: E402

from app.core.auth.demo_users import DEMO_USERS  # noqa: E402
from app.core.auth.tokens import issue_token  # noqa: E402
from app.main import create_app  # noqa: E402
from app.modules.voice.providers import tone_wav  # noqa: E402  (synthetic test tone)


def _h(name: str) -> dict:
    u = DEMO_USERS[name]
    return {"Authorization": f"Bearer {issue_token(u['user_id'], u['role'], u['patient_id'])}"}


def run_demo(client: TestClient, log=print) -> dict:
    r: dict = {}
    A, B, CG, TC = _h("patient_a"), _h("patient_b"), _h("caregiver_a"), _h("trusted_a")
    log("[1] Patient A authenticated with a signed demo token (prototype auth)")

    t = client.post("/v1/voice/transcribe", headers=A, data={"language": "en"},
                    files={"audio": ("tone.wav", tone_wav(1.0), "audio/wav")})
    r["transcribe"] = t.status_code, t.json()
    log(f"[2-3] POST /v1/voice/transcribe (1 s synthetic tone) -> {t.status_code} "
        f"MOCK transcript={t.json()['transcript']!r} mock={t.json()['mock']}")

    client.put("/v1/support/consent", headers=A, json={"scope": "memory", "granted": True})  # A02 opt-in
    c1 = client.post("/v1/conversation/reply", headers=A, json={
        "text": t.json()["transcript"] + " My daughter Meena visits on Sundays.", "input_mode": "voice"})
    r["turn1"] = c1.status_code, c1.json()
    j = c1.json()
    log(f"[4-5] POST /v1/conversation/reply -> {c1.status_code} lang={j['language']} "
        f"emotion={j['emotion']['label']}({j['emotion']['confidence']}) mock={j['mock']}\n      reply: {j['reply_text']}")

    denied = client.get("/v1/support/mood", headers=CG)
    client.put("/v1/support/consent", headers=A, json={"scope": "mood_sharing", "granted": True})
    mood = client.get("/v1/support/mood", headers=CG)
    r["mood_denied"], r["mood_granted"] = (denied.status_code, denied.json()), (mood.status_code, mood.json())
    log(f"[6] caregiver GET /v1/support/mood before consent -> {denied.status_code} {denied.json()['code']}; "
        f"after patient grants mood_sharing -> {mood.status_code} labels={[i['label'] for i in mood.json()['items']]}")

    sp = client.post("/v1/voice/speak", headers=A, json={"text": j["reply_text"][:200], "language": j["language"]})
    audio = client.get(sp.json()["audio_url"], headers=A)
    r["speak"], r["audio"] = (sp.status_code, sp.json()), (audio.status_code, len(audio.content),
                                                           audio.headers.get("x-thunai-mock"))
    log(f"[7] POST /v1/voice/speak -> {sp.status_code} mock={sp.json()['mock']} format={sp.json()['format']}; "
        f"GET audio -> {audio.status_code} {len(audio.content)} bytes (MOCK silent mp3, X-Thunai-Mock="
        f"{audio.headers.get('x-thunai-mock')})")

    c2 = client.post("/v1/conversation/reply", headers=A, json={
        "text": "Can you remind me what I said about my daughter?", "session_id": j["session_id"]})
    r["turn2"] = c2.status_code, c2.json()
    log(f"[8] second turn (same session) -> memory_used={c2.json()['memory_used']}\n      reply: {c2.json()['reply_text']}")

    b = client.post("/v1/conversation/reply", headers=B, json={"text": "Can you remind me what I said about my daughter?"})
    b_session = client.post("/v1/conversation/reply", headers=B, json={"text": "hi", "session_id": j["session_id"]})
    b_mood = client.get("/v1/support/mood", headers=B)
    r["b_reply"], r["b_session"], r["b_mood"] = (b.status_code, b.json()), b_session.status_code, b_mood.json()
    log(f"[9] Patient B: same question -> memory_used={b.json()['memory_used']} "
        f"mentions_Meena={'Meena' in b.json()['reply_text']}; A's session -> {b_session.status_code}; "
        f"B's mood count={b_mood.json()['count']}")

    lg = client.post("/v1/support/legacy", headers=A, data={"title": "For Meena", "language": "ta",
                     "original_recording": "true"}, files={"audio": ("note.wav", tone_wav(2.0), "audio/wav")})
    lid = lg.json()["id"]
    ed = client.patch(f"/v1/support/legacy/{lid}", headers=A, json={"title": "For Meena, on her wedding day"})
    b_edit = client.patch(f"/v1/support/legacy/{lid}", headers=B, json={"action": "revoke"})
    de = client.delete(f"/v1/support/legacy/{lid}", headers=A)
    after = client.get("/v1/support/legacy", headers=A).json()["items"]
    r["legacy"] = (lg.status_code, ed.status_code, ed.json()["title"], b_edit.status_code, de.status_code, len(after))
    log(f"[10] legacy draft create -> {lg.status_code}; edit -> {ed.status_code} title={ed.json()['title']!r}; "
        f"patient B edit -> {b_edit.status_code}; delete -> {de.status_code}; remaining={len(after)}")

    lg2 = client.post("/v1/support/legacy", headers=A, data={"title": "Sealed note", "language": "en",
                      "original_recording": "true", "trusted_contact_id": "tct_demo0001"},
                      files={"audio": ("n.wav", tone_wav(1.0), "audio/wav")}).json()["id"]
    sealed = client.patch(f"/v1/support/legacy/{lg2}", headers=A, json={"action": "seal"}).json()
    svc = client.app.state.support_service
    before_events = svc.events(lg2)
    # "Absence": no patient activity, no confirmation. There is no scheduler or inactivity trigger at all.
    still = [m for m in client.get("/v1/support/legacy", headers=A).json()["items"] if m["id"] == lg2][0]
    conf = client.post(f"/v1/support/legacy/{lg2}/confirm", headers=TC, json={"attestation": True, "simulation": True})
    r["absence"] = (sealed["status"], before_events, still["status"], conf.status_code, conf.json()["status"],
                    [e["event_type"] for e in conf.json()["events"]])
    log(f"[11] sealed message with patient absent and no confirmation: status={still['status']}, events={before_events}; "
        f"trusted-contact confirmation -> {conf.status_code} status={conf.json()['status']} "
        f"events={r['absence'][5]} (release BLOCKED in F05; nothing sent)")
    return r


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print("Thunai AI F05 POC demo - MOCK MODE (mock LLM, mock STT/TTS, synthetic users, in-memory stores)\n")
    run_demo(TestClient(create_app()))
