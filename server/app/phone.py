"""Technician's phone page: /m/{view_token}. The unguessable per-job token is the only credential."""
import json
import secrets
import time
from datetime import datetime
from pathlib import Path

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, Response
from pydantic import BaseModel

from . import agreement, convoai, jobs, parts, photos, screen
from .config import get_settings
from .db import get_db

router = APIRouter(prefix="/m")
PAGE = (Path(__file__).parent / "phone.html").read_text()
SCREEN_LABEL = {"idle": "Buddy", "step": "SOP step", "approval": "Approval", "agreement": "Agreement to sign",
                "qr": "Agreement QR", "photo": "Photo request", "alert": "Fall alert"}
_captions: dict[str, tuple[float, list]] = {}  # device -> (fetched_at, contents)
CAPTION_TTL_S = 2.5


def job_url(job) -> str:
    return f"{get_settings().public_base_url}/m/{view_token(job)}"


def view_token(job) -> str:
    if job["view_token"]:
        return job["view_token"]
    token = secrets.token_urlsafe(12)
    get_db().execute("UPDATE jobs SET view_token=? WHERE id=?", (token, job["id"]))
    return token


def _job(token: str):
    row = get_db().execute("SELECT * FROM jobs WHERE view_token=?", (token,)).fetchone() if len(token) >= 12 else None
    if row is None:
        raise HTTPException(status_code=404)
    return row


def _minutes(job) -> int:
    last = get_db().execute("SELECT MAX(ts) t FROM events WHERE job_id=?", (job["id"],)).fetchone()["t"]
    end = jobs.now() if job["status"] == "open" or not last else datetime.fromisoformat(last)
    return max(0, round((end - datetime.fromisoformat(job["created_at"])).total_seconds() / 60))


def _my_day(job) -> dict:
    db = get_db()
    today = jobs.now().date().isoformat()
    rows = db.execute(
        "SELECT j.*, (SELECT SUM(total_rm) FROM agreements a WHERE a.job_id=j.id AND a.signed_at IS NOT NULL) billed"
        " FROM jobs j WHERE device_id=? AND substr(created_at,1,10)=? ORDER BY id", (job["device_id"], today)).fetchall()
    items = [{"customer": r["customer_name"], "status": "signed" if r["billed"] else r["status"],
              "billed_rm": r["billed"] or 0, "minutes": _minutes(r), "current": r["id"] == job["id"]} for r in rows]
    done = [i for i in items if i["status"] == "signed"]
    return {"jobs": items, "count": len(items), "done": len(done), "billed_rm": sum(i["billed_rm"] for i in items),
            "avg_minutes": round(sum(i["minutes"] for i in done) / len(done)) if done else None}


async def _live_captions(job) -> list[dict] | None:
    """ConvoAI history while a session runs, only with recording consent. None = no live session."""
    session = convoai.ACTIVE.get(job["device_id"])
    if not session or job["status"] != "open" or job["consent"] != 1:
        return None
    cached = _captions.get(job["device_id"])
    if cached and time.monotonic() - cached[0] < CAPTION_TTL_S:
        return cached[1]
    try:
        contents = await convoai.history(get_settings(), session["agent_id"], session["channel"])
    except (convoai.ConvoAIError, httpx.HTTPError):
        contents = cached[1] if cached else []
    _captions[job["device_id"]] = (time.monotonic(), contents)
    return contents


@router.get("/{token}", response_class=HTMLResponse)
def page(token: str):
    _job(token)
    return PAGE


