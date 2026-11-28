import asyncio
import logging

import httpx

from . import convoai, jobs, screen
from .config import get_settings

log = logging.getLogger("gigbuddy.fall")

ALERT_DELAY_S = 15
_pending: dict[str, asyncio.Task] = {}


async def send_telegram(text: str) -> None:
    s = get_settings()
    if not (s.telegram_bot_token and s.telegram_chat_id):
        log.warning("Telegram not configured; alert not sent: %s", text)
        return
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.post(f"https://api.telegram.org/bot{s.telegram_bot_token}/sendMessage",
                              json={"chat_id": s.telegram_chat_id, "text": text})
    if r.status_code >= 300:
        log.error("Telegram send failed: %s %s", r.status_code, r.text[:200])


def _job_or_none(device_id: str):
    try:
        return jobs.open_job(device_id)
    except jobs.NoOpenJob:
        return None


async def _escalate(device_id: str) -> None:
    await asyncio.sleep(ALERT_DELAY_S)
    _pending.pop(device_id, None)
    job = _job_or_none(device_id)
    if job:
        jobs.add_event(job["id"], "fall", "no response, supervisor alerted")
    screen.set_view(device_id, "alert", {"text": "Supervisor alerted. Help is coming.", "seconds": 0})
    await send_telegram(
        f"⚠️ GigBuddy fall alert\nTechnician: {jobs.TECHNICIAN} (device {device_id})\nJob: {job['customer_name'] if job else 'none'}\n"
        f"Time: {jobs.now():%H:%M}\nNo response for {ALERT_DELAY_S:g} s."
    )


async def report_fall(device_id: str) -> bool:
    if device_id in _pending:
        return False
    job = _job_or_none(device_id)
    if job:
        jobs.add_event(job["id"], "fall", "possible fall detected")
    screen.set_view(device_id, "alert", {"text": "Are you OK? Tap if you are OK", "seconds": int(ALERT_DELAY_S)})
    _pending[device_id] = asyncio.create_task(_escalate(device_id))
    session = convoai.ACTIVE.get(device_id)
    if session:
        try:
            await convoai.speak(get_settings(), session["agent_id"], session["channel"], "I felt a fall. Are you OK?")
        except (convoai.ConvoAIError, httpx.HTTPError) as e:
            log.warning("speak failed: %s", e)
    return True


def cancel(device_id: str) -> bool:
    task = _pending.pop(device_id, None)
    if task is None:
        return False
    task.cancel()
    job = _job_or_none(device_id)
    if job:
        jobs.add_event(job["id"], "fall", "cancelled, technician OK")
    screen.set_view(device_id, "idle", {})
    return True
