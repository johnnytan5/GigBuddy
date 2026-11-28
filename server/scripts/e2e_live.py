"""End-to-end check of a running GigBuddy server, through its public URL.

Plays one demo job the way the agent and device would: MCP tools + device API + phone page + PDF.
Uses device id `e2e-test`, then deletes that device's rows (run from the server dir so it can reach the DB).

    cd server && .venv/bin/python scripts/e2e_live.py            # reads BASE/keys from .env
    .venv/bin/python scripts/e2e_live.py --agora                 # also start+stop a real ConvoAI agent
    .venv/bin/python scripts/e2e_live.py --vision                # also run find_part on a photo (uses LLM credits)
"""
import asyncio
import io
import sys
from pathlib import Path

import httpx
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.config import get_settings  # noqa: E402

D = "e2e-test"
results: list[tuple[bool, str]] = []


def check(ok: bool, name: str, detail: str = "") -> None:
    results.append((bool(ok), name))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail and not ok else ""))


def jpeg() -> bytes:
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (320, 240), (30, 60, 140))
    ImageDraw.Draw(im).text((10, 10), "SG90 micro servo", fill=(255, 255, 255))
    buf = io.BytesIO()
    im.save(buf, "JPEG")
    return buf.getvalue()


async def main(agora: bool, vision: bool) -> int:
    s = get_settings()
    base = s.public_base_url.rstrip("/")
    dev = {"X-Device-Key": s.device_key}
    http = httpx.AsyncClient(base_url=base, timeout=30)
    version = 0

    async def screen():
        nonlocal version
        r = await http.get(f"/device/{D}/screen", params={"since": version}, headers=dev)
        if r.status_code == 200:
            version = r.json()["version"]
            return r.json()
        return None

    # 1. health + auth walls
    r = await http.get("/health")
    check(r.status_code == 200, "GET /health")
    check((await http.post("/mcp/", json={})).status_code == 401, "MCP rejects missing token")
    check((await http.get(f"/device/{D}/screen", headers={"X-Device-Key": "wrong"})).status_code == 401,
          "device API rejects wrong key")
    check((await http.get("/jobs", params={"key": "wrong"})).status_code == 401, "job list rejects wrong key")
    await screen()  # sync version

    transport = StreamableHttpTransport(f"{base}/mcp/", headers={"Authorization": f"Bearer {s.mcp_token}",
                                                                 "X-Device-Id": D})
    async with Client(transport) as mcp:
        async def tool(name, args=None) -> str:
            out = await mcp.call_tool(name, args or {})
            return out.content[0].text if out.content else ""

        names = {t.name for t in await mcp.list_tools()}
        want = {"start_job", "record_consent", "get_next_step", "add_finding", "get_job_log", "request_approval",
                "create_agreement", "request_photo", "take_photo", "list_parts", "get_part_price", "find_part",
                "quote_part", "show_job_link", "cancel_fall_alert"}
        check(want <= names, f"MCP lists {len(names)} tools", f"missing {want - names}")

        # 2. job flow
        check("started" in await tool("start_job", {"customer_name": "E2E Test", "units": 1}), "start_job")
        check("yes" in await tool("record_consent", {"granted": True}), "record_consent")
        step = await tool("get_next_step", {"step_number": 1})
        v = await screen()
        check("Step 1" in step and v and v["view"] == "step", "get_next_step shows step card")
        check("Logged" in await tool("add_finding", {"text": "dispense valve servo stalls"}), "add_finding")
        check("valve servo" in await tool("get_job_log"), "get_job_log recalls finding")

        # 3. parts: demo rig catalog
        check("SRV-SG90" in await tool("list_parts", {"category": "servo"}), "list_parts servo")
        price = await tool("get_part_price", {"part": "servo"})
        check("SRV-SG90" in price and "RM6.50" in price, "get_part_price servo", price)
        check("LED-5-RED" in await tool("find_part", {"description": "red led"}), "find_part by text")
        q = await tool("quote_part", {"sku": "SRV-SG90", "qty": 1})
        v = await screen()
        ok = v and v["view"] == "approval" and v["data"]["price_rm"] == 6.5
        check(ok, "quote_part shows catalog price for approval", q)
        if ok:
            r = await http.post(f"/device/{D}/action", json={"action": "approve", "ref": v["data"]["id"]}, headers=dev)
            check(r.status_code == 204 and "approved" in await tool("get_job_log"), "device approve -> logged")

        # 4. photos
        await tool("request_photo", {"kind": "old_part", "note": "old servo"})
        v = await screen()
        check(v and v["view"] == "photo" and v["data"]["kind"] == "old_part", "request_photo shows photo view")
        if v and v["view"] == "photo":
            r = await http.post(f"/device/{D}/photo", params={"ref": v["data"]["id"]}, content=jpeg(),
                                headers={**dev, "Content-Type": "image/jpeg"})
            check(r.status_code == 200, "device uploads JPEG", r.text[:120])
        if vision:
            out = await tool("find_part", {"use_latest_photo": True})
            check("SRV-SG90" in out, "find_part from photo (vision)", out[:160])

        # 5. phone page
        await tool("show_job_link")
        v = await screen()
        phone = v["data"]["url"] if v and v["view"] == "qr" else ""
        check("/m/" in phone, "show_job_link puts phone QR on screen")
        if phone:
            path = phone.removeprefix(base)
            check((await http.get(path)).status_code == 200, "phone page loads")
            st = (await http.get(path + "/state")).json()
            check(st["job"]["customer"] == "E2E Test" and st["photos"], "phone state has job + photo")
            check((await http.get(st["photos"][0]["src"])).status_code == 200, "phone photo served")
            check((await http.get(path + "/parts", params={"q": "breadboard"})).json()[0]["sku"] == "BB-830",
                  "phone parts search")

        # 6. fall alert, cancelled well inside the 15 s window (no Telegram)
        r = await http.post(f"/device/{D}/fall", headers=dev)
        v = await screen()
        check(r.status_code == 202 and v and v["view"] == "alert", "fall -> alert screen")
        check(await tool("cancel_fall_alert") == "Fall alert cancelled.", "cancel_fall_alert stops the 15 s escalation")

        # 7. agreement + signature + PDF
        out = await tool("create_agreement", {"items": [{"desc": "Diagnosis", "price_rm": 50},
                                                         {"desc": "SG90 servo replaced", "price_rm": 38}]})
        v = await screen()
        ok = v and v["view"] == "agreement" and v["data"]["total_rm"] == 88
        check(ok, "create_agreement: server total RM88", out)
        if ok:
            r = await http.post(f"/device/{D}/agreement/{v['data']['id']}/sign", headers=dev,
                                json={"strokes": [[[40, 40], [200, 90], [400, 60]]]})
            url = r.json().get("url", "")
            check(r.status_code == 200 and url.endswith(".pdf"), "sign on device")
            pdf = await http.get(url.removeprefix(base))
            check(pdf.status_code == 200 and pdf.content[:4] == b"%PDF", "agreement PDF downloads",
                  f"{pdf.status_code} {len(pdf.content)} bytes")

    # 8. optional: real ConvoAI agent
    if agora:
        r = await http.post(f"/device/{D}/session/start", headers=dev)
        check(r.status_code == 200 and r.json().get("agent_id"), "ConvoAI agent joins", r.text[:160])
        await asyncio.sleep(2)
        check((await http.post(f"/device/{D}/session/stop", headers=dev)).status_code == 204, "ConvoAI agent leaves")

    await http.aclose()
    failed = [n for ok, n in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} passed" + (f"; failed: {', '.join(failed)}" if failed else ""))
    return 1 if failed else 0


def cleanup() -> None:
    from app.db import get_db
    db = get_db()
    ids = [r["id"] for r in db.execute("SELECT id FROM jobs WHERE device_id=?", (D,))]
    from app import agreement
    for i in ids:  # files first, then rows
        for p in db.execute("SELECT path FROM photos WHERE job_id=? AND path IS NOT NULL", (i,)):
            Path(p["path"]).unlink(missing_ok=True)
        for a in db.execute("SELECT token FROM agreements WHERE job_id=?", (i,)):
            (agreement.pdf_dir() / f"{a['token']}.pdf").unlink(missing_ok=True)
    for table in ("events", "agreements", "photos", "transcripts"):
        db.executemany(f"DELETE FROM {table} WHERE job_id=?", [(i,) for i in ids])
    db.execute("DELETE FROM jobs WHERE device_id=?", (D,))
    print(f"cleaned up {len(ids)} e2e job(s)")


if __name__ == "__main__":
    code = asyncio.run(main("--agora" in sys.argv, "--vision" in sys.argv))
    cleanup()
    sys.exit(code)
