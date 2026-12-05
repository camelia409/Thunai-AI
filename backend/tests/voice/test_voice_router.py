def test_voice_router_registered(client):
    r = client.get("/v1/voice/status")
    assert r.status_code == 200
    assert r.json()["module"] == "voice"
