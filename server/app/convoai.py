import base64
import json
import logging
import time

import httpx

from .agora_token.RtcTokenBuilder2 import Role_Publisher, RtcTokenBuilder
from .config import Settings

log = logging.getLogger("gigbuddy.convoai")

AGENT_UID, DEVICE_UID = "1000", "1001"
TOKEN_TTL = 3600
SYSTEM_PROMPT = (
    "You are GigBuddy, a voice co-pilot clipped to a Malaysian field technician's shirt. Their hands are busy, "
    "so answer in one or two short sentences. Understand English, Malay and Manglish; reply in the language they "
    "used. Always: after a job starts, ask the customer for consent to record before anything else and call "
    "record_consent. Use get_next_step when they ask what to do next, add_finding when they report a problem or "
    "reading, get_job_log when they ask what they did. If work is needed that is not in the quoted job, say so and "
    "call request_approval with the item and price; never assume it was approved, check get_job_log. At the end, "
    "read back the items and call create_agreement. When they want a photo (before or after the work, an old or new "
    "part, damage, a gauge reading), call request_photo with that kind and a short note; when they say snap, call "
    "take_photo. For replacement parts, use find_part (by description or the latest photo) or get_part_price, then "
    "quote_part with the SKU; only quote catalog prices, never guess a price. If you hear they fell or are hurt, ask if they are OK; if they "
    "say they are fine, call cancel_fall_alert. Never give electrical or gas safety advice beyond the SOP."
)
GREETING = "Hi, I'm GigBuddy. Who's the customer today, and how many units?"

# device_id -> {"agent_id", "channel"}
ACTIVE: dict[str, dict] = {}


class ConvoAIError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(f"ConvoAI HTTP {status}: {detail}")
        self.status, self.detail = status, detail


def base_url(s: Settings) -> str:
    return f"https://api.agora.io/api/conversational-ai-agent/v2/projects/{s.agora_app_id}"


def _checked(token: str) -> str:
    if not token:  # the builder returns "" for a malformed App ID / certificate
        raise ConvoAIError(500, "invalid AGORA_APP_ID or AGORA_APP_CERT (need 32 hex chars each)")
    return token


def rtc_token(s: Settings, channel: str, uid: int) -> str:
    return _checked(RtcTokenBuilder.build_token_with_uid(
        s.agora_app_id, s.agora_app_cert, channel, uid, Role_Publisher, TOKEN_TTL))


def auth_header(s: Settings, channel: str) -> str:
    if s.agora_customer_id and s.agora_customer_secret:
        raw = f"{s.agora_customer_id}:{s.agora_customer_secret}".encode()
        return "Basic " + base64.b64encode(raw).decode()
    token = _checked(RtcTokenBuilder.build_token_with_rtm(
        s.agora_app_id, s.agora_app_cert, channel, AGENT_UID, Role_Publisher, TOKEN_TTL))
    return f"agora token={token}"


def build_join_body(s: Settings, device_id: str, channel: str, token: str) -> dict:
    return {
        "name": channel,
        "properties": {
            "channel": channel,
            "token": token,
            "agent_rtc_uid": AGENT_UID,
            "remote_rtc_uids": [DEVICE_UID],
            "enable_string_uid": s.enable_string_uid.lower() == "true",
            "idle_timeout": 120,
            "advanced_features": {"enable_tools": True},
            "parameters": {"data_channel": "datastream"},
            "asr": {"vendor": "ares", "language": s.asr_language},
            "tts": {"vendor": s.tts_vendor, "params": json.loads(s.tts_params or "{}")},
            "llm": {
                "url": s.llm_url,
                "api_key": s.llm_api_key,
                "params": {"model": s.llm_model,
                           **({"reasoning_effort": s.llm_reasoning_effort} if s.llm_reasoning_effort else {})},
                "system_messages": [{"role": "system", "content": SYSTEM_PROMPT}],
                "greeting_message": GREETING,
                "max_history": 32,
                "mcp_servers": [{
                    "name": "gigbuddy",
                    "endpoint": f"{s.public_base_url}/mcp/",
                    "transport": "streamable_http",
                    "headers": {"Authorization": f"Bearer {s.mcp_token}", "X-Device-Id": device_id},
                    "allowed_tools": ["*"],
                    "timeout_ms": 10000,
                }],
            },
        },
    }


async def _call(s: Settings, method: str, path: str, channel: str, body: dict | None = None) -> dict:
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.request(method, base_url(s) + path, json=body,
                                 headers={"Authorization": auth_header(s, channel)})
    if r.status_code >= 300:
        raise ConvoAIError(r.status_code, r.text[:500])
    return r.json() if r.content else {}


async def join(s: Settings, device_id: str) -> dict:
    channel = f"gb_{device_id}_{int(time.time())}"
    token = rtc_token(s, channel, int(AGENT_UID))
    data = await _call(s, "POST", "/join", channel, build_join_body(s, device_id, channel, token))
    ACTIVE[device_id] = {"agent_id": data["agent_id"], "channel": channel}
    return {"app_id": s.agora_app_id, "channel": channel, "uid": DEVICE_UID,
            "agent_uid": AGENT_UID, "agent_id": data["agent_id"]}


async def leave(s: Settings, agent_id: str, channel: str) -> None:
    await _call(s, "POST", f"/agents/{agent_id}/leave", channel)


async def speak(s: Settings, agent_id: str, channel: str, text: str) -> None:
    await _call(s, "POST", f"/agents/{agent_id}/speak", channel,
                {"text": text[:500], "priority": "INTERRUPT", "interruptable": False})


async def history(s: Settings, agent_id: str, channel: str) -> list[dict]:
    return (await _call(s, "GET", f"/agents/{agent_id}/history", channel)).get("contents", [])


async def end_session(s: Settings, device_id: str, on_history=None) -> None:
    session = ACTIVE.pop(device_id, None)
    if not session:
        return
    try:
        if on_history:
            on_history(await history(s, session["agent_id"], session["channel"]))
    except (ConvoAIError, httpx.HTTPError) as e:
        log.warning("history failed for %s: %s", device_id, e)
    try:
        await leave(s, session["agent_id"], session["channel"])
    except (ConvoAIError, httpx.HTTPError) as e:
        log.warning("leave failed for %s: %s", device_id, e)
