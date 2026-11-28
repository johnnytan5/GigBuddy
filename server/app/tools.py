import re
import httpx
import functools

from fastmcp import FastMCP
from fastmcp.server.dependencies import get_http_headers
from pydantic import BaseModel, Field

from typing import Literal

from . import agreement, fall, jobs, parts, photos, vision

DEFAULT_DEVICE = "mosaico-01"
mcp = FastMCP("gigbuddy")


class Item(BaseModel):
    sku: str = Field(default="", description="Catalog SKU for parts and services (e.g. SVC-DIAG, SVC-BOARD, RES-220). "
                     "With a SKU the server fills the name and the catalog price; prefer this for every catalog item.")
    qty: int = Field(default=1, ge=1, le=99, description="Quantity, for SKU items")
    desc: str = Field(default="", description="Only for items not in the catalog: what was done or supplied")
    price_rm: float | None = Field(default=None, description="Only for items not in the catalog: price in RM")


def _priced(item: Item) -> dict:
    """Catalog items get the catalog name and price; the LLM's own price is ignored for them."""
    if not item.sku:
        return {"desc": item.desc, "price_rm": item.price_rm}
    part = parts.get_part(item.sku)
    if part is None or part["sku"].upper() != item.sku.strip().upper():
        raise ValueError(f"unknown SKU {item.sku}; use find_part or get_part_price first")
    name = part["name"] + (f" x{item.qty}" if item.qty > 1 else "")
    return {"desc": name, "price_rm": round(part["price_rm"] * item.qty, 2)}


def device() -> str:
    return get_http_headers().get("x-device-id") or DEFAULT_DEVICE


