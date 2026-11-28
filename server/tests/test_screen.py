from app import screen


def test_set_view_bumps_version():
    v1 = screen.set_view("d", "step", {"n": 1, "total": 8, "title": "x", "detail": "y"})
    v2 = screen.set_view("d", "idle", {})
    assert v2 == v1 + 1


def test_title_truncated():
    screen.set_view("d", "step", {"n": 1, "total": 8, "title": "x" * 100, "detail": ""})
    assert len(screen.get("d")["data"]["title"]) == 64


def test_lines_limited():
    screen.set_view("d", "agreement", {"id": "ag_1", "lines": ["l" * 80] * 10, "total_rm": 1})
    lines = screen.get("d")["data"]["lines"]
    assert len(lines) == 8 and all(len(l) == 64 for l in lines)


def test_default_is_idle():
    assert screen.get("new") == {"version": 0, "view": "idle", "data": {}}


def test_poll_since(client, dev_headers):
    assert client.get("/device/d/screen?since=0", headers=dev_headers).status_code == 204
    screen.set_view("d", "qr", {"url": "https://a", "caption": "c"})
    r = client.get("/device/d/screen?since=0", headers=dev_headers)
    assert r.status_code == 200 and r.json()["view"] == "qr"
    assert client.get(f"/device/d/screen?since={r.json()['version']}", headers=dev_headers).status_code == 204
