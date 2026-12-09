"""A05-D patient-controlled memory deletion: DELETE /v1/conversation/memory. Synthetic data only.
Real ChromaDB (temporary directory) with the deterministic fake embedder; no network."""
import threading

from fastapi.testclient import TestClient

from app.core.contracts.schemas import CallerContext, ConversationRequest, Role
from app.modules.conversation import service as service_mod
from app.modules.voice.providers import tone_wav

MEM, REPLY, CONSENT = "/v1/conversation/memory", "/v1/conversation/reply", "/v1/support/consent"
OK = {"confirm": "delete-my-memories"}
A_FACTS = ["My daughter Meena visits me every Sunday.", "My son Arun works in Chennai."]
B_FACT = "My granddaughter Kavya is learning Bharatanatyam."


def _app():
    from app.main import create_app
    return create_app()


def _svc(app):
    return app.state.conversation_service


def _count(app, pid):
    return _svc(app).memory.count_patient(pid)


def _memory_consent(c, h):
    items = c.get(CONSENT, headers=h).json()["items"]
    return next(i for i in items if i["scope"] == "memory")["granted"]


def _seed(c, a, b):
    for h in (a, b):
        assert c.put(CONSENT, headers=h, json={"scope": "memory", "granted": True}).status_code == 200
    for fact in A_FACTS:
        assert c.post(REPLY, headers=a, json={"text": fact}).status_code == 200
    assert c.post(REPLY, headers=b, json={"text": B_FACT}).status_code == 200


def test_auth_roles_and_confirmation(chroma_env, auth):
    app = _app()
    with TestClient(app) as c:
        _seed(c, auth("patient_a"), auth("patient_b"))
        assert c.delete(MEM, params=OK).status_code == 401
        assert c.delete(MEM, params=OK, headers={"Authorization": "Bearer not-a-token"}).status_code == 401
        for role in ("caregiver_a", "trusted_a"):
            r = c.delete(MEM, params=OK, headers=auth(role))
            assert r.status_code == 403 and r.json()["code"] == "FORBIDDEN"
        for params in ({}, {"confirm": "yes"}, {"confirm": "DELETE-MY-MEMORIES"}):
            r = c.delete(MEM, params=params, headers=auth("patient_a"))
            assert r.status_code == 400 and r.json()["code"] == "VALIDATION_ERROR"
        # nothing was deleted or revoked by any rejected request
        assert _count(app, "pat_demo01") == 2 and _memory_consent(c, auth("patient_a")) is True
    app.state.support_service.repo.db.close()


def test_patient_deletes_only_own_memories_and_nothing_else(chroma_env, auth):
    a, b = auth("patient_a"), auth("patient_b")
    app = _app()
    with TestClient(app) as c:
        _seed(c, a, b)
        assert c.post("/v1/support/mood", headers=a, json={"label": "calm", "intensity": 2}).status_code == 201
        legacy = c.post("/v1/support/legacy", headers=a, data={"title": "For family", "language": "en",
                        "original_recording": "true"}, files={"audio": ("r.wav", tone_wav(1.0), "audio/wav")})
        assert legacy.status_code == 201
        mood_before = len(c.get("/v1/support/mood", headers=a).json()["items"])
        assert (_count(app, "pat_demo01"), _count(app, "pat_demo02")) == (2, 1)

        r = c.delete(MEM, params=OK, headers=a)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["deleted_count"] == 2 and body["remaining_count"] == 0
        assert body["memory_consent_granted"] is False

        assert (_count(app, "pat_demo01"), _count(app, "pat_demo02")) == (0, 1)  # B untouched
        assert _memory_consent(c, a) is False and _memory_consent(c, b) is True
        assert len(c.get("/v1/support/mood", headers=a).json()["items"]) == mood_before
        assert [m["id"] for m in c.get("/v1/support/legacy", headers=a).json()["items"]] == [legacy.json()["id"]]

        # deleted memories cannot be recalled, even after the patient opts in again
        assert c.put(CONSENT, headers=a, json={"scope": "memory", "granted": True}).status_code == 200
        recall = c.post(REPLY, headers=a, json={"text": "Does Meena visit me every Sunday?"}).json()
        assert recall["memory_used"] is False
        assert _svc(app).memory.search("pat_demo01", "Meena visits every Sunday") == []
        assert _svc(app).memory.search("pat_demo02", "Kavya Bharatanatyam")  # B still recalls
    app.state.support_service.repo.db.close()


def test_repeat_is_safe_and_consent_stays_off(chroma_env, auth):
    a = auth("patient_a")
    app = _app()
    with TestClient(app) as c:
        _seed(c, a, auth("patient_b"))
        assert c.delete(MEM, params=OK, headers=a).json()["deleted_count"] == 2
        again = c.delete(MEM, params=OK, headers=a)
        assert again.status_code == 200 and again.json()["deleted_count"] == 0
        # with consent off, new personal facts are not stored
        c.post(REPLY, headers=a, json={"text": "My sister Lakshmi lives in Madurai."})
        assert _count(app, "pat_demo01") == 0 and _memory_consent(c, a) is False
    app.state.support_service.repo.db.close()


