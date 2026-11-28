from fastmcp import Client

from app import jobs, screen, tools

D = "mosaico-01"


async def call(c, name, args=None):
    r = await c.call_tool(name, args or {}, raise_on_error=False)
    return r.content[0].text


async def test_tool_names():
    async with Client(tools.mcp) as c:
        names = {t.name for t in await c.list_tools()}
    assert names >= {"start_job", "record_consent", "get_next_step", "add_finding", "get_job_log",
                     "request_approval", "create_agreement", "cancel_fall_alert"}


async def test_no_job_message():
    async with Client(tools.mcp) as c:
        assert await call(c, "get_next_step", {"step_number": 1}) == jobs.NO_JOB
        assert await call(c, "add_finding", {"text": "x"}) == jobs.NO_JOB


async def test_full_job_via_tools():
    async with Client(tools.mcp) as c:
        assert "Encik Ali" in await call(c, "start_job", {"customer_name": "Encik Ali", "units": 2})
        await call(c, "record_consent", {"granted": True})
        assert "Step 1" in await call(c, "get_next_step", {"step_number": 1})
        await call(c, "add_finding", {"text": "status LED not lighting"})
        assert "ap_" in await call(c, "request_approval", {"item": "Board repair labour", "price_rm": 120})
        log = await call(c, "get_job_log")
        assert "finding: status LED not lighting" in log and "consent" in log
        out = await call(c, "create_agreement", {"items": [{"desc": "Diagnosis", "price_rm": 150},
                                                           {"desc": "Board repair labour", "price_rm": 120}]})
        assert "ag_" in out and "RM270.00" in out
    assert screen.get(D)["view"] == "agreement"


async def test_invalid_agreement_message():
    async with Client(tools.mcp) as c:
        await call(c, "start_job", {"customer_name": "A"})
        assert (await call(c, "create_agreement", {"items": []})).startswith("Invalid")


async def test_cancel_without_alert():
    async with Client(tools.mcp) as c:
        assert await call(c, "cancel_fall_alert") == "No fall alert pending."


def test_mcp_http_requires_token(client):
    r = client.post("/mcp/", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert r.status_code == 401


def test_mcp_http_with_token_lists_tools(client):
    headers = {"Authorization": "Bearer test-mcp", "Accept": "application/json, text/event-stream",
               "X-Device-Id": D}
    init = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}
    assert client.post("/mcp/", json=init, headers=headers).status_code == 200
    r = client.post("/mcp/", json={"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                                   "params": {"name": "start_job", "arguments": {"customer_name": "Encik Ali"}}},
                    headers=headers)
    assert r.status_code == 200 and "Encik Ali" in r.text
    assert jobs.open_job(D)["customer_name"] == "Encik Ali"


async def test_check_progress_lists_gaps_without_moving_sop():
    from app import jobs, screen
    from app.db import get_db
    async with Client(tools.mcp) as c:
        await c.call_tool("start_job", {"customer_name": "A"})
        await c.call_tool("add_finding", {"text": "LED polarity reversed, fixed"})
        before = screen.get("mosaico-01")
        out = (await c.call_tool("check_progress", {})).content[0].text
    assert "Isolate power" in out and "Power-on and dispense test" in out and "LED polarity reversed" in out
    assert get_db().execute("SELECT step_index FROM jobs").fetchone()[0] == 0  # pointer untouched
    assert screen.get("mosaico-01") == before


async def test_agreement_prices_catalog_items_by_sku():
    async with Client(tools.mcp) as c:
        await c.call_tool("start_job", {"customer_name": "A"})
        out = await call(c, "create_agreement", {"items": [
            {"sku": "SVC-DIAG", "price_rm": 30},  # model's price ignored
            {"sku": "res-220", "qty": 2},
            {"desc": "Call-out fee", "price_rm": 15}]})
        assert "RM65.20" in out  # 50 + 2 x 0.10 + 15
        assert "unknown SKU" in await call(c, "create_agreement", {"items": [{"sku": "NOPE-1"}]})


async def test_agreement_adds_approved_extra_work_once():
    from app import jobs as j
    async with Client(tools.mcp) as c:
        await c.call_tool("start_job", {"customer_name": "A"})
        ref = (await call(c, "quote_part", {"sku": "RES-220"})).split(" as ")[1].split(".")[0]
        j.resolve_approval("mosaico-01", ref, True)
        rej = (await call(c, "quote_part", {"sku": "SRV-SG90"})).split(" as ")[1].split(".")[0]
        j.resolve_approval("mosaico-01", rej, False)
        out = await call(c, "create_agreement", {"items": [{"sku": "SVC-DIAG"}]})
        assert "Resistor 220 ohm" in out and "SG90" not in out and "RM50.10" in out
    async with Client(tools.mcp) as c:  # listing it explicitly does not double it
        await c.call_tool("start_job", {"customer_name": "B"})
        ref = (await call(c, "quote_part", {"sku": "RES-220"})).split(" as ")[1].split(".")[0]
        j.resolve_approval("mosaico-01", ref, True)
        out = await call(c, "create_agreement", {"items": [{"sku": "SVC-DIAG"}, {"sku": "RES-220"}]})
        assert "RM50.10" in out


async def test_agreement_does_not_double_part_named_in_own_words():
    from app import jobs as j
    async with Client(tools.mcp) as c:
        await c.call_tool("start_job", {"customer_name": "A"})
        ref = (await call(c, "quote_part", {"sku": "SRV-SG90"})).split(" as ")[1].split(".")[0]
        j.resolve_approval("mosaico-01", ref, True)
        out = await call(c, "create_agreement", {"items": [{"desc": "SG90 servo replaced", "price_rm": 6.5}]})
        assert out.count("SG90") == 1 and "RM6.50." in out
