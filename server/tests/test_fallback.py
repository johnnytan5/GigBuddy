import json

import httpx
import respx

from app import convoai, jobs, parts, photos
from app.config import get_settings

D = "mosaico-01"
META = "https://api.meta.ai/v1/chat/completions"
OR = "https://openrouter.ai/api/v1/chat/completions"
JOIN = "https://api.agora.io/api/conversational-ai-agent/v2/projects/970ca35de60c44645bbae8a215061b33/join"
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32 + b"\xff\xd9"


def setup_meta_with_fallback(monkeypatch):
    for k, v in {"LLM_PROVIDER": "meta", "MUSE_API_KEY": "m", "LLM_FALLBACK_PROVIDER": "openrouter",
                 "OPENROUTER_API_KEY": "or"}.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()
    convoai._probe_cache.clear()


@respx.mock
def test_session_uses_primary_when_healthy(monkeypatch, client, dev_headers):
    setup_meta_with_fallback(monkeypatch)
    respx.post(META).mock(return_value=httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]}))
    join = respx.post(JOIN).mock(return_value=httpx.Response(200, json={"agent_id": "A1", "status": "RUNNING"}))
    assert client.post(f"/device/{D}/session/start", headers=dev_headers).status_code == 200
    llm = json.loads(join.calls[0].request.content)["properties"]["llm"]
    assert llm["url"] == META and llm["api_key"] == "m" and llm["params"]["model"] == "muse-ember-1.0"


@respx.mock
def test_session_falls_back_when_primary_out_of_credits(monkeypatch, client, dev_headers):
    setup_meta_with_fallback(monkeypatch)
    respx.post(META).mock(return_value=httpx.Response(402, json={"error": {"message": "insufficient credits"}}))
    join = respx.post(JOIN).mock(return_value=httpx.Response(200, json={"agent_id": "A1", "status": "RUNNING"}))
    assert client.post(f"/device/{D}/session/start", headers=dev_headers).status_code == 200
    llm = json.loads(join.calls[0].request.content)["properties"]["llm"]
    assert llm["url"] == OR and llm["api_key"] == "or" and llm["params"] == {"model": "openai/gpt-4o-mini"}


@respx.mock
def test_probe_result_cached(monkeypatch, client, dev_headers):
    setup_meta_with_fallback(monkeypatch)
    probe = respx.post(META).mock(return_value=httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]}))
    respx.post(JOIN).mock(return_value=httpx.Response(200, json={"agent_id": "A1", "status": "RUNNING"}))
    respx.post(url__regex=r".*/agents/A1/leave").mock(return_value=httpx.Response(200, json={}))
    client.post(f"/device/{D}/session/start", headers=dev_headers)
    client.post(f"/device/{D}/session/start", headers=dev_headers)
    assert probe.call_count == 1


@respx.mock
async def test_vision_falls_back(monkeypatch):
    setup_meta_with_fallback(monkeypatch)
    jobs.start_job(D, "A")
    photos.save_upload(D, JPEG, photos.request_photo(D, "old_part", ""))
    respx.post(META).mock(return_value=httpx.Response(402, text="no credits"))
    fb = respx.post(OR).mock(return_value=httpx.Response(200, json={
        "choices": [{"message": {"content": "dual run capacitor 35+5 uF"}}]}))
    result = await parts.find_part(D, "", "latest")
    assert result["hits"][0]["sku"] == "CAP-35-5"
    assert fb.calls[0].request.headers["authorization"] == "Bearer or"
