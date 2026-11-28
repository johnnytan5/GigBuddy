import html
import secrets

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, HTMLResponse

from . import agreement, jobs, photos
from .config import get_settings
from .db import get_db

router = APIRouter()


def _check_key(key: str) -> None:
    expected = get_settings().device_key
    if not expected or not secrets.compare_digest(key, expected):
        raise HTTPException(status_code=401, detail="bad key")


@router.get("/a/{token}.pdf")
def agreement_pdf(token: str):
    path = agreement.pdf_dir() / f"{token}.pdf"
    if not token.replace("-", "").replace("_", "").isalnum() or not path.is_file():
        raise HTTPException(status_code=404)
    return FileResponse(path, media_type="application/pdf")


STYLE = """<style>body{font:15px system-ui;margin:2rem auto;max-width:900px;padding:0 1rem;color:#222}
table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #ddd;padding:.45rem;text-align:left}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:12px}
figure{margin:0}img{width:100%;border-radius:8px}figcaption{font-size:13px}.open{color:#0a7}.closed{color:#888}h1{font-size:1.4rem}a{color:#0969da}</style>"""


def _page(title: str, body: str, refresh: bool = True) -> HTMLResponse:
    meta = '<meta http-equiv="refresh" content="5">' if refresh else ""
    return HTMLResponse(f"<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'>"
                        f"{meta}<title>{html.escape(title)}</title>{STYLE}{body}")


@router.get("/jobs")
def jobs_list(key: str = ""):
    _check_key(key)
    rows = get_db().execute(
        "SELECT j.*, a.total_rm, a.token, a.signed_at FROM jobs j LEFT JOIN agreements a ON a.id ="
        " (SELECT MAX(id) FROM agreements WHERE job_id=j.id) ORDER BY j.id DESC LIMIT 200"
    ).fetchall()
    k = html.escape(key)
    def pdf_link(r) -> str:
        return f"<a href='/a/{r['token']}.pdf'>PDF</a>" if r["signed_at"] else "-"

    trs = "".join(
        f"<tr><td><a href='/jobs/{r['id']}?key={k}'>#{r['id']}</a></td><td>{html.escape(r['customer_name'])}</td>"
        f"<td>{r['created_at'][:16].replace('T', ' ')}</td><td class={r['status']}>{r['status']}</td>"
        f"<td>{'RM%.2f' % r['total_rm'] if r['total_rm'] is not None else '-'}</td>"
        f"<td>{pdf_link(r)}</td></tr>"
        for r in rows
    )
    return _page("GigBuddy jobs", "<h1>GigBuddy jobs</h1><table><tr><th>Job</th><th>Customer</th><th>Started</th>"
                 f"<th>Status</th><th>Total</th><th>Agreement</th></tr>{trs}</table>")


@router.get("/jobs/{job_id}")
def job_detail(job_id: int, key: str = ""):
    _check_key(key)
    db = get_db()
    job = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if job is None:
        raise HTTPException(status_code=404)
    events = "".join(
        f"<tr><td>{agreement._hhmm(e['ts'])}</td><td>{html.escape(e['kind'])}</td><td>{html.escape(e['text'])}</td></tr>"
        for e in jobs.events(job_id)
    )
    transcript = "".join(
        f"<p><b>{html.escape(t['role'])}:</b> {html.escape(t['content'])}</p>"
        for t in db.execute("SELECT * FROM transcripts WHERE job_id=? ORDER BY id", (job_id,))
    ) or "<p>No transcript (session still running, or no consent).</p>"
    pdfs = "".join(
        f"<li><a href='/a/{a['token']}.pdf'>ag_{a['id']}</a> RM{a['total_rm']:.2f}</li>"
        for a in db.execute("SELECT * FROM agreements WHERE job_id=? AND signed_at IS NOT NULL", (job_id,))
    ) or "<li>Not signed yet</li>"
    k = html.escape(key)
    grid = "".join(
        f"<figure><a href='/jobs/{job_id}/photos/{p['token']}.jpg?key={k}'><img src='/jobs/{job_id}/photos/{p['token']}.jpg?key={k}'></a>"
        f"<figcaption><b>{photos.LABELS.get(p['kind'], p['kind'])}</b> {agreement._hhmm(p['ts'])} {html.escape(p['note'])}</figcaption></figure>"
        for p in photos.for_job(job_id)
    ) or "<p>No photos.</p>"
    consent = {1: "given", 0: "refused"}.get(job["consent"], "not asked")
    from .phone import view_token
    body = (f"<p><a href='/jobs?key={html.escape(key)}'>All jobs</a> &middot; <a href='/m/{view_token(job)}'>Phone view</a></p><h1>Job #{job_id}: {html.escape(job['customer_name'])}</h1>"
            f"<p>{html.escape(job['address'] or '-')} &middot; {job['units']} unit(s) "
            + (f" &middot; quoted RM{job['quote_rm']:.2f}" if job['quote_rm'] else "")
            + f" &middot; <span class={job['status']}>{job['status']}</span> &middot; recording consent {consent}</p>"
            f"<h2>Agreement</h2><ul>{pdfs}</ul><h2>Photos</h2><div class=grid>{grid}</div><h2>Log</h2><table>{events}</table><h2>Transcript</h2>{transcript}")
    return _page(f"Job {job_id}", body)


@router.get("/jobs/{job_id}/photos/{token}.jpg")
def job_photo(job_id: int, token: str, key: str = ""):
    _check_key(key)
    row = get_db().execute("SELECT path FROM photos WHERE job_id=? AND token=? AND path IS NOT NULL",
                           (job_id, token)).fetchone()
    if row is None:
        raise HTTPException(status_code=404)
    return FileResponse(row["path"], media_type="image/jpeg")
