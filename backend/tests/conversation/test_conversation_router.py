def test_conversation_router_registered(client):
    r = client.get("/v1/conversation/status")
    assert r.status_code == 200
    assert r.json()["module"] == "conversation"
