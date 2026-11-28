import re

import pytest

from app import jobs, screen
from app.db import get_db

D = "mosaico-01"


def test_tools_without_job_raise():
    for call in (lambda: jobs.next_step(D), lambda: jobs.add_finding(D, "x"), lambda: jobs.job_log(D)):
        with pytest.raises(jobs.NoOpenJob):
            call()


def test_step_flow():
    jobs.start_job(D, "Encik Ali", 2)
    steps = [jobs.next_step(D) for _ in range(8)]
    assert [s["n"] for s in steps] == list(range(1, 9))
    assert all(s["total"] == 8 for s in steps)
    assert jobs.next_step(D) is None
    view = screen.get(D)
    assert view["view"] == "step" and view["data"]["n"] == 8


def test_start_closes_previous():
    jobs.start_job(D, "A")
    jobs.start_job(D, "B")
    rows = get_db().execute("SELECT customer_name FROM jobs WHERE device_id=? AND status='open'", (D,)).fetchall()
    assert [r["customer_name"] for r in rows] == ["B"]


def test_approval_first_tap_wins():
    jobs.start_job(D, "Encik Ali")
    ref = jobs.request_approval(D, "Board repair labour 1 can", 120)
    assert ref.startswith("ap_")
    assert screen.get(D)["view"] == "approval"
    assert jobs.resolve_approval(D, ref, True) is True
    assert jobs.resolve_approval(D, ref, False) is False
    log = "\n".join(jobs.job_log(D))
    assert log.count("approved") == 1 and "rejected" not in log
    assert screen.get(D)["view"] == "idle"


def test_resolve_unknown_ref():
    jobs.start_job(D, "Encik Ali")
    assert jobs.resolve_approval(D, "ap_999", True) is False


def test_log_format():
    jobs.start_job(D, "Encik Ali")
    jobs.add_finding(D, "status LED not lighting")
    assert any(re.match(r"^\d\d:\d\d finding: status LED not lighting$", l) for l in jobs.job_log(D))


def test_consent_recorded():
    jid = jobs.start_job(D, "Encik Ali")
    jobs.record_consent(D, True)
    assert get_db().execute("SELECT consent FROM jobs WHERE id=?", (jid,)).fetchone()["consent"] == 1


def test_next_step_can_jump_past_freely_done_steps():
    jobs.start_job(D, "A")
    step = jobs.next_step(D, 6)
    assert step["n"] == 6 and screen.get(D)["data"]["n"] == 6
    assert jobs.next_step(D)["n"] == 7  # continues in order from there
    assert jobs.next_step(D, 99)["n"] == 8  # out of range = next in order


def test_finding_can_mark_sop_step_covered_once():
    jobs.start_job(D, "A")
    before = screen.get(D)
    jobs.add_finding(D, "LED polarity fixed", 5)
    jobs.add_finding(D, "LED on now", 5)
    steps = [e["text"] for e in jobs.events(get_db().execute("SELECT id FROM jobs").fetchone()[0]) if e["kind"] == "step"]
    assert steps == ["step 5: Test the status LED circuit"] and screen.get(D) == before
