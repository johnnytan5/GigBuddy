import asyncio
import time

import pytest

from app import fall, jobs, screen

D = "mosaico-01"


@pytest.fixture
def sent(monkeypatch):
    messages = []

    async def fake_send(text):
        messages.append(text)

    monkeypatch.setattr(fall, "send_telegram", fake_send)
    monkeypatch.setattr(fall, "ALERT_DELAY_S", 0.1)
    return messages


async def test_alert_after_delay(sent):
    jobs.start_job(D, "Encik Ali")
    assert await fall.report_fall(D) is True
    assert screen.get(D)["view"] == "alert"
    await asyncio.sleep(0.25)
    assert len(sent) == 1 and "fall alert" in sent[0] and "Encik Ali" in sent[0]
    assert any("fall:" in l for l in jobs.job_log(D))


async def test_cancel_prevents_alert(sent):
    await fall.report_fall(D)
    assert fall.cancel(D) is True
    await asyncio.sleep(0.25)
    assert sent == [] and screen.get(D)["view"] == "idle"
    assert fall.cancel(D) is False


async def test_double_report_single_alert(sent):
    assert await fall.report_fall(D) is True
    assert await fall.report_fall(D) is False
    await asyncio.sleep(0.25)
    assert len(sent) == 1


async def test_no_job_still_alerts(sent):
    await fall.report_fall(D)
    await asyncio.sleep(0.25)
    assert len(sent) == 1 and "Job: none" in sent[0]


def test_fall_ok_action_cancels(sent, client, dev_headers):
    assert client.post(f"/device/{D}/fall", headers=dev_headers).status_code == 202
    assert client.post(f"/device/{D}/action", json={"action": "fall_ok", "ref": ""}, headers=dev_headers).status_code == 204
    time.sleep(0.25)
    assert sent == []


def test_fall_route_alerts(sent, client, dev_headers):
    assert client.post(f"/device/{D}/fall", headers=dev_headers).status_code == 202
    time.sleep(0.3)
    assert len(sent) == 1
