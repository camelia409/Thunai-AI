from app.modules.voice.providers import tone_wav

M, C, L = "/v1/support/mood", "/v1/support/consent", "/v1/support/legacy"
CONFIRM = {"attestation": True, "simulation": True}


def _legacy(client, h, tct="tct_demo0001", **extra):
    data = {"title": "Note", "language": "en", "original_recording": "true", **extra}
    if tct:
        data["trusted_contact_id"] = tct
    return client.post(L, headers=h, data=data, files={"audio": ("n.wav", tone_wav(1.0), "audio/wav")})


def test_mood_create_and_list(client, auth):
    r = client.post(M, headers=auth("patient_a"), json={"label": "tired", "intensity": 4, "note": "long day"})
    assert r.status_code == 201 and r.json()["source"] == "self_report"
    assert client.get(M, headers=auth("patient_a")).json()["count"] == 1
    assert client.post(M, headers=auth("patient_a"), json={"label": "depressed", "intensity": 9}).status_code == 400
    assert client.post(M, headers=auth("caregiver_a"), json={"label": "calm", "intensity": 1}).status_code == 403


def test_caregiver_consent_grant_and_revoke(client, auth):
    client.post(M, headers=auth("patient_a"), json={"label": "calm", "intensity": 2})
    assert client.get(M, headers=auth("caregiver_a")).json()["code"] == "CONSENT_REQUIRED"
    g = client.put(C, headers=auth("patient_a"), json={"scope": "mood_sharing", "granted": True}).json()
    assert g["granted"] is True and g["version"] == 2
    assert client.get(M, headers=auth("caregiver_a")).json()["count"] == 1
    r = client.put(C, headers=auth("patient_a"), json={"scope": "mood_sharing", "granted": False}).json()
    assert r["version"] == 3
    assert client.get(M, headers=auth("caregiver_a")).status_code == 403  # revocation is immediate
    assert client.put(C, headers=auth("caregiver_a"), json={"scope": "mood_sharing", "granted": True}).status_code == 403
    assert client.get(M, headers=auth("trusted_a")).status_code == 403
    states = client.get(C, headers=auth("caregiver_a")).json()["items"]
    assert {s["scope"]: s["granted"] for s in states} == {"mood_sharing": False, "conversation_summary_sharing": False,
                                                            "memory": False}  # A02 contract scope


def test_consent_is_patient_scoped(client, auth):
    client.put(C, headers=auth("patient_b"), json={"scope": "mood_sharing", "granted": True})
    assert client.get(M, headers=auth("caregiver_a")).status_code == 403


def test_legacy_crud_and_cross_patient(client, auth):
    A, B = auth("patient_a"), auth("patient_b")
    lg = _legacy(client, A, tct=None)
    assert lg.status_code == 201 and lg.json()["status"] == "draft"
    lid = lg.json()["id"]
    assert client.get(L, headers=B).json()["items"] == []
    assert client.patch(f"{L}/{lid}", headers=B, json={"title": "x"}).status_code == 404
    assert client.delete(f"{L}/{lid}", headers=B).status_code == 404
    assert client.patch(f"{L}/{lid}", headers=A, json={"action": "seal"}).status_code == 409  # no trusted contact
    assert client.patch(f"{L}/{lid}", headers=A, json={"trusted_contact_id": "tct_other0001"}).status_code == 400
    assert client.patch(f"{L}/{lid}", headers=A, json={}).status_code == 400
    assert client.patch(f"{L}/{lid}", headers=A, json={"title": "Edited"}).json()["title"] == "Edited"
    assert client.delete(f"{L}/{lid}", headers=A).status_code == 204
    assert client.patch(f"{L}/{lid}", headers=A, json={"title": "again"}).status_code == 404
    row = client.app.state.support_service.repo.query("select audio, status from legacy_messages where id=?", (lid,))[0]
    assert row["audio"] is None and row["status"] == "deleted"


def test_legacy_requires_original_recording_attestation(client, auth):
    assert _legacy(client, auth("patient_a"), original_recording="false").status_code == 400
    r = client.post(L, headers=auth("patient_a"), data={"title": "x", "language": "en", "original_recording": "true"},
                    files={"audio": ("n.avi", b"123", "video/x-msvideo")})
    assert r.status_code == 415


def test_release_requires_sealed_state_and_assigned_contact(client, auth):
    lid = _legacy(client, auth("patient_a")).json()["id"]
    assert client.post(f"{L}/{lid}/confirm", headers=auth("trusted_a"), json=CONFIRM).status_code == 409  # draft
    assert client.post(f"{L}/{lid}/confirm", headers=auth("patient_a"), json=CONFIRM).status_code == 403
    assert client.post(f"{L}/{lid}/confirm", headers=auth("trusted_a"), json={"attestation": True}).status_code == 400
    assert client.post(f"{L}/{lid}/confirm", headers=auth("trusted_a"),
                       json={"attestation": True, "simulation": False}).status_code == 400


def test_release_blocked_even_with_confirmation(client, auth):
    lid = _legacy(client, auth("patient_a")).json()["id"]
    assert client.patch(f"{L}/{lid}", headers=auth("patient_a"), json={"action": "seal"}).json()["status"] == "sealed"
    r = client.post(f"{L}/{lid}/confirm", headers=auth("trusted_a"), json=CONFIRM)
    assert r.status_code == 200
    j = r.json()
    assert j["status"] == "sealed"
    assert [e["event_type"] for e in j["events"]] == ["confirmation_received", "release_blocked"]
    assert all(e["simulated"] for e in j["events"])
    assert "released_simulated" not in {m["status"] for m in client.get(L, headers=auth("patient_a")).json()["items"]}


def test_release_after_revocation_blocked(client, auth):
    lid = _legacy(client, auth("patient_a")).json()["id"]
    client.patch(f"{L}/{lid}", headers=auth("patient_a"), json={"action": "seal"})
    assert client.patch(f"{L}/{lid}", headers=auth("patient_a"), json={"action": "revoke"}).json()["status"] == "revoked"
    r = client.post(f"{L}/{lid}/confirm", headers=auth("trusted_a"), json=CONFIRM)
    assert r.status_code == 409 and r.json()["code"] == "INVALID_STATE"
    assert client.app.state.support_service.events(lid) == ["release_blocked"]
    client.delete(f"{L}/{lid}", headers=auth("patient_a"))
    assert client.post(f"{L}/{lid}/confirm", headers=auth("trusted_a"), json=CONFIRM).status_code == 404


def test_absence_alone_never_releases(client, auth):
    lid = _legacy(client, auth("patient_a")).json()["id"]
    client.patch(f"{L}/{lid}", headers=auth("patient_a"), json={"action": "seal"})
    # No confirmation, no patient activity: nothing in the system can release it.
    for _ in range(3):
        items = client.get(L, headers=auth("patient_a")).json()["items"]
    assert items[0]["status"] == "sealed"
    assert client.app.state.support_service.events(lid) == []
