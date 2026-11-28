"""Rebuild demo/public/ (the Next.js demo site): sample-service-report.pdf and report-N.jpg from the current report template.

Same story the /demo page plays. Throwaway DB, nothing touches the real server data.
    cd server && .venv/bin/python scripts/make_demo_assets.py   (needs ImageMagick for the page images)
"""
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

tmp = tempfile.mkdtemp()
os.environ.update(DB_PATH=f"{tmp}/demo.db", DATA_DIR=tmp, DEVICE_KEY="x", MCP_TOKEN="x",
                  PUBLIC_BASE_URL="https://gigbuddy.saveds.page", TELEGRAM_BOT_TOKEN="", TELEGRAM_CHAT_ID="")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import agreement, config, jobs, photos, report  # noqa: E402
from app.db import get_db  # noqa: E402

config.load_dotenv = lambda *a, **k: None
config.get_settings.cache_clear()
OUT = Path(__file__).resolve().parents[2] / "demo" / "public"
clock = [datetime(2026, 11, 28, 10, 2, tzinfo=timezone(timedelta(hours=8)))]


def tick(minutes: float = 0.25):
    clock[0] += timedelta(minutes=minutes)
    return clock[0]


jobs.now = tick
D = "demo-01"
jpg = lambda k: (OUT / f"photo-{k}.jpg").read_bytes()
job_id = jobs.start_job(D, "Puan Siti Aminah", 1, "No. 8, Jalan USJ 9/5, Subang Jaya")
jobs.record_consent(D, True)
photos.save_upload(D, jpg("before"), photos.request_photo(D, "before", "control board, status LED dark"))
jobs.add_finding(D, "Status LED dark on power-on", 2)
jobs.add_finding(D, "LED long leg on ground rail, polarity reversed", 5)
photos.save_upload(D, jpg("damage"), photos.request_photo(D, "damage", "LED reversed, no resistor"))
jobs.add_finding(D, "220 ohm current-limiting resistor missing", 5)
ref = jobs.request_approval(D, "Resistor 220 ohm 1/4 W", 0.10)
jobs.resolve_approval(D, ref, True)
jobs.add_finding(D, "Resistor fitted, status LED on", 7)
photos.save_upload(D, jpg("after"), photos.request_photo(D, "after", "status LED lit"))
jobs.add_finding(D, "Valve servo opens and closes fully", 6)
jobs.add_finding(D, "Power-on test passed", 8)
ag = agreement.create_agreement(D, [{"desc": "Diagnosis and inspection fee", "price_rm": 50},
                                    {"desc": "Resistor 220 ohm 1/4 W", "price_rm": 0.10}],
                                "LED polarity corrected, missing resistor fitted")
agreement.sign(D, ag["id"], [[[60, 60], [140, 20], [220, 80], [300, 30], [380, 70]], [[80, 110], [360, 100]]])
job = get_db().execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
pdf = OUT / "sample-service-report.pdf"
pdf.write_bytes(report.render(job))
for old in OUT.glob("report-*.jpg"):
    old.unlink()
subprocess.run(["magick", "-density", "100", str(pdf), "-background", "white", "-alpha", "remove",
                "-quality", "82", str(OUT / "report-%d.jpg")], check=True)
print("total", ag["total_rm"], sorted(p.name for p in OUT.iterdir()))
