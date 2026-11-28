from fastmcp import Client

from app import agreement, jobs, photos, screen, tools
from app.db import get_db

D = "mosaico-01"
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64 + b"\xff\xd9"


def tiny_jpeg() -> bytes:
    import io
    from PIL import Image  # pillow ships with fpdf2
    buf = io.BytesIO()
    Image.new("RGB", (64, 48), (200, 80, 40)).save(buf, "JPEG")
    return buf.getvalue()


def test_request_photo_sets_view_and_logs():
    jobs.start_job(D, "Encik Ali")
    ref = photos.request_photo(D, "old_part", "burnt resistor")
    assert ref.startswith("ph_")
    view = screen.get(D)
    assert view["view"] == "photo" and view["data"] == {"id": ref, "kind": "old_part", "note": "burnt resistor", "capture": False}


def test_bad_kind_rejected():
    jobs.start_job(D, "A")
    import pytest
    with pytest.raises(ValueError):
        photos.request_photo(D, "selfie", "")


def test_take_photo_sets_capture_flag():
    jobs.start_job(D, "A")
    ref = photos.request_photo(D, "before", "control board")
    assert photos.take_photo(D) == ref
    assert screen.get(D)["data"]["capture"] is True


def test_take_photo_without_request_creates_step_photo():
    jobs.start_job(D, "A")
    jobs.next_step(D)
    ref = photos.take_photo(D)
    row = get_db().execute("SELECT * FROM photos WHERE ref=?", (ref,)).fetchone()
    assert row["kind"] == "step" and "Isolate power" in row["note"]


def test_upload_with_ref_labels_photo(client, dev_headers):
    jobs.start_job(D, "Encik Ali")
    ref = photos.request_photo(D, "old_part", "burnt resistor")
    r = client.post(f"/device/{D}/photo?ref={ref}", content=JPEG, headers={**dev_headers, "Content-Type": "image/jpeg"})
    assert r.status_code == 200 and r.json()["photo_id"] == ref
    assert screen.get(D)["view"] == "idle"
    assert any("photo: old_part: burnt resistor" in l for l in jobs.job_log(D))


def test_upload_without_ref_uses_step_context(client, dev_headers):
    jobs.start_job(D, "A")
    jobs.next_step(D)
    jobs.next_step(D)
    r = client.post(f"/device/{D}/photo", content=JPEG, headers=dev_headers)
    row = get_db().execute("SELECT * FROM photos WHERE ref=?", (r.json()["photo_id"],)).fetchone()
    assert row["kind"] == "step" and row["step_n"] == 2 and "Confirm the fault" in row["note"]


def test_upload_rejects_non_jpeg_and_huge(client, dev_headers):
    jobs.start_job(D, "A")
    assert client.post(f"/device/{D}/photo", content=b"GIF89a", headers=dev_headers).status_code == 400
    big = b"\xff\xd8" + b"\x00" * (2 * 1024 * 1024)
    assert client.post(f"/device/{D}/photo", content=big, headers=dev_headers).status_code == 400


def test_upload_twice_same_ref_409(client, dev_headers):
    jobs.start_job(D, "A")
    ref = photos.request_photo(D, "after", "")
    client.post(f"/device/{D}/photo?ref={ref}", content=JPEG, headers=dev_headers)
    assert client.post(f"/device/{D}/photo?ref={ref}", content=JPEG, headers=dev_headers).status_code == 409


def test_upload_without_job_409(client, dev_headers):
    assert client.post(f"/device/{D}/photo", content=JPEG, headers=dev_headers).status_code == 409


def test_pdf_includes_photos_and_job_page_shows_them(client, dev_headers):
    jobs.start_job(D, "Encik Ali")
    for kind, note in (("before", "burnt resistor"), ("after", "LED lit again")):
        ref = photos.request_photo(D, kind, note)
        client.post(f"/device/{D}/photo?ref={ref}", content=tiny_jpeg(), headers=dev_headers)
    ag = agreement.create_agreement(D, [{"desc": "Diagnosis", "price_rm": 150}])
    url = client.post(f"/device/{D}/agreement/{ag['id']}/sign", json={"strokes": [[[1, 1], [50, 50]]]},
                      headers=dev_headers).json()["url"]
    pdf = client.get(url.removeprefix("https://gb.example")).content
    assert pdf.startswith(b"%PDF") and b"/Subtype /Image" in pdf
    job_id = get_db().execute("SELECT id FROM jobs").fetchone()["id"]
    page = client.get(f"/jobs/{job_id}?key=test-key").text
    assert "burnt resistor" in page and f"/jobs/{job_id}/photos/" in page
    img = page.split(f"/jobs/{job_id}/photos/")[1].split("'")[0]
    assert client.get(f"/jobs/{job_id}/photos/{img}").status_code == 200


async def test_photo_tools():
    async with Client(tools.mcp) as c:
        await c.call_tool("start_job", {"customer_name": "A"})
        r = await c.call_tool("request_photo", {"kind": "new_part", "note": "new servo"})
        assert "NEW PART" in r.content[0].text
        r = await c.call_tool("take_photo", {})
        assert "ph_" in r.content[0].text
