import json

import httpx
import pytest
from app.db import get_db
import respx
from fastmcp import Client

from app import jobs, parts, photos, screen, tools

D = "mosaico-01"
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32 + b"\xff\xd9"
LLM = "https://openrouter.ai/api/v1/chat/completions"


def test_catalog_loaded():
    rows = parts.list_parts()
    assert len(rows) >= 10 and all(r["price_rm"] > 0 for r in rows)


def test_list_by_category():
    rows = parts.list_parts("capacitor")
    assert rows and all(r["category"] == "capacitor" for r in rows)


def test_get_part_by_sku_and_name():
    p = parts.get_part("CAP-35-5")
    assert p and p["sku"] == "CAP-35-5"
    assert parts.get_part("dual run capacitor")["category"] == "capacitor"
    assert parts.get_part("zzz unicorn") is None


def test_search_text_ranks_and_malay_synonym():
    hits = parts.search("kapasitor 35uF")
    assert hits and hits[0]["category"] == "capacitor"
    assert parts.search("ro membrane")[0]["sku"].startswith("WP-RO")


def test_search_is_injection_safe():
    assert isinstance(parts.search('" OR 1=1 -- * NEAR( ^'), list)  # FTS syntax chars never reach MATCH
    assert parts.search("") == []


def test_quote_part_uses_db_price():
    jobs.start_job(D, "Encik Ali")
    ref, total = parts.quote_part(D, "CAP-35-5", 2)
    p = parts.get_part("CAP-35-5")
    assert total == round(p["price_rm"] * 2, 2)
    view = screen.get(D)
    assert view["view"] == "approval" and view["data"]["price_rm"] == total and p["name"] in view["data"]["item"]


def test_quote_unknown_sku():
    jobs.start_job(D, "A")
    with pytest.raises(ValueError):
        parts.quote_part(D, "NOPE-1", 1)
    with pytest.raises(ValueError):
        parts.quote_part(D, "CAP-35-5", 0)


@respx.mock
async def test_find_part_from_photo():
    jobs.start_job(D, "A")
    ref = photos.request_photo(D, "old_part", "")
    photos.save_upload(D, JPEG, ref)
    route = respx.post(LLM).mock(return_value=httpx.Response(200, json={
        "choices": [{"message": {"content": "dual run capacitor 35+5 uF 450V"}}]}))
    result = await parts.find_part(D, "", "latest")
    assert result["seen"] == "dual run capacitor 35+5 uF 450V"
    assert result["hits"][0]["sku"] == "CAP-35-5"
    body = json.loads(route.calls[0].request.content)
    assert body["model"] == "openai/gpt-4o-mini"
    assert body["messages"][0]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")


async def test_find_part_without_photo_errors():
    jobs.start_job(D, "A")
    with pytest.raises(ValueError):
        await parts.find_part(D, "", "latest")


@respx.mock
async def test_find_part_vision_down_falls_back_to_text():
    jobs.start_job(D, "A")
    photos.save_upload(D, JPEG, photos.request_photo(D, "old_part", ""))
    respx.post(LLM).mock(return_value=httpx.Response(500, text="boom"))
    result = await parts.find_part(D, "fan motor", "latest")
    assert result["seen"] == "" and result["hits"][0]["category"] == "fan_motor"


async def test_part_tools():
    async with Client(tools.mcp) as c:
        await c.call_tool("start_job", {"customer_name": "A"})
        out = (await c.call_tool("list_parts", {"category": "capacitor"})).content[0].text
        assert "CAP-35-5" in out and "RM" in out
        out = (await c.call_tool("get_part_price", {"part": "CAP-35-5"})).content[0].text
        assert "RM" in out
        out = (await c.call_tool("find_part", {"description": "indoor fan motor"})).content[0].text
        assert "FAN-" in out
        out = (await c.call_tool("quote_part", {"sku": "CAP-35-5", "qty": 1})).content[0].text
        assert "ap_" in out and "RM" in out
        out = (await c.call_tool("get_part_price", {"part": "unicorn horn"})).content[0].text
        assert "No part" in out


@respx.mock
async def test_vision_uses_own_endpoint_and_effort(monkeypatch):
    monkeypatch.setenv("VISION_URL", "https://api.meta.ai/v1/chat/completions")
    monkeypatch.setenv("VISION_API_KEY", "meta-key")
    monkeypatch.setenv("VISION_MODEL", "muse-ember-1.0")
    monkeypatch.setenv("VISION_REASONING_EFFORT", "low")
    from app.config import get_settings
    get_settings.cache_clear()
    jobs.start_job(D, "A")
    photos.save_upload(D, JPEG, photos.request_photo(D, "old_part", ""))
    route = respx.post("https://api.meta.ai/v1/chat/completions").mock(return_value=httpx.Response(200, json={
        "choices": [{"message": {"content": "dual run capacitor 35+5 uF"}}]}))
    await parts.find_part(D, "", "latest")
    req = route.calls[0].request
    sent = json.loads(req.content)
    assert req.headers["authorization"] == "Bearer meta-key"
    assert sent["model"] == "muse-ember-1.0" and sent["reasoning_effort"] == "low"


@pytest.mark.parametrize("query,sku", [("servo", "SRV-SG90"), ("sg90 micro servo", "SRV-SG90"),
                                       ("red led", "LED-5-RED"), ("220 ohm resistor", "RES-220"),
                                       ("jumper wire male male", "WIRE-JMP-MM"), ("breadboard", "BB-830"),
                                       ("lampu merah", "LED-5-RED"), ("diagnosis fee", "SVC-DIAG")])
def test_demo_rig_parts_found(query, sku):
    assert parts.search(query)[0]["sku"] == sku


def test_catalog_reloads_on_new_process():
    parts.ensure_loaded()
    get_db().execute("UPDATE parts SET price_rm=999 WHERE sku='RES-220'")
    parts._loaded = False  # what a restart does
    assert parts.get_part("RES-220")["price_rm"] == 0.1
