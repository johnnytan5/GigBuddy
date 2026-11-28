"""Simulated demo run against the live server: real LLM + real MCP tools, scripted technician/customer, fake device.

The script speaks the lines; the LLM (same prompt and tools as ConvoAI) decides what to say and which tools to call;
tools run on the live server through /mcp; this script plays the device (uploads photos, taps Approve, signs).
Run from server/:  .venv/bin/python scripts/simulate_run.py
"""
import asyncio
import json
import sys
import time
from pathlib import Path

import httpx
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import convoai  # noqa: E402
from app.config import get_settings  # noqa: E402

D = "sim-01"
PHOTOS = {"before": "photos/vezTDjaJdsG53cgX.jpg", "damage": "photos/BXf1qBUS8nfrwozV.jpg",
          "after": "photos/L1CcxYvQoLGRos7w.jpg"}
SCRIPT = [
    ("Technician", "Hi Buddy. Customer is Puan Siti Aminah, her Coway dispenser status light is not on."),
    ("Customer", "Yes, you can record."),
    ("Technician", "Take a before photo of the board. Snap."),
    ("Technician", "The LED is not lighting at all."),
    ("Technician", "Buddy, look at the LED. Is it the right way round?"),
    ("Technician", "Okay, long leg is on the ground rail."),
    ("Technician", "Flipped it, still nothing. Oh, there's no resistor in the circuit."),
    ("Technician", "Yes, quote one 220 ohm resistor."),
    ("Technician", "Okay resistor in, LED is on now. Take an after photo, snap."),
    ("Technician", "Did I forget anything?"),
    ("Technician", "Valve servo works, I tested it. Okay wrap up: diagnosis fee, board repair labour and the resistor."),
    ("Technician", "Send the report to my supervisor."),
]
t0 = time.monotonic()


def say(who: str, text: str) -> None:
    print(f"[{time.monotonic() - t0:5.1f}s] {who:<10} {text}", flush=True)


async def main() -> None:
    s = get_settings()
    llm = convoai.primary_llm(s)
    base = s.public_base_url
    dev = {"X-Device-Key": s.device_key}
    http = httpx.AsyncClient(timeout=60)
    version = 0
    shot = set()
    lock = asyncio.Lock()

    async def device_tick() -> None:
        async with lock:
            await _device_tick()

    async def device_loop() -> None:
        """Like the real device: poll the screen in the background (needed while look_at_photo waits)."""
        while True:
            await device_tick()
            await asyncio.sleep(0.5)

    async def _device_tick() -> None:
        """Act like the device: react to whatever the server just put on the screen."""
        nonlocal version
        r = await http.get(f"{base}/device/{D}/screen", params={"since": version}, headers=dev)
        if r.status_code != 200:
            return
        v = r.json()
        version = v["version"]
        view, data = v["view"], v["data"]
        if view == "step":
            say("  screen", f"STEP {data['n']}/{data['total']}: {data['title']}")
        elif view == "photo" and not data.get("capture"):
            say("  screen", f"PHOTO {data['kind'].upper()} '{data['note']}' (waiting for snap)")
        elif view == "photo" and data["id"] not in shot:
            shot.add(data["id"])
            jpeg = Path(PHOTOS.get(data["kind"], PHOTOS["after"])).read_bytes()
            say("  screen", f"PHOTO {data['kind'].upper()} '{data['note']}' -> device snaps, uploads {len(jpeg)//1024} KB")
            r = await http.post(f"{base}/device/{D}/photo", params={"ref": data["id"]}, content=jpeg,
                                headers={**dev, "Content-Type": "image/jpeg"})
            say("  device", f"upload {r.status_code}")
        elif view == "approval":
            say("  screen", f"APPROVAL {data['item']}  RM{data['price_rm']:.2f}")
            await asyncio.sleep(0.5)
            r = await http.post(f"{base}/device/{D}/action", json={"action": "approve", "ref": data["id"]}, headers=dev)
            say("Customer", f"(taps Approve) -> {r.status_code}")
        elif view == "agreement":
            say("  screen", f"AGREEMENT {' | '.join(data['lines'])}  total RM{data['total_rm']:.2f}")
            await asyncio.sleep(2)  # customer reads it first
            strokes = [[[60, 60], [140, 20], [220, 80], [300, 30], [380, 70]], [[80, 110], [360, 100]]]
            r = await http.post(f"{base}/device/{D}/agreement/{data['id']}/sign", json={"strokes": strokes}, headers=dev)
            say("Customer", f"(signs on screen) -> {r.status_code} {r.json().get('url', '')}")
        elif view == "qr":
            say("  screen", f"QR {data.get('caption', '')}")

    transport = StreamableHttpTransport(f"{base}/mcp/", headers={"Authorization": f"Bearer {s.mcp_token}", "X-Device-Id": D})
    async with Client(transport) as mcp:
        defs = [{"type": "function", "function": {"name": t.name, "description": t.description or "",
                                                  "parameters": t.input_schema}} for t in await mcp.list_tools()]
        poller = asyncio.create_task(device_loop())
        history = [{"role": "assistant", "content": convoai.GREETING}]
        say("Buddy", convoai.GREETING)

        async def complete() -> dict:
            body = {"model": llm["model"], "max_tokens": 700, "tools": defs,
                    "messages": [{"role": "system", "content": convoai.SYSTEM_PROMPT}] + history}
            if llm["reasoning_effort"]:
                body["reasoning_effort"] = llm["reasoning_effort"]
            started = time.monotonic()
            r = await http.post(llm["url"], json=body, headers={"Authorization": f"Bearer {llm['api_key']}"})
            r.raise_for_status()
            return r.json()["choices"][0]["message"], time.monotonic() - started

        for who, line in SCRIPT:
            say(who, line)
            history.append({"role": "user", "content": line})
            for _ in range(4):  # tool rounds per turn
                msg, took = await complete()
                calls = msg.get("tool_calls") or []
                history.append({"role": "assistant", "content": msg.get("content") or "",
                                **({"tool_calls": calls} if calls else {})})
                if msg.get("content"):
                    say("Buddy", f"{msg['content']}   ({took:.1f}s)")
                if not calls:
                    break
                for c in calls:
                    args = json.loads(c["function"]["arguments"] or "{}")
                    out = await mcp.call_tool(c["function"]["name"], args, raise_on_error=False)
                    text = out.content[0].text if out.content else ""
                    say("  tool", f"{c['function']['name']}({json.dumps(args, ensure_ascii=False)}) -> {text[:160]!r}")
                    history.append({"role": "tool", "tool_call_id": c["id"], "content": text})
                    await device_tick()
            await device_tick()
        poller.cancel()
    await http.aclose()
    say("done", f"total {time.monotonic() - t0:.0f}s of model + tool time")


asyncio.run(main())
