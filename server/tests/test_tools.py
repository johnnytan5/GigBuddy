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
        assert await call(c, "get_next_step") == jobs.NO_JOB
        assert await call(c, "add_finding", {"text": "x"}) == jobs.NO_JOB


async def test_full_job_via_tools():
    async with Client(tools.mcp) as c:
        assert "Encik Ali" in await call(c, "start_job", {"customer_name": "Encik Ali", "units": 2})
        await call(c, "record_consent", {"granted": True})
        assert "Step 1" in await call(c, "get_next_step")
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
