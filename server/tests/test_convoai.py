import json

import httpx
import respx

from app import convoai, jobs
from app.config import get_settings
from app.db import get_db

D = "mosaico-01"
BASE = "https://api.agora.io/api/conversational-ai-agent/v2/projects/970ca35de60c44645bbae8a215061b33"


def body():
    return convoai.build_join_body(get_settings(), D, "gb_ch", "tok")


def test_join_body_shape():
    b = body()
    p = b["properties"]
    assert b["name"] == "gb_ch" and p["channel"] == "gb_ch" and p["token"] == "tok"
    assert p["agent_rtc_uid"] == "1000" and p["remote_rtc_uids"] == ["1001"]
    assert p["advanced_features"]["enable_tools"] is True
    mcp = p["llm"]["mcp_servers"][0]
    assert mcp["endpoint"] == "https://gb.example/mcp/" and mcp["transport"] == "streamable_http"
    assert mcp["headers"] == {"Authorization": "Bearer test-mcp", "X-Device-Id": D}
    assert p["llm"]["system_messages"] == [{"role": "system", "content": convoai.SYSTEM_PROMPT}]
    assert p["llm"]["greeting_message"] == convoai.GREETING
    assert p["tts"] == {"vendor": "microsoft", "params": {"key": "k", "region": "southeastasia", "voice_name": "en-US-AnaNeural"}}
    assert p["llm"]["url"] == "https://openrouter.ai/api/v1/chat/completions" and p["llm"]["params"]["model"] == "openai/gpt-4o-mini"


def test_llm_override(monkeypatch):
    monkeypatch.setenv("LLM_URL", "https://my.llm/v1/chat/completions")
    monkeypatch.setenv("LLM_MODEL", "qwen")
    get_settings.cache_clear()
    llm = body()["properties"]["llm"]
    assert llm["url"] == "https://my.llm/v1/chat/completions" and llm["params"]["model"] == "qwen"


def test_rtc_token_is_accesstoken2():
    assert convoai.rtc_token(get_settings(), "gb_ch", 1000).startswith("007")


def test_auth_header_basic_then_token(monkeypatch):
    assert convoai.auth_header(get_settings(), "gb_ch").startswith("Basic ")
    monkeypatch.setenv("AGORA_CUSTOMER_ID", "")
    get_settings.cache_clear()
    assert convoai.auth_header(get_settings(), "gb_ch").startswith("agora token=007")


@respx.mock
def test_start_returns_session(client, dev_headers):
    route = respx.post(f"{BASE}/join").mock(return_value=httpx.Response(200, json={"agent_id": "A1", "status": "RUNNING"}))
    r = client.post(f"/device/{D}/session/start", headers=dev_headers)
    assert r.status_code == 200
    s = r.json()
    assert s["agent_id"] == "A1" and s["uid"] == "1001" and s["agent_uid"] == "1000" and s["app_id"] == "970ca35de60c44645bbae8a215061b33"
    assert s["channel"].startswith(f"gb_{D}_")
    sent = json.loads(route.calls[0].request.content)
    assert sent["properties"]["channel"] == s["channel"]


@respx.mock
def test_start_error_502(client, dev_headers):
    respx.post(f"{BASE}/join").mock(return_value=httpx.Response(400, json={"detail": "bad tts"}))
    r = client.post(f"/device/{D}/session/start", headers=dev_headers)
    assert r.status_code == 502 and "bad tts" in r.text


@respx.mock
def test_restart_keeps_job(client, dev_headers):
    respx.post(f"{BASE}/join").mock(return_value=httpx.Response(200, json={"agent_id": "A1", "status": "RUNNING"}))
    respx.get(f"{BASE}/agents/A1/history").mock(return_value=httpx.Response(200, json={"contents": []}))
    leave = respx.post(f"{BASE}/agents/A1/leave").mock(return_value=httpx.Response(200, json={}))
    client.post(f"/device/{D}/session/start", headers=dev_headers)
    jobs.start_job(D, "Encik Ali", 2)
    jobs.add_finding(D, "status LED not lighting")
    assert client.post(f"/device/{D}/session/start", headers=dev_headers).status_code == 200
    assert leave.called  # previous agent left before the new join
    assert client.post(f"/device/{D}/session/stop", headers=dev_headers).status_code == 204
    assert client.post(f"/device/{D}/session/start", headers=dev_headers).status_code == 200
    assert any("status LED not lighting" in l for l in jobs.job_log(D))
    assert get_db().execute("SELECT COUNT(*) c FROM jobs WHERE status='open'").fetchone()["c"] == 1


