import asyncio

import httpx
import respx
from fastmcp import Client

from app import jobs, photos, screen, tools
from app.db import get_db

D = "mosaico-01"
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32 + b"\xff\xd9"
LLM = "https://openrouter.ai/api/v1/chat/completions"


def vision_says(text):
    return respx.post(LLM).mock(return_value=httpx.Response(200, json={"choices": [{"message": {"content": text}}]}))


async def device_uploads_when_asked():
    """Fake device: wait for the capture signal, then upload."""
    for _ in range(40):
        await asyncio.sleep(0.1)
        v = screen.get(D)
        if v["view"] == "photo" and v["data"].get("capture"):
            photos.save_upload(D, JPEG, v["data"]["id"])
            return


@respx.mock
async def test_look_takes_fresh_photo_and_answers():
    jobs.start_job(D, "A")
    route = vision_says("The long leg is on the ground rail; flip the LED.")
    async with Client(tools.mcp) as c:
        uploader = asyncio.create_task(device_uploads_when_asked())
        out = (await c.call_tool("look_at_photo", {"question": "Is the LED the right way round?"})).content[0].text
        await uploader
    assert out == "The long leg is on the ground rail; flip the LED."
    sent = route.calls[0].request.content.decode()
    assert "Is the LED the right way round?" in sent and "data:image/jpeg;base64," in sent
    row = get_db().execute("SELECT * FROM photos").fetchone()
    assert row["kind"] == "step" and row["note"].startswith("check:") and row["path"]
    assert any(e["kind"] == "vision" for e in jobs.events(row["job_id"]))


@respx.mock
async def test_look_uses_latest_photo():
    jobs.start_job(D, "A")
    photos.save_upload(D, JPEG, photos.request_photo(D, "before", "board"))
    vision_says("A 220 ohm resistor is fitted in row 12.")
    async with Client(tools.mcp) as c:
        out = (await c.call_tool("look_at_photo", {"question": "resistor fitted?", "new_photo": False})).content[0].text
    assert "220 ohm" in out


async def test_look_times_out_without_camera(monkeypatch):
    monkeypatch.setattr(photos, "SNAP_WAIT_S", 0.5)
    monkeypatch.setattr(photos.snap_and_wait, "__defaults__", (0.5,))
    jobs.start_job(D, "A")
    async with Client(tools.mcp) as c:
        out = (await c.call_tool("look_at_photo", {"question": "x"})).content[0].text
    assert out.startswith("The camera did not send a photo")


@respx.mock
async def test_look_vision_down():
    jobs.start_job(D, "A")
    photos.save_upload(D, JPEG, photos.request_photo(D, "before", "board"))
    respx.post(LLM).mock(return_value=httpx.Response(500))
    async with Client(tools.mcp) as c:
        out = (await c.call_tool("look_at_photo", {"question": "x", "new_photo": False})).content[0].text
    assert out.startswith("Could not read the photo")


async def test_look_needs_job():
    async with Client(tools.mcp) as c:
        out = (await c.call_tool("look_at_photo", {"question": "x"})).content[0].text
    assert out == jobs.NO_JOB
