import json
import secrets
from datetime import datetime
from pathlib import Path

from fpdf import FPDF

from . import jobs, photos, screen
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
    (pdf_dir() / f"{ag['token']}.pdf").write_bytes(render_pdf(job, jobs.events(job["id"]), ag, pts))
    jobs.close_job(job["id"])
    url = public_url(ag["token"])
    screen.set_view(device_id, "qr", {"url": url, "caption": "Scan for your service agreement"})
    return url


def safe(text) -> str:
    # ponytail: core Helvetica is latin-1 only; CJK/Tamil print as '?', embed a Noto TTF if customers need them
    return str(text).encode("latin-1", "replace").decode("latin-1")


def _hhmm(iso: str) -> str:
    return datetime.fromisoformat(iso).strftime("%H:%M")


PHOTO_ORDER = ("before", "after", "old_part", "new_part", "damage", "reading", "step")


def _photo_section(pdf: FPDF, rows) -> None:
    rows = sorted(rows, key=lambda r: (PHOTO_ORDER.index(r["kind"]) if r["kind"] in PHOTO_ORDER else 99, r["id"]))
    if not rows:
        return
    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "Photos", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    w, h, gap = 58, 44, 4  # three per row
    for i, r in enumerate(rows):
        if i % 3 == 0:
            if pdf.get_y() + h + 12 > pdf.page_break_trigger:
                pdf.add_page()
            y = pdf.get_y()
        x = pdf.l_margin + (i % 3) * (w + gap)
        try:
            pdf.image(r["path"], x=x, y=y, w=w, h=h, keep_aspect_ratio=True)
        except Exception:  # a corrupt upload must not break the agreement
            pdf.rect(x, y, w, h)
        pdf.set_xy(x, y + h + 1)
        label = f"{photos.LABELS.get(r['kind'], r['kind'])} {_hhmm(r['ts'])}: {r['note']}"
        pdf.multi_cell(w, 4, safe(label)[:90])
        if i % 3 == 2 or i == len(rows) - 1:
            pdf.set_xy(pdf.l_margin, y + h + 10)


def render_pdf(job, events, ag, strokes) -> bytes:
    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(True, 15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 10, "Service Agreement", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    created = datetime.fromisoformat(job["created_at"])
    consent = next((e for e in events if e["kind"] == "consent"), None)
    for line in (
        f"Agreement: ag_{ag['id']}    Date: {created:%d %b %Y}",
        f"Customer: {job['customer_name']}",
        f"Technician: {jobs.TECHNICIAN}",
        f"Address: {job['address'] or '-'}",
        f"Units: {job['units']}    Quoted: RM{job['quote_rm']:.2f}",
        f"Recording consent: {consent['text'] + ' at ' + _hhmm(consent['ts']) if consent else 'not asked'}",
    ):
        pdf.cell(0, 7, safe(line), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(140, 8, "Item", border=1)
    pdf.cell(40, 8, "Price (RM)", border=1, align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    for item in json.loads(ag["items_json"]):
        pdf.cell(140, 8, safe(item["desc"]), border=1)
        pdf.cell(40, 8, f"{item['price_rm']:.2f}", border=1, align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(140, 8, "Total", border=1)
    pdf.cell(40, 8, f"{ag['total_rm']:.2f}", border=1, align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    approvals = [e for e in events if e["kind"] == "approval"]
    if approvals:
        pdf.ln(3)
        for e in approvals:
            pdf.cell(0, 6, safe(f"{_hhmm(e['ts'])} extra work {e['text']}"), new_x="LMARGIN", new_y="NEXT")
    if ag["notes"]:
        pdf.ln(2)
        pdf.multi_cell(0, 6, safe(f"Notes: {ag['notes']}"))
    _photo_section(pdf, photos.for_job(job["id"]))
    pdf.ln(6)
    pdf.cell(0, 6, safe(f"Customer signature ({_hhmm(ag['signed_at'])}):"), new_x="LMARGIN", new_y="NEXT")
    x0, y0, box = pdf.get_x(), pdf.get_y(), 60
    pdf.rect(x0, y0, box, box)
    scale = box / 480
    for stroke in strokes:
        for (ax, ay), (bx, by) in zip(stroke, stroke[1:]):
            pdf.line(x0 + ax * scale, y0 + ay * scale, x0 + bx * scale, y0 + by * scale)
    return bytes(pdf.output())
