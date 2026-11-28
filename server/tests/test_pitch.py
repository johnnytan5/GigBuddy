from app.config import get_settings


def test_pitch_404_until_uploaded(client):
    assert client.get("/pitch").status_code == 404


def test_pitch_serves_deck(client):
    from pathlib import Path
    (Path(get_settings().data_dir) / "pitch.html").write_text("<!doctype html><title>deck</title>")
    r = client.get("/pitch")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"] and "deck" in r.text
