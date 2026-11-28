import json
import secrets
from datetime import datetime
from pathlib import Path


from . import jobs, screen
from .config import get_settings
from .db import get_db

MAX_ITEMS, MAX_PRICE = 20, 100000


class EmptySignature(ValueError):
    pass


class AlreadySigned(Exception):
    def __init__(self, url: str):
        super().__init__(url)
        self.url = url


class NotFound(Exception):
    pass


def pdf_dir() -> Path:
    path = Path(get_settings().data_dir) / "pdf"
    path.mkdir(parents=True, exist_ok=True)
    return path


def public_url(token: str) -> str:
    return f"{get_settings().public_base_url}/a/{token}.pdf"


def _clean_items(items: list) -> list[dict]:
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_ITEMS:
        raise ValueError(f"need 1 to {MAX_ITEMS} items")
    clean = []
    for item in items:
        desc = str(item.get("desc", "")).strip() if isinstance(item, dict) else ""
        price = item.get("price_rm") if isinstance(item, dict) else None
        if not desc:
            raise ValueError("every item needs a desc")
        if not isinstance(price, (int, float)) or isinstance(price, bool) or not 0 <= price <= MAX_PRICE:
            raise ValueError(f"price_rm must be 0 to {MAX_PRICE}")
        clean.append({"desc": desc[:96], "price_rm": round(float(price), 2)})
    return clean


def create_agreement(device_id: str, items: list, notes: str = "") -> dict:
    job = jobs.open_job(device_id)
    clean = _clean_items(items)
    total = round(sum(i["price_rm"] for i in clean), 2)
    cur = get_db().execute(
        "INSERT INTO agreements(job_id, items_json, notes, total_rm, token) VALUES(?,?,?,?,?)",
        (job["id"], json.dumps(clean), notes, total, secrets.token_urlsafe(16)),
    )
    ag_id = f"ag_{cur.lastrowid}"
    jobs.add_event(job["id"], "agreement", f"{ag_id} drafted, total RM{total:.2f}", ag_id)
    lines = [f"{i['desc']} RM{i['price_rm']:.2f}" for i in clean]
    if len(lines) > 8:
        lines = lines[:7] + [f"+{len(clean) - 7} more"]
    screen.set_view(device_id, "agreement", {"id": ag_id, "lines": lines, "total_rm": total})
    return {"id": ag_id, "total_rm": total}


def _points(strokes) -> list[list[tuple[float, float]]]:
    out = []
    for stroke in strokes if isinstance(strokes, list) else []:
        pts = [(float(p[0]), float(p[1])) for p in stroke if isinstance(p, (list, tuple)) and len(p) == 2
               and all(isinstance(v, (int, float)) and 0 <= v <= 479 for v in p)]
        if pts:
            out.append(pts)
    return out


def sign(device_id: str, agreement_id: str, strokes) -> str:
    db = get_db()
    row_id = agreement_id.removeprefix("ag_")
    ag = db.execute(
        "SELECT a.*, j.device_id FROM agreements a JOIN jobs j ON j.id=a.job_id WHERE a.id=?",
        (int(row_id) if row_id.isdigit() else -1,),
    ).fetchone()
    if ag is None or ag["device_id"] != device_id:
        raise NotFound(agreement_id)
    if ag["signed_at"]:
        raise AlreadySigned(public_url(ag["token"]))
    pts = _points(strokes)
    if sum(len(s) for s in pts) < 2:
        raise EmptySignature("signature is empty")
    job = db.execute("SELECT * FROM jobs WHERE id=?", (ag["job_id"],)).fetchone()
    signed_at = jobs.now().isoformat()
    db.execute("UPDATE agreements SET strokes_json=?, signed_at=? WHERE id=?", (json.dumps(pts), signed_at, ag["id"]))
    jobs.add_event(job["id"], "signed", f"{agreement_id} signed by customer", agreement_id)
    ag = db.execute("SELECT * FROM agreements WHERE id=?", (ag["id"],)).fetchone()
    from .report import render  # one document: the customer's QR PDF is the same service report
    (pdf_dir() / f"{ag['token']}.pdf").write_bytes(render(job))
    jobs.close_job(job["id"])
    url = public_url(ag["token"])
    screen.set_view(device_id, "qr", {"url": url, "caption": "Scan for your service agreement"})
    return url


def safe(text) -> str:
    # ponytail: core Helvetica is latin-1 only; CJK/Tamil print as '?', embed a Noto TTF if customers need them
    return str(text).encode("latin-1", "replace").decode("latin-1")


def _hhmm(iso: str) -> str:
    return datetime.fromisoformat(iso).strftime("%H:%M")
