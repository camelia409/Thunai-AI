"""A02: memory consent gates BOTH retrieval and persistence (fail closed)."""
REPLY = "/v1/conversation/reply"
CONSENT = "/v1/support/consent"


def _say(client, h, text, sid=None):
    body = {"text": text, **({"session_id": sid} if sid else {})}
    r = client.post(REPLY, json=body, headers=h)
    assert r.status_code == 200
    return r.json()


def _store(client):
    return client.app.state.conversation_service.memory


def test_no_consent_by_default_blocks_storage_and_recall(client, auth):
    a = auth("patient_a")
    j = _say(client, a, "My son Arun lives in Chennai.")
    assert _store(client).search("pat_demo01", "Arun Chennai") == []          # nothing persisted
    j2 = _say(client, a, "Where does my son Arun live?", j["session_id"])
    assert j2["memory_used"] is False and "Arun lives" not in j2["reply_text"]
    assert "memory_blocked_no_consent" in client.app.state.conversation_service.last_trace


def test_granted_consent_allows_then_revocation_blocks_both(client, auth):
    a = auth("patient_a")
    assert client.put(CONSENT, headers=a, json={"scope": "memory", "granted": True}).status_code == 200
    j = _say(client, a, "My son Arun lives in Chennai.")
    j2 = _say(client, a, "Where does my son Arun live?", j["session_id"])
    assert j2["memory_used"] is True and "Arun" in j2["reply_text"]

    assert client.put(CONSENT, headers=a, json={"scope": "memory", "granted": False}).json()["version"] == 3
    before = len(_store(client).search("pat_demo01", "Arun Chennai Kovai", k=50))
    j3 = _say(client, a, "Arun moved to Kovai with his family.", j["session_id"])
    assert j3["memory_used"] is False                                          # recall blocked
    assert len(_store(client).search("pat_demo01", "Arun Chennai Kovai", k=50)) == before  # no new write


def test_consent_is_per_patient(client, auth):
    client.put(CONSENT, headers=auth("patient_a"), json={"scope": "memory", "granted": True})
    _say(client, auth("patient_b"), "My sister Lakshmi cooks for me.")
    assert _store(client).search("pat_demo02", "Lakshmi") == []               # B never opted in


def test_unreadable_consent_fails_closed():
    from app.core.guardrails.prototype import PrototypeGuardrails
    from app.core.llm.gateway import build_gateway
    from app.core.storage.memory import InMemoryMemoryStore
    from app.modules.conversation.service import ConversationServiceImpl

    class Broken:
        def is_granted(self, *_):
            raise RuntimeError("db down")

    class Sink:
        def record(self, *_):
            pass
    svc = ConversationServiceImpl(build_gateway(True, "mock", ()), PrototypeGuardrails(),
                                  InMemoryMemoryStore(), Sink(), Broken())
    assert svc.memory_allowed("pat_demo01") is False
    assert ConversationServiceImpl(build_gateway(True, "mock", ()), PrototypeGuardrails(),
                                   InMemoryMemoryStore(), Sink()).memory_allowed("pat_demo01") is False
