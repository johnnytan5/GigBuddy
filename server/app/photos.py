import asyncio
import secrets
from pathlib import Path

from . import jobs, screen
from .config import get_settings
from .db import get_db

KINDS = ("before", "after", "old_part", "new_part", "damage", "reading")
LABELS = {"before": "BEFORE", "after": "AFTER", "old_part": "OLD PART", "new_part": "NEW PART",
          "damage": "DAMAGE", "reading": "READING", "step": "SOP STEP"}
MAX_BYTES = 2 * 1024 * 1024


class AlreadyUploaded(Exception):
    pass


def photo_dir() -> Path:
    path = Path(get_settings().data_dir) / "photos"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _new(job, kind: str, note: str) -> str:
    db = get_db()
    cur = db.execute(
        "INSERT INTO photos(job_id, kind, note, step_n, token, ts) VALUES(?,?,?,?,?,?)",
        (job["id"], kind, note.strip()[:96], job["step_index"], secrets.token_urlsafe(12), jobs.now().isoformat()),
    )
    ref = f"ph_{cur.lastrowid}"
    db.execute("UPDATE photos SET ref=? WHERE id=?", (ref, cur.lastrowid))
    return ref


def _step_note(job) -> str:
    steps = jobs.sop()["steps"]
    i = job["step_index"] - 1
    return f"step {i + 1}: {steps[i]['title']}" if 0 <= i < len(steps) else "no SOP step yet"


def _pending(job_id: int):
    return get_db().execute(
        "SELECT * FROM photos WHERE job_id=? AND path IS NULL ORDER BY id DESC LIMIT 1", (job_id,)).fetchone()


def _show(device_id: str, row, capture: bool) -> None:
    screen.set_view(device_id, "photo", {"id": row["ref"], "kind": row["kind"], "note": row["note"], "capture": capture})


def request_photo(device_id: str, kind: str, note: str = "") -> str:
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}")
    job = jobs.open_job(device_id)
    ref = _new(job, kind, note)
    _show(device_id, get_db().execute("SELECT * FROM photos WHERE ref=?", (ref,)).fetchone(), False)
    return ref


def take_photo(device_id: str) -> str:
    """Shoot the pending request now; with none pending, shoot a photo labelled by the current SOP step."""
    job = jobs.open_job(device_id)
    row = _pending(job["id"])
    if row is None:
        ref = _new(job, "step", _step_note(job))
        row = get_db().execute("SELECT * FROM photos WHERE ref=?", (ref,)).fetchone()
    _show(device_id, row, True)
    return row["ref"]


def save_upload(device_id: str, jpeg: bytes, ref: str | None, clear_screen: bool = True) -> str:
    if len(jpeg) > MAX_BYTES or not jpeg.startswith(b"\xff\xd8"):
        raise ValueError("expected a JPEG of at most 2 MB")
    job = jobs.open_job(device_id)
    db = get_db()
    if ref:
        row = db.execute("SELECT * FROM photos WHERE ref=? AND job_id=?", (ref, job["id"])).fetchone()
        if row is None:
            raise ValueError("unknown photo ref")
        if row["path"]:
            raise AlreadyUploaded(ref)
    else:
        ref = _new(job, "step", _step_note(job))
        row = db.execute("SELECT * FROM photos WHERE ref=?", (ref,)).fetchone()
    path = photo_dir() / f"{row['token']}.jpg"
    path.write_bytes(jpeg)
    db.execute("UPDATE photos SET path=?, ts=? WHERE id=?", (str(path), jobs.now().isoformat(), row["id"]))
    jobs.add_event(job["id"], "photo", f"{row['kind']}: {row['note']}".rstrip(": "), ref)
    if clear_screen:
        screen.set_view(device_id, "idle", {})
    return ref


def save_phone(device_id: str, jpeg: bytes, kind: str, note: str = "") -> str:
    """Photo taken on the technician's phone. Fills Buddy's pending request of the same kind, else adds a new one."""
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}")
    job = jobs.open_job(device_id)
    pending = _pending(job["id"])
    if pending is not None and pending["kind"] == kind:
        return save_upload(device_id, jpeg, pending["ref"])
    return save_upload(device_id, jpeg, _new(job, kind, note or "from phone"), clear_screen=False)


def for_job(job_id: int) -> list:
    return get_db().execute(
        "SELECT * FROM photos WHERE job_id=? AND path IS NOT NULL ORDER BY id", (job_id,)).fetchall()


SNAP_WAIT_S = 12


async def snap_and_wait(device_id: str, note: str, timeout_s: float = SNAP_WAIT_S):
    """Ask the device to shoot now (fills a pending request, else a new step photo) and wait for the upload."""
    job = jobs.open_job(device_id)
    db = get_db()
    row = _pending(job["id"])
    if row is None:
        row = db.execute("SELECT * FROM photos WHERE ref=?", (_new(job, "step", note),)).fetchone()
    _show(device_id, row, True)
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout_s
    while loop.time() < deadline:
        await asyncio.sleep(0.3)
        done = db.execute("SELECT * FROM photos WHERE id=? AND path IS NOT NULL", (row["id"],)).fetchone()
        if done is not None:
            return done
    raise TimeoutError(f"no photo from the device within {timeout_s:g} s")


def latest(job_id: int):
    return get_db().execute(
        "SELECT * FROM photos WHERE job_id=? AND path IS NOT NULL ORDER BY id DESC LIMIT 1", (job_id,)).fetchone()