def test_storage_failure_is_explicit_and_retry_succeeds(chroma_env, auth, monkeypatch):
    a = auth("patient_a")
    app = _app()
    with TestClient(app) as c:
        _seed(c, a, auth("patient_b"))
        col = _svc(app).memory.col

        def broken(*_a, **_k):
            raise RuntimeError("disk error")
        monkeypatch.setattr(col, "delete", broken)
        r = c.delete(MEM, params=OK, headers=a)
        assert r.status_code == 503 and r.json()["code"] == "STORAGE_UNAVAILABLE"
        assert "deleted_count" not in r.text and "disk error" not in r.text
        assert _count(app, "pat_demo01") == 2  # not deleted, and not reported as deleted
        assert _memory_consent(c, a) is False  # fail closed: consent stays revoked
        monkeypatch.undo()

        # verification failure (records still present after delete) is also an explicit error
        store = _svc(app).memory
        monkeypatch.setattr(store, "count_patient", lambda pid: 1)
        r = c.delete(MEM, params=OK, headers=a)
        assert r.status_code == 503 and r.json()["code"] == "STORAGE_UNAVAILABLE"
        monkeypatch.undo()

        ok = c.delete(MEM, params=OK, headers=a)
        assert ok.status_code == 200 and ok.json()["remaining_count"] == 0
    app.state.support_service.repo.db.close()


def test_consent_revoke_failure_is_explicit(chroma_env, auth, monkeypatch):
    a = auth("patient_a")
    app = _app()
    with TestClient(app) as c:
        _seed(c, a, auth("patient_b"))
        monkeypatch.setattr(app.state.support_service, "update_consent",
                            lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("db locked")))
        r = c.delete(MEM, params=OK, headers=a)
        assert r.status_code == 503 and r.json()["code"] == "STORAGE_UNAVAILABLE"
        assert _count(app, "pat_demo01") == 2
    app.state.support_service.repo.db.close()


def test_deletion_persists_across_restart(chroma_env, auth):
    a, b = auth("patient_a"), auth("patient_b")
    app1 = _app()
    with TestClient(app1) as c:
        _seed(c, a, b)
        assert c.delete(MEM, params=OK, headers=a).status_code == 200
    app1.state.support_service.repo.db.close()

    app2 = _app()  # new process-equivalent: new Chroma client and SQLite connection, same directories
    with TestClient(app2) as c:
        assert (_count(app2, "pat_demo01"), _count(app2, "pat_demo02")) == (0, 1)
        assert _memory_consent(c, a) is False
        r = c.post(REPLY, headers=a, json={"text": "Does Meena visit me every Sunday?"}).json()
        assert r["memory_used"] is False
    app2.state.support_service.repo.db.close()


def _caller(pid="pat_demo01"):
    return CallerContext(user_id="usr_demo_pat01", role=Role.patient, patient_id=pid)


def test_in_flight_turn_cannot_recreate_deleted_memories(chroma_env, auth, monkeypatch):
    """A turn that passed retrieval with consent granted reaches its write step only after the
    deletion finished: it re-checks consent under the patient's memory lock and writes nothing."""
    a = auth("patient_a")
    app = _app()
    with TestClient(app) as c:
        _seed(c, a, auth("patient_b"))
        svc = _svc(app)
        at_persist, release = threading.Event(), threading.Event()
        real = service_mod.select_memories

        def slow_select(text):
            at_persist.set()
            assert release.wait(10)
            return real(text)
        monkeypatch.setattr(service_mod, "select_memories", slow_select)
        t = threading.Thread(target=svc.reply, args=(_caller(), ConversationRequest(
            text="My brother Ravi plays the violin.")))
        t.start()
        assert at_persist.wait(10)                        # turn is in flight, consent was granted
        assert svc.delete_memories(_caller()).deleted_count == 2
        release.set()
        t.join(10)
        assert not t.is_alive() and _count(app, "pat_demo01") == 0  # nothing recreated
    app.state.support_service.repo.db.close()


def test_deletion_waits_for_a_write_already_in_progress(chroma_env, auth, monkeypatch):
    """A write that already holds the patient's memory lock finishes first; deletion then removes it."""
    a = auth("patient_a")
    app = _app()
    with TestClient(app) as c:
        _seed(c, a, auth("patient_b"))
        svc, store = _svc(app), _svc(app).memory
        writing, release = threading.Event(), threading.Event()
        real_add = store.add

        def slow_add(record):
            writing.set()
            assert release.wait(10)
            real_add(record)
        monkeypatch.setattr(store, "add", slow_add)
        writer = threading.Thread(target=svc.reply, args=(_caller(), ConversationRequest(
            text="My brother Ravi plays the violin.")))
        writer.start()
        assert writing.wait(10)
        result = {}
        deleter = threading.Thread(target=lambda: result.setdefault("r", svc.delete_memories(_caller())))
        deleter.start()
        deleter.join(0.5)
        assert deleter.is_alive()                         # blocked behind the in-progress write
        release.set()
        writer.join(10)
        deleter.join(10)
        assert result["r"].deleted_count == 3 and _count(app, "pat_demo01") == 0
    app.state.support_service.repo.db.close()


def test_default_in_memory_backend_also_deletes(auth):
    app = _app()  # MEMORY_BACKEND unset -> in-memory store
    with TestClient(app) as c:
        a = auth("patient_a")
        c.put(CONSENT, headers=a, json={"scope": "memory", "granted": True})
        c.post(REPLY, headers=a, json={"text": A_FACTS[0]})
        assert _count(app, "pat_demo01") == 1
        r = c.delete(MEM, params=OK, headers=a)
        assert r.status_code == 200 and r.json()["deleted_count"] == 1 and _count(app, "pat_demo01") == 0