@router.get("/{token}/state")
async def state(token: str):
    job = _job(token)
    db = get_db()
    steps = jobs.sop()["steps"]
    live = await _live_captions(job)
    if live is None:
        captions = [{"role": t["role"], "content": t["content"]} for t in
                    db.execute("SELECT * FROM transcripts WHERE job_id=? ORDER BY id", (job["id"],))]
    else:
        captions = [{"role": str(c.get("role", "")), "content": str(c.get("content", ""))} for c in live if c.get("content")]
    ag = db.execute("SELECT * FROM agreements WHERE job_id=? ORDER BY id DESC LIMIT 1", (job["id"],)).fetchone()
    pending = photos._pending(job["id"]) if job["status"] == "open" else None
    view = screen.get(job["device_id"]) if job["status"] == "open" else {"view": "idle", "data": {}}
    return {
        "job": {"id": job["id"], "customer": job["customer_name"], "technician": jobs.TECHNICIAN, "units": job["units"], "address": job["address"],
                "quote_rm": job["quote_rm"], "status": job["status"], "minutes": _minutes(job),
                "consent": {1: "given", 0: "refused"}.get(job["consent"], "not asked")},
        "screen": {"view": view["view"], "label": SCREEN_LABEL.get(view["view"], view["view"]),
                   "title": view["data"].get("title") or view["data"].get("item") or view["data"].get("note") or ""},
        "sop": {"title": jobs.sop()["title"], "current": job["step_index"],
                "steps": [{"n": i + 1, "title": s["title"], "detail": s["detail"]} for i, s in enumerate(steps)]},
        "events": [{"time": e["ts"][11:16], "kind": e["kind"], "text": e["text"]} for e in jobs.events(job["id"])],
        "captions": {"live": live is not None, "consent": job["consent"] == 1, "lines": captions[-40:]},
        "photos": [{"kind": p["kind"], "label": photos.LABELS.get(p["kind"], p["kind"]), "note": p["note"],
                    "time": p["ts"][11:16], "src": f"/m/{token}/photos/{p['token']}.jpg"} for p in photos.for_job(job["id"])],
        "photo_request": {"kind": pending["kind"], "label": photos.LABELS.get(pending["kind"], pending["kind"]),
                          "note": pending["note"]} if pending is not None and pending["kind"] in photos.KINDS else None,
        "agreement": None if ag is None else {
            "id": f"ag_{ag['id']}", "items": json.loads(ag["items_json"]), "total_rm": ag["total_rm"],
            "signed": bool(ag["signed_at"]), "pdf": agreement.public_url(ag["token"]) if ag["signed_at"] else None},
        "day": _my_day(job),
    }


@router.get("/{token}/photos/{photo_token}.jpg")
def photo(token: str, photo_token: str):
    job = _job(token)
    row = get_db().execute("SELECT path FROM photos WHERE job_id=? AND token=? AND path IS NOT NULL",
                           (job["id"], photo_token)).fetchone()
    if row is None:
        raise HTTPException(status_code=404)
    return FileResponse(row["path"], media_type="image/jpeg")


@router.get("/{token}/report.pdf")
def report_pdf(token: str):
    from . import report
    job = _job(token)
    return Response(report.render(job), media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{report.report_no(job)}.pdf"'})


@router.get("/{token}/parts")
def parts_search(token: str, q: str = ""):
    _job(token)
    return parts.search(q, limit=8) if q.strip() else parts.list_parts(limit=30)


def _open(token: str):
    job = _job(token)
    if job["status"] != "open":
        raise HTTPException(status_code=409, detail="This job is closed.")
    return job


@router.post("/{token}/photo")
async def upload_photo(token: str, request: Request, kind: str, note: str = ""):
    job = _open(token)
    body = await request.body()
    try:
        photos.save_phone(job["device_id"], body, kind, note)
    except (ValueError, photos.AlreadyUploaded) as e:
        raise HTTPException(status_code=400, detail=str(e))
    except jobs.NoOpenJob:
        raise HTTPException(status_code=409, detail="This job is closed.")
    return {"ok": True}


class Signature(BaseModel):
    strokes: list = []


@router.post("/{token}/sign")
def sign(token: str, body: Signature):
    job = _open(token)
    ag = get_db().execute("SELECT id FROM agreements WHERE job_id=? AND signed_at IS NULL ORDER BY id DESC LIMIT 1",
                          (job["id"],)).fetchone()
    if ag is None:
        raise HTTPException(status_code=409, detail="No agreement waiting for a signature.")
    try:
        return {"url": agreement.sign(job["device_id"], f"ag_{ag['id']}", body.strokes)}
    except agreement.EmptySignature as e:
        raise HTTPException(status_code=400, detail=str(e))
    except agreement.AlreadySigned as e:
        return {"url": e.url}