def spoken(fn):
    """Turn domain errors into short sentences the agent can say."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except jobs.NoOpenJob as e:
            return str(e)
        except ValueError as e:
            return f"Invalid: {e}"
    return wrapper


@mcp.tool
@spoken
def start_job(customer_name: str, units: int = 1, address: str = "", quote_rm: float = 0) -> str:
    """Start a new service job for a customer. Call when the technician names the customer."""
    job_id = jobs.start_job(device(), customer_name, units, address, quote_rm)
    return f"Job #{job_id} started for {customer_name}, {units} unit(s). Ask the customer for recording consent now."


@mcp.tool
@spoken
def record_consent(granted: bool) -> str:
    """Record whether the customer agreed to the conversation being recorded."""
    jobs.record_consent(device(), granted)
    return f"Consent recorded: {'yes' if granted else 'no, nothing will be stored'}."


@mcp.tool(description=(
    "Only when the technician asks what to do next: show one SOP step on the screen and return it. Never call "
    "this on your own initiative. step_number: the first step NOT yet done, judged from the conversation and job "
    "log (work done freely counts). SOP steps: " +
    "; ".join(f"{i + 1} {s['title']}" for i, s in enumerate(jobs.sop()["steps"])) + "."))
@spoken
def get_next_step(step_number: int) -> str:
    step = jobs.next_step(device(), step_number)
    if step is None:
        return "All SOP steps are done."
    return f"Step {step['n']} of {step['total']}: {step['title']}. {step['detail']}"


@mcp.tool
@spoken
def check_progress() -> str:
    """When the technician asks if they forgot or missed anything, or what is left: the SOP checklist and what
    the job log shows so far. Compare them and mention at most the two most important steps not yet covered, in one sentence. Does not move
    the SOP pointer or change the screen."""
    job = jobs.open_job(device())
    steps = jobs.sop()["steps"]
    lines = [f"{i + 1}. {s['title']}: {s['detail']}" + (" [walked through]" if i < job["step_index"] else "")
             for i, s in enumerate(steps)]
    log = jobs.job_log(device())
    return ("SOP checklist:\n" + "\n".join(lines) + "\n\nJob log so far:\n" + ("\n".join(log) or "nothing logged") +
            "\n\nA step counts as covered if it was walked through or the log or conversation shows it was done.")


@mcp.tool(description=(
    "Log a problem, reading, fix or observation the technician reports. step_number: if this shows an SOP step "
    "was done, its number, so the report counts it; else 0. SOP steps: " +
    "; ".join(f"{i + 1} {s['title']}" for i, s in enumerate(jobs.sop()["steps"])) + "."))
@spoken
def add_finding(text: str, step_number: int = 0) -> str:
    jobs.add_finding(device(), text, step_number)
    return f"Logged: {text}."


@mcp.tool
@spoken
def get_job_log() -> str:
    """Return the timestamped log of this job: steps, findings, approvals, consent."""
    lines = jobs.job_log(device())
    return "\n".join(lines) if lines else "Nothing logged yet."


@mcp.tool
@spoken
def request_approval(item: str, price_rm: float) -> str:
    """Show extra work outside the quote on screen for the customer to approve or reject."""
    if price_rm < 0:
        raise ValueError("price_rm must not be negative")
    ref = jobs.request_approval(device(), item, price_rm)
    return (f"Shown to the customer as {ref}: {item} RM{price_rm:.2f}. Ask them to tap Approve or Reject, "
            "then check get_job_log.")


@mcp.tool
@spoken
def create_agreement(items: list[Item], notes: str = "") -> str:
    """Create the service agreement from the job's line items and show it on screen for the customer to sign.
    Bill only what the technician names: usually SVC-DIAG (diagnosis) plus the parts used, by sku;
    SVC-BOARD (repair labour) only if they ask for labour.
    the server fills the price. Use desc + price_rm only for something not in the catalog.
    Extra work the customer approved on screen is added automatically."""
    from .report import _approvals
    lines = [_priced(i) for i in items]
    words = lambda s: {w for w in re.findall(r"\w+", s.lower()) if len(w) > 2}
    listed = [words(l["desc"]) for l in lines]

    def already_listed(item: str) -> bool:  # same part in the model's own words counts as listed
        w = words(item)
        return any(w and len(w & l) * 2 >= len(w) for l in listed)

    added = [{"desc": a["item"], "price_rm": a["price"]} for a in _approvals(jobs.events(jobs.open_job(device())["id"]))
             if a["status"] == "Approved" and not already_listed(a["item"])]
    result = agreement.create_agreement(device(), lines + added, notes)
    lines_said = "; ".join(f"{l['desc']} RM{l['price_rm']:.2f}" for l in lines + added)
    return (f"Agreement {result['id']} is on screen: {lines_said}. Total RM{result['total_rm']:.2f}. "
            "Ask the customer to check it and sign on the screen.")


@mcp.tool
@spoken
def request_photo(kind: Literal["before", "after", "old_part", "new_part", "damage", "reading"], note: str = "") -> str:
    """Get the camera ready for a labelled photo. kind: before/after the work, old_part removed, new_part fitted,
    damage found, or a gauge/meter reading. note: what is in the photo, e.g. 'capacitor 35uF'."""
    ref = photos.request_photo(device(), kind, note)
    return (f"Camera ready for {photos.LABELS[kind]}{': ' + note if note else ''} ({ref}). "
            "Ask them to tap Snap on the screen, or call take_photo when they say snap.")


@mcp.tool
@spoken
def take_photo() -> str:
    """Take the photo now (hands-free). Uses the pending request_photo label, else labels it with the current SOP step."""
    ref = photos.take_photo(device())
    return f"Taking photo {ref} now."


def _fmt(p: dict) -> str:
    stock = "in stock" if p["stock"] > 0 else "out of stock"
    return f"{p['sku']}: {p['name']}, RM{p['price_rm']:.2f}, {stock}"


@mcp.tool
def list_parts(category: str = "") -> str:
    """List catalog parts, optionally one category: led, resistor, servo, wire, breadboard, sensor, valve, heater,
    power, filter, ro_membrane, uv_lamp, service."""
    rows = parts.list_parts(category)
    return "\n".join(_fmt(p) for p in rows) if rows else f"No parts in category '{category}'."


@mcp.tool
def get_part_price(part: str) -> str:
    """Price and stock for one part, by SKU or by name."""
    p = parts.get_part(part)
    return _fmt(p) if p else f"No part matching '{part}'. Try find_part."


LOOK_PROMPT = (
    "This photo is from a camera clipped to a technician repairing the low-voltage control circuit of a Coway water "
    "dispenser, built on a breadboard (LEDs, resistors, a valve servo, jumper wires). Answer the technician's "
    "question in ONE short spoken sentence, concrete about which leg, row or wire. If the photo is too blurry or the "
    "thing is not visible, say so and say where to point the camera. Question: {q}"
)


@mcp.tool
async def look_at_photo(question: str, new_photo: bool = True) -> str:
    """Look with the camera and answer a visual question, e.g. 'is the LED the right way round?', 'is a resistor
    fitted?', 'does the wiring look right?', 'what part is this?'. new_photo=True takes a fresh photo now (takes a
    few seconds); False uses the latest photo. Say the answer in one sentence."""
    try:
        job = jobs.open_job(device())
        row = await photos.snap_and_wait(device(), f"check: {question}"[:96]) if new_photo else photos.latest(job["id"])
        if row is None:
            return "No photo yet. Call look_at_photo with new_photo true."
        answer = await vision.ask(row["path"], LOOK_PROMPT.format(q=question))
    except jobs.NoOpenJob as e:
        return str(e)
    except TimeoutError:
        return "The camera did not send a photo. Ask them to tap Snap or check the camera module."
    except vision.VisionError:
        return "Could not read the photo right now. Ask them to describe what they see."
    jobs.add_event(job["id"], "vision", f"{question} -> {answer}"[:300])
    return answer


@mcp.tool
async def find_part(description: str = "", use_latest_photo: bool = False) -> str:
    """Find replacement parts from the catalog by a spoken description and/or the latest job photo
    (the vision model reads the part type and printed ratings). Returns up to 5 candidates with prices."""
    try:
        result = await parts.find_part(device(), description, "latest" if use_latest_photo else "")
    except jobs.NoOpenJob as e:
        return str(e)
    except ValueError as e:
        return f"Invalid: {e}"
    seen = f"Photo looks like: {result['seen']}.\n" if result["seen"] else ""
    if not result["hits"]:
        return seen + "No matching parts in the catalog. Ask for the part type or rating."
    return seen + "\n".join(_fmt(p) for p in result["hits"])


@mcp.tool
@spoken
def quote_part(sku: str, qty: int = 1) -> str:
    """Quote a replacement part to the customer at the catalog price (never invent prices): shows it on screen
    for Approve/Reject, like request_approval."""
    ref, total = parts.quote_part(device(), sku, qty)
    return f"Quoted RM{total:.2f} as {ref}. Ask the customer to tap Approve or Reject, then check get_job_log."


@mcp.tool
@spoken
def show_job_link() -> str:
    """Show a QR code on the screen that opens this job on the technician's phone: live steps, captions,
    photos, parts, agreement signing and today's summary."""
    from . import phone, screen
    job = jobs.open_job(device())
    screen.set_view(device(), "qr", {"url": phone.job_url(job), "caption": "Scan to open this job on your phone"})
    return "The QR code for the job page is on the screen. Tell them to scan it with their phone camera."


@mcp.tool
async def send_job_report() -> str:
    """Send the service report (PDF, summary and photos) for this job to the supervisor on Telegram.
    Use when the technician asks to send or submit the report, or after the agreement is signed."""
    from . import report
    try:
        out = await report.send(device())
    except jobs.NoOpenJob as e:
        return str(e)
    except (report.ReportError, OSError, httpx.HTTPError) as e:
        return f"Could not send the report: {e}. Try again in a moment."
    return f"Service report {out['report_no']} with {out['photos']} photo(s) sent to the supervisor on Telegram."


@mcp.tool
def cancel_fall_alert() -> str:
    """Cancel a pending fall alert when the technician says they are OK."""
    return "Fall alert cancelled." if fall.cancel(device()) else "No fall alert pending."
