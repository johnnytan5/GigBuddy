"""Talk to the live LLM with the real system prompt and tool list; fake tool results. Run from server/.

    .venv/bin/python scripts/prompt_eval.py
"""
import asyncio
import sys
from pathlib import Path

import httpx
from fastmcp import Client

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import convoai, tools  # noqa: E402
from app.config import get_settings  # noqa: E402

LINES = [
    "Okay, the status LED on the board is not lighting up.",
    "Hmm, I checked, the long leg is on the ground rail.",
    "Okay I flipped it, now it is on. Nice.",
    "Did I forget anything?",
    "Okay what is next?",
]
FAKE = {
    "add_finding": "Logged.",
    "check_progress": "SOP checklist:\n1. Isolate power\n2. Confirm the fault\n3. Open the service panel\n"
                      "4. Inspect the control board\n5. Test the status LED circuit\n6. Test the dispense valve actuator\n"
                      "7. Replace faulty parts\n8. Power-on and dispense test\n\nJob log so far:\n"
                      "finding: status LED not lighting\nfinding: LED polarity reversed, fixed",
    "list_parts": "LED-5-GRN LED 5 mm green RM0.20; LED-5-RED LED 5 mm red RM0.20",
    "get_part_price": "LED-5-GRN LED 5 mm green RM0.20",
    "get_next_step": "Step 6 of 8: Test the dispense valve actuator. Run the valve servo through open and close.",
}


async def main() -> None:
    s = get_settings()
    llm = convoai.primary_llm(s)
    async with Client(tools.mcp) as c:
        defs = [{"type": "function", "function": {"name": t.name, "description": t.description or "",
                                                  "parameters": t.input_schema}} for t in await c.list_tools()]
    history = [{"role": "assistant", "content": "Job #3 started for Puan Siti. Consent recorded: yes."}]
    async with httpx.AsyncClient(timeout=60) as http:
        async def ask():
            body = {"model": llm["model"], "max_tokens": 600, "tools": defs,
                    "messages": [{"role": "system", "content": convoai.SYSTEM_PROMPT}] + history}
            if llm["reasoning_effort"]:
                body["reasoning_effort"] = llm["reasoning_effort"]
            r = await http.post(llm["url"], json=body, headers={"Authorization": f"Bearer {llm['api_key']}"})
            return r.json()["choices"][0]["message"]

        for line in sys.argv[1:] or LINES:
            history.append({"role": "user", "content": line})
            m = await ask()
            calls = m.get("tool_calls") or []
            print(f"TECH:  {line}\nBUDDY: {m.get('content')!r}  tools={[c['function']['name'] + c['function']['arguments'] for c in calls]}")
            history.append({"role": "assistant", "content": m.get("content") or "", **({"tool_calls": calls} if calls else {})})
            if calls:
                for c in calls:
                    history.append({"role": "tool", "tool_call_id": c["id"], "content": FAKE.get(c["function"]["name"], "OK")})
                m = await ask()
                print(f"  ...after tools: {m.get('content')!r}  tools={[c['function']['name'] + c['function']['arguments'] for c in m.get('tool_calls') or []]}")
                history.append({"role": "assistant", "content": m.get("content") or ""})
            print()


asyncio.run(main())
