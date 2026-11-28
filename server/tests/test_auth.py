def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json() == {"ok": True}


def test_device_route_requires_key(client, dev_headers):
    assert client.get("/device/mosaico-01/screen").status_code == 401
    assert client.get("/device/mosaico-01/screen", headers={"X-Device-Key": "wrong"}).status_code == 401
    assert client.get("/device/mosaico-01/screen", headers=dev_headers).status_code in (200, 204)