@respx.mock
def test_stop_saves_transcript_only_with_consent(client, dev_headers):
    respx.post(f"{BASE}/join").mock(return_value=httpx.Response(200, json={"agent_id": "A1", "status": "RUNNING"}))
    respx.get(f"{BASE}/agents/A1/history").mock(return_value=httpx.Response(200, json={"contents": [
        {"role": "user", "content": "service for Encik Ali"}, {"role": "assistant", "content": "Okay!"}]}))
    respx.post(f"{BASE}/agents/A1/leave").mock(return_value=httpx.Response(200, json={}))
    count = lambda: get_db().execute("SELECT COUNT(*) c FROM transcripts").fetchone()["c"]
    for consent, expected in ((False, 0), (True, 2)):
        client.post(f"/device/{D}/session/start", headers=dev_headers)
        jobs.start_job(D, "Encik Ali")
        jobs.record_consent(D, consent)
        client.post(f"/device/{D}/session/stop", headers=dev_headers)
        assert count() == expected


@respx.mock
def test_stop_survives_agora_errors(client, dev_headers):
    respx.post(f"{BASE}/join").mock(return_value=httpx.Response(200, json={"agent_id": "A1", "status": "RUNNING"}))
    respx.get(f"{BASE}/agents/A1/history").mock(return_value=httpx.Response(404, json={"detail": "gone"}))
    respx.post(f"{BASE}/agents/A1/leave").mock(side_effect=httpx.ConnectError("down"))
    client.post(f"/device/{D}/session/start", headers=dev_headers)
    assert client.post(f"/device/{D}/session/stop", headers=dev_headers).status_code == 204


def test_bad_app_cert_fails_loudly(monkeypatch, client, dev_headers):
    monkeypatch.setenv("AGORA_APP_CERT", "short")
    get_settings.cache_clear()
    r = client.post(f"/device/{D}/session/start", headers=dev_headers)
    assert r.status_code == 502 and "AGORA_APP_CERT" in r.text


def test_llm_reasoning_effort_passed(monkeypatch):
    monkeypatch.setenv("LLM_REASONING_EFFORT", "minimal")
    get_settings.cache_clear()
    assert body()["properties"]["llm"]["params"] == {"model": "openai/gpt-4o-mini", "reasoning_effort": "minimal"}


def test_llm_reasoning_effort_omitted_by_default():
    assert "reasoning_effort" not in body()["properties"]["llm"]["params"]


def test_managed_presets(monkeypatch):
    monkeypatch.setenv("TTS_VENDOR", "")
    get_settings.cache_clear()
    b = body()
    assert b["preset"] == "deepgram_nova_3,minimax_speech_2_6_turbo"
    assert b["properties"]["asr"] == {"vendor": "deepgram", "params": {"language": "en-US"}}
    assert b["properties"]["tts"]["params"]["voice_setting"]["voice_id"] == "English_captivating_female1"
    assert "api_key" in b["properties"]["llm"]  # LLM stays BYOK (Muse/OpenRouter)


def test_assemblyai_asr(monkeypatch):
    monkeypatch.setenv("ASR_VENDOR", "assemblyai")
    monkeypatch.setenv("ASSEMBLYAI_API_KEY", "aai")
    get_settings.cache_clear()
    b = body()
    assert "preset" not in b  # TTS is BYOK microsoft in conftest, ASR is BYOK assemblyai
    assert b["properties"]["asr"] == {"vendor": "assemblyai", "language": "en-US",
                                      "params": {"api_key": "aai", "language": "en-US"}}


def test_string_uid_default_matches_device_whip(monkeypatch):
    # device joins with ?stringuid=1001; agent must use string accounts or it never sees the device
    from app.agora_token.RtcTokenBuilder2 import RtcTokenBuilder
    calls = []
    monkeypatch.setattr(RtcTokenBuilder, "build_token_with_user_account",
                        staticmethod(lambda *a: calls.append(a) or "007tok"))
    s = get_settings()
    assert body()["properties"]["enable_string_uid"] is True
    assert convoai.rtc_token(s, "ch", 1000) == "007tok" and calls[0][3] == "1000"


def test_numeric_uid_opt_out(monkeypatch):
    monkeypatch.setenv("ENABLE_STRING_UID", "false")
    get_settings.cache_clear()
    assert body()["properties"]["enable_string_uid"] is False
