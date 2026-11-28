import pytest
from fastmcp import Client

from app import agreement, convoai, jobs, photos, screen, tools
from app.db import get_db

D = "mosaico-01"
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64 + b"\xff\xd9"


def token(job_id: int) -> str:
    return get_db().execute("SELECT view_token FROM jobs WHERE id=?", (job_id,)).fetchone()["view_token"]


@pytest.fixture
def job():
    job_id = jobs.start_job(D, "Encik Ali", 2, "Jalan Ampang", 150)
    jobs.record_consent(D, True)
    return token(job_id)


def test_unknown_token_is_404(client):
    assert client.get("/m/nope-nope-nope").status_code == 404
    assert client.get("/m/nope-nope-nope/state").status_code == 404


def test_page_and_state(client, job):
    assert "GigBuddy job" in client.get(f"/m/{job}").text
    jobs.next_step(D)
    jobs.add_finding(D, "coil very dirty")
    s = client.get(f"/m/{job}/state").json()
    assert s["job"]["customer"] == "Encik Ali" and s["job"]["consent"] == "given"
    assert s["sop"]["current"] == 1 and s["screen"]["view"] == "step"
    assert any(e["kind"] == "finding" for e in s["events"])
    assert s["day"]["count"] == 1 and s["agreement"] is None


def test_live_captions_need_consent(client, respx_mock):
    job_id = jobs.start_job(D, "Ah Kow")
    convoai.ACTIVE[D] = {"agent_id": "ag1", "channel": "ch"}
    route = respx_mock.get(url__regex=r".*/agents/ag1/history").respond(
        json={"contents": [{"role": "user", "content": "what's next"}]})
    s = client.get(f"/m/{token(job_id)}/state").json()
    assert s["captions"]["live"] is False and not route.called  # consent not given yet
    jobs.record_consent(D, True)
    s = client.get(f"/m/{token(job_id)}/state").json()
    assert s["captions"]["live"] is True and s["captions"]["lines"][0]["content"] == "what's next"


def test_phone_photo_fills_pending_request(client, job):
    ref = photos.request_photo(D, "old_part", "capacitor")
    r = client.post(f"/m/{job}/photo?kind=old_part", content=JPEG, headers={"Content-Type": "image/jpeg"})
    assert r.status_code == 200
    row = get_db().execute("SELECT * FROM photos WHERE ref=?", (ref,)).fetchone()
    assert row["path"] and screen.get(D)["view"] == "idle"
    s = client.get(f"/m/{job}/state").json()
    assert s["photos"][0]["label"] == "OLD PART" and s["photo_request"] is None
    assert client.get(s["photos"][0]["src"]).status_code == 200


def test_phone_photo_other_kind_keeps_screen(client, job):
    photos.request_photo(D, "old_part")
    r = client.post(f"/m/{job}/photo?kind=before", content=JPEG, headers={"Content-Type": "image/jpeg"})
    assert r.status_code == 200 and screen.get(D)["view"] == "photo"
    assert client.post(f"/m/{job}/photo?kind=selfie", content=JPEG).status_code == 400
    assert client.post(f"/m/{job}/photo?kind=after", content=b"not a jpeg").status_code == 400


def test_parts_search(client, job):
    hits = client.get(f"/m/{job}/parts", params={"q": "capacitor 35"}).json()
    assert hits and all("price_rm" in h for h in hits)
    assert len(client.get(f"/m/{job}/parts").json()) > 0


def test_sign_on_phone(client, job):
    assert client.post(f"/m/{job}/sign", json={"strokes": [[[1, 1], [9, 9]]]}).status_code == 409  # nothing to sign
    agreement.create_agreement(D, [{"desc": "Chemical wash", "price_rm": 150}])
    assert client.post(f"/m/{job}/sign", json={"strokes": []}).status_code == 400
    r = client.post(f"/m/{job}/sign", json={"strokes": [[[10, 10], [200, 90], [400, 150]]]})
    assert r.status_code == 200 and r.json()["url"].endswith(".pdf")
    s = client.get(f"/m/{job}/state").json()
    assert s["agreement"]["signed"] and s["job"]["status"] == "closed" and s["day"]["billed_rm"] == 150
    assert client.post(f"/m/{job}/photo?kind=after", content=JPEG).status_code == 409  # closed job


async def test_show_job_link_tool(job):
    async with Client(tools.mcp) as c:
        out = await c.call_tool("show_job_link", {})
    view = screen.get(D)
    assert view["view"] == "qr" and view["data"]["url"] == f"https://gb.example/m/{job}"
    assert "QR" in out.content[0].text


def test_migration_adds_column_to_old_db(tmp_path):
    import sqlite3
    from app import db
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE jobs(id INTEGER PRIMARY KEY, device_id TEXT NOT NULL, customer_name TEXT NOT NULL,"
                " units INT, address TEXT, quote_rm REAL, status TEXT, step_index INT, consent INT, created_at TEXT)")
    old.commit(); old.close()
    cols = [r[1] for r in db.connect(str(path)).execute("PRAGMA table_info(jobs)")]
    assert "view_token" in cols
    db.connect(str(path))  # second run is a no-op
