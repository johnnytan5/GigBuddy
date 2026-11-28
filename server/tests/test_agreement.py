import pytest

from app import agreement, jobs, screen
from app.db import get_db

D = "mosaico-01"
ITEMS = [{"desc": "Diagnosis", "price_rm": 150}, {"desc": "Board repair labour", "price_rm": 120.5}]
SIG = {"strokes": [[[100, 100], [200, 150], [300, 120]]]}


def make(customer="Encik Ali"):
    jobs.start_job(D, customer, 2, "Jalan Ampang", 150)
    jobs.record_consent(D, True)
    return agreement.create_agreement(D, ITEMS, "thanks")


def test_total_computed_server_side():
    ag = make()
    assert ag["total_rm"] == 270.5 and ag["id"].startswith("ag_")
    view = screen.get(D)
    assert view["view"] == "agreement"
    assert view["data"]["lines"] == ["Diagnosis RM150.00", "Board repair labour RM120.50"]
    assert view["data"]["total_rm"] == 270.5


@pytest.mark.parametrize("items", [[], [{"desc": "x", "price_rm": -1}], [{"desc": " ", "price_rm": 1}],
                                   [{"desc": "x", "price_rm": 100001}], [{"desc": "x"}]])
def test_rejects_bad_items(items):
    jobs.start_job(D, "A")
    with pytest.raises(ValueError):
        agreement.create_agreement(D, items)


def test_more_than_8_lines():
    jobs.start_job(D, "A")
    agreement.create_agreement(D, [{"desc": f"item {i}", "price_rm": 1} for i in range(12)])
    lines = screen.get(D)["data"]["lines"]
    assert len(lines) == 8 and lines[-1] == "+5 more"


def test_sign_produces_pdf_and_qr(client, dev_headers):
    ag = make()
    r = client.post(f"/device/{D}/agreement/{ag['id']}/sign", json=SIG, headers=dev_headers)
    assert r.status_code == 200
    url = r.json()["url"]
    assert url.startswith("https://gb.example/a/") and url.endswith(".pdf")
    pdf = client.get(url.removeprefix("https://gb.example"))
    assert pdf.headers["content-type"] == "application/pdf" and pdf.content.startswith(b"%PDF")
    view = screen.get(D)
    assert view["view"] == "qr" and view["data"]["url"] == url
    assert get_db().execute("SELECT status FROM jobs").fetchone()["status"] == "closed"


def test_sign_empty_400(client, dev_headers):
    ag = make()
    r = client.post(f"/device/{D}/agreement/{ag['id']}/sign", json={"strokes": []}, headers=dev_headers)
    assert r.status_code == 400


def test_sign_twice_409_same_url(client, dev_headers):
    ag = make()
    first = client.post(f"/device/{D}/agreement/{ag['id']}/sign", json=SIG, headers=dev_headers).json()["url"]
    r = client.post(f"/device/{D}/agreement/{ag['id']}/sign", json=SIG, headers=dev_headers)
    assert r.status_code == 409 and r.json()["url"] == first


def test_sign_other_device_404(client, dev_headers):
    ag = make()
    assert client.post(f"/device/other/agreement/{ag['id']}/sign", json=SIG, headers=dev_headers).status_code == 404


def test_pdf_non_latin_name(client, dev_headers):
    ag = make("Tan 陈 / Muthu முத்து")
    r = client.post(f"/device/{D}/agreement/{ag['id']}/sign", json=SIG, headers=dev_headers)
    assert r.status_code == 200
    assert client.get(r.json()["url"].removeprefix("https://gb.example")).content.startswith(b"%PDF")


def test_unknown_pdf_404(client):
    assert client.get("/a/nope.pdf").status_code == 404


def test_action_approve(client, dev_headers):
    jobs.start_job(D, "A")
    ref = jobs.request_approval(D, "Gas", 120)
    assert client.post(f"/device/{D}/action", json={"action": "approve", "ref": ref}, headers=dev_headers).status_code == 204
    assert any("approved: Gas" in l for l in jobs.job_log(D))


def test_jobs_pages_need_key(client):
    make()
    assert client.get("/jobs").status_code == 401
    page = client.get("/jobs?key=test-key")
    assert page.status_code == 200 and "Encik Ali" in page.text
    job_id = get_db().execute("SELECT id FROM jobs").fetchone()["id"]
    detail = client.get(f"/jobs/{job_id}?key=test-key")
    assert detail.status_code == 200 and "consent" in detail.text


def test_customer_pdf_is_the_service_report(monkeypatch):
    from app import report
    monkeypatch.setattr(report, "render", lambda job: b"%PDF-SERVICE-REPORT " + job["customer_name"].encode())
    ag = make("Puan Siti")
    url = agreement.sign(D, ag["id"], SIG["strokes"])
    token = url.rsplit("/", 1)[1]
    assert (agreement.pdf_dir() / token).read_bytes() == b"%PDF-SERVICE-REPORT Puan Siti"


def test_report_draws_signature_without_error():
    from app import report
    ag = make()
    agreement.sign(D, ag["id"], [[[100, 300], [200, 250], [300, 320]], [[120, 340], [380, 330]]])
    job = get_db().execute("SELECT * FROM jobs ORDER BY id DESC LIMIT 1").fetchone()
    assert report.render(job)[:4] == b"%PDF"
