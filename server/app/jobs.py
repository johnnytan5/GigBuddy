import secrets
import json
import sqlite3
import threading
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from . import screen
from .db import get_db

# ponytail: one technician for the demo; map device_id -> technician when there is a fleet
TECHNICIAN = "Tan Hao Wen"
NO_JOB = "No open job. Ask for the customer's name and number of units first."
TZ = ZoneInfo("Asia/Kuala_Lumpur")
_approval_lock = threading.Lock()  # first tap wins even if two taps race


class NoOpenJob(Exception):
    pass


def now() -> datetime:
    return datetime.now(TZ)


@lru_cache
def sop() -> dict:
    return json.loads((Path(__file__).parent / "sops" / "coway_dispenser_repair.json").read_text())


def start_job(device_id: str, customer_name: str, units: int = 1, address: str = "", quote_rm: float = 0) -> int:
    db = get_db()
    db.execute("UPDATE jobs SET status='closed' WHERE device_id=? AND status='open'", (device_id,))
    cur = db.execute(
        "INSERT INTO jobs(device_id, customer_name, units, address, quote_rm, created_at, view_token)"
        " VALUES(?,?,?,?,?,?,?)",
        (device_id, customer_name.strip(), max(1, int(units)), address, float(quote_rm), now().isoformat(),
         secrets.token_urlsafe(12)),
    )
    screen.set_view(device_id, "idle", {})
    return cur.lastrowid


def open_job(device_id: str) -> sqlite3.Row:
    row = get_db().execute(
        "SELECT * FROM jobs WHERE device_id=? AND status='open' ORDER BY id DESC LIMIT 1", (device_id,)
    ).fetchone()
    if row is None:
        raise NoOpenJob(_no_job_message(device_id))
    return row


def _no_job_message(device_id: str) -> str:
    """After signing, tools must not make the agent start a duplicate job for the same customer."""
    last = get_db().execute(
        "SELECT j.* FROM jobs j JOIN agreements a ON a.job_id=j.id AND a.signed_at IS NOT NULL "
        "WHERE j.device_id=? ORDER BY j.id DESC LIMIT 1", (device_id,)).fetchone()
    if last is None or (now() - datetime.fromisoformat(last["created_at"])).total_seconds() > 3 * 3600:
        return NO_JOB
    return (f"Job #{last['id']} for {last['customer_name']} is finished: the agreement is signed. Do NOT start a "
            "new job or ask for consent again unless they name a different customer. To send its report, call "
            "send_job_report.")


def add_event(job_id: int, kind: str, text: str, ref: str | None = None) -> int:
    cur = get_db().execute(
        "INSERT INTO events(job_id, ts, kind, text, ref) VALUES(?,?,?,?,?)",
        (job_id, now().isoformat(), kind, text, ref),
    )
    return cur.lastrowid


def record_consent(device_id: str, granted: bool) -> None:
    job = open_job(device_id)
    get_db().execute("UPDATE jobs SET consent=? WHERE id=?", (1 if granted else 0, job["id"]))
    add_event(job["id"], "consent", "recording consent given" if granted else "recording consent refused")


def next_step(device_id: str, step_number: int = 0) -> dict | None:
    """Show the next SOP step in order, or jump to step_number (1-based) when earlier steps were done freely."""
    job = open_job(device_id)
    steps = sop()["steps"]
    index = step_number - 1 if 1 <= step_number <= len(steps) else job["step_index"]
    if index >= len(steps):
        return None
    step = {"n": index + 1, "total": len(steps), "title": steps[index]["title"], "detail": steps[index]["detail"]}
    get_db().execute("UPDATE jobs SET step_index=? WHERE id=?", (index + 1, job["id"]))
    add_event(job["id"], "step", f"step {step['n']}: {step['title']}")
    screen.set_view(device_id, "step", step)
    return step


def current_checkpoint(device_id: str) -> str | None:
    job = open_job(device_id)
    index = job["step_index"] - 1
    steps = sop()["steps"]
    return steps[index]["checkpoint"] if 0 <= index < len(steps) else None


def add_finding(device_id: str, text: str, step_number: int = 0) -> None:
    """Log a finding; step_number marks that SOP step as covered (free-form work) without changing the screen."""
    job = open_job(device_id)
    add_event(job["id"], "finding", text.strip())
    steps = sop()["steps"]
    done = {e["text"].split(":")[0] for e in events(job["id"]) if e["kind"] == "step"}
    if 1 <= step_number <= len(steps) and f"step {step_number}" not in done:
        add_event(job["id"], "step", f"step {step_number}: {steps[step_number - 1]['title']}")


def events(job_id: int) -> list[sqlite3.Row]:
    return get_db().execute("SELECT * FROM events WHERE job_id=? ORDER BY id", (job_id,)).fetchall()


def job_log(device_id: str) -> list[str]:
    job = open_job(device_id)
    return [f"{datetime.fromisoformat(e['ts']).strftime('%H:%M')} {e['kind']}: {e['text']}" for e in events(job["id"])]


def request_approval(device_id: str, item: str, price_rm: float) -> str:
    job = open_job(device_id)
    event_id = add_event(job["id"], "approval_req", f"{item} RM{float(price_rm):.2f} (waiting for customer)")
    ref = f"ap_{event_id}"
    get_db().execute("UPDATE events SET ref=? WHERE id=?", (ref, event_id))
    screen.set_view(device_id, "approval", {"id": ref, "item": item, "price_rm": round(float(price_rm), 2)})
    return ref


def resolve_approval(device_id: str, ref: str, approved: bool) -> bool:
    with _approval_lock:
        return _resolve(device_id, ref, approved)


def _resolve(device_id: str, ref: str, approved: bool) -> bool:
    job = open_job(device_id)
    db = get_db()
    req = db.execute("SELECT * FROM events WHERE job_id=? AND kind='approval_req' AND ref=?", (job["id"], ref)).fetchone()
    if req is None or db.execute("SELECT 1 FROM events WHERE kind='approval' AND ref=?", (ref,)).fetchone():
        return False
    item = req["text"].replace(" (waiting for customer)", "")
    add_event(job["id"], "approval", f"{'approved' if approved else 'rejected'}: {item}", ref)
    screen.set_view(device_id, "idle", {})
    return True


def close_job(job_id: int) -> None:
    get_db().execute("UPDATE jobs SET status='closed' WHERE id=?", (job_id,))
