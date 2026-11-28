"""Re-render a job's customer PDF (the QR link) and send its service report to Telegram.

    cd server && .venv/bin/python scripts/resend_report.py 12
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import agreement, report  # noqa: E402
from app.db import get_db  # noqa: E402

job = get_db().execute("SELECT * FROM jobs WHERE id=?", (int(sys.argv[1]),)).fetchone()
if job is None:
    sys.exit(f"no job {sys.argv[1]}")
for ag in get_db().execute("SELECT token FROM agreements WHERE job_id=? AND signed_at IS NOT NULL", (job["id"],)):
    (agreement.pdf_dir() / f"{ag['token']}.pdf").write_bytes(report.render(job))
    print("re-rendered", agreement.public_url(ag["token"]))
print(asyncio.run(report.send_job(job)))
