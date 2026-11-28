import functools

from fastmcp import FastMCP
from fastmcp.server.dependencies import get_http_headers
from pydantic import BaseModel, Field

from typing import Literal

from . import agreement, fall, jobs, photos

DEFAULT_DEVICE = "mosaico-01"
mcp = FastMCP("gigbuddy")


class Item(BaseModel):
    desc: str = Field(description="What was done or supplied, e.g. 'Chemical wash 1.5HP'")
    price_rm: float = Field(description="Price in Malaysian ringgit")


def device() -> str:
    return get_http_headers().get("x-device-id") or DEFAULT_DEVICE


def spoken(fn):
    """Turn domain errors into short sentences the agent can say."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except jobs.NoOpenJob:
            return jobs.NO_JOB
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


@mcp.tool
@spoken
def get_next_step() -> str:
    """Advance to the next SOP step, show it on the screen, and return it to read aloud."""
    step = jobs.next_step(device())
    if step is None:
        return "All steps are done. Read back the items and call create_agreement."
    return f"Step {step['n']} of {step['total']}: {step['title']}. {step['detail']}"


@mcp.tool
@spoken
def add_finding(text: str) -> str:
    """Log a problem, reading or observation the technician reports."""
    jobs.add_finding(device(), text)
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
    """Create the service agreement from the job's line items and show it on screen for the customer to sign."""
    result = agreement.create_agreement(device(), [i.model_dump() for i in items], notes)
    return (f"Agreement {result['id']} is on screen, total RM{result['total_rm']:.2f}. "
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


@mcp.tool
def cancel_fall_alert() -> str:
    """Cancel a pending fall alert when the technician says they are OK."""
    return "Fall alert cancelled." if fall.cancel(device()) else "No fall alert pending."
