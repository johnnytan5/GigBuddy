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
    jobs.add_finding(D, "status LED not lighting")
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
    ref = photos.request_photo(D, "old_part", "servo")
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
    hits = client.get(f"/m/{job}/parts", params={"q": "red led"}).json()
    assert hits and all("price_rm" in h for h in hits)
    assert len(client.get(f"/m/{job}/parts").json()) > 0


def test_sign_on_phone(client, job):
    assert client.post(f"/m/{job}/sign", json={"strokes": [[[1, 1], [9, 9]]]}).status_code == 409  # nothing to sign
    agreement.create_agreement(D, [{"desc": "Diagnosis", "price_rm": 150}])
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


def _full_job():
    from app import fall  # noqa: F401
    job_id = jobs.start_job(D, "Encik Ahmad bin Ismail", 2, "No. 12, Jalan SS2/24, Petaling Jaya", 160)
    jobs.record_consent(D, True)
    for _ in range(3):
        jobs.next_step(D)
    jobs.add_finding(D, "LED not lighting, resistor missing")
    ref = jobs.request_approval(D, "SG90 micro servo", 6.5)
    jobs.resolve_approval(D, ref, True)
    photos.save_upload(D, JPEG, photos.request_photo(D, "before", "circuit before fix"))
    agreement.create_agreement(D, [{"desc": "Diagnosis", "price_rm": 50}, {"desc": "SG90 micro servo", "price_rm": 6.5}], "Recheck in 3 months")
    return job_id


def test_service_report_pdf(client):
    from app import report
    job_id = _full_job()
    job = get_db().execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    pdf = report.render(job)
    assert pdf[:4] == b"%PDF" and len(pdf) > 2000
    assert report._approvals(jobs.events(job_id)) == [
        {"item": "SG90 micro servo", "price": 6.5, "time": report._approvals(jobs.events(job_id))[0]["time"], "status": "Approved"}]
    r = client.get(f"/m/{token(job_id)}/report.pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"


async def test_send_job_report_tool(respx_mock, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    from app.config import get_settings
    get_settings.cache_clear()
    job_id = _full_job()
    doc = respx_mock.post("https://api.telegram.org/bot123:abc/sendDocument").respond(json={"ok": True})
    pic = respx_mock.post("https://api.telegram.org/bot123:abc/sendPhoto").respond(json={"ok": True})
    async with Client(tools.mcp) as c:
        out = (await c.call_tool("send_job_report", {})).content[0].text
    assert "sent to the supervisor" in out and doc.called and pic.called
    assert b"SR-" in doc.calls[0].request.content and b"Encik Ahmad" in doc.calls[0].request.content
    assert any(e["kind"] == "report" for e in jobs.events(job_id))


async def test_send_job_report_without_telegram():
    _full_job()
    async with Client(tools.mcp) as c:
        out = (await c.call_tool("send_job_report", {})).content[0].text
    assert out.startswith("Could not send the report: Telegram is not configured")


def test_technician_name_everywhere(client):
    from app import report
    job_id = _full_job()
    job = get_db().execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    assert "Tan Hao Wen" in report.summary(job)
    assert "Diagnosis RM50.00; SG90 micro servo RM6.50" in report.summary(job)
    assert "<b>Total: RM56.50</b>" in report.summary(job)
    assert client.get(f"/m/{token(job_id)}/state").json()["job"]["technician"] == "Tan Hao Wen"
    from app import convoai
    assert "Tan Hao Wen" in convoai.SYSTEM_PROMPT


async def test_after_signing_tools_say_job_finished_not_start_new():
    _full_job()
    ag = get_db().execute("SELECT id FROM agreements ORDER BY id DESC LIMIT 1").fetchone()["id"]
    agreement.sign(D, f"ag_{ag}", [[[10, 10], [200, 90]]])
    async with Client(tools.mcp) as c:
        out = (await c.call_tool("add_finding", {"text": "x"})).content[0].text
    assert "is finished" in out and "Do NOT start a new job" in out and "Encik Ahmad" in out


def test_report_skips_empty_job_opened_after_signing():
    from app import report
    job_id = _full_job()
    ag = get_db().execute("SELECT id FROM agreements ORDER BY id DESC LIMIT 1").fetchone()["id"]
    agreement.sign(D, f"ag_{ag}", [[[10, 10], [200, 90]]])
    empty = jobs.start_job(D, "Encik Ahmad bin Ismail")  # the duplicate the agent opened by mistake
    jobs.record_consent(D, True)
    assert report.latest_job(D)["id"] == job_id != empty


def test_simulated_runs_are_labelled():
    from app import report
    jobs.start_job("sim-01", "Fake")
    job = get_db().execute("SELECT * FROM jobs WHERE device_id='sim-01'").fetchone()
    assert report.summary(job).startswith("🧪 <b>SIMULATED RUN</b>")


def test_demo_page_is_public(client):
    r = client.get("/demo/")
    assert r.status_code == 200 and "GigBuddy" in r.text
    assert client.get("/demo/sample-service-report.pdf").content[:4] == b"%PDF"
