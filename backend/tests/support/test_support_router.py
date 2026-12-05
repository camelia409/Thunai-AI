def test_support_router_registered(client):
    r = client.get("/v1/support/status")
    assert r.status_code == 200
    assert r.json()["module"] == "support"
