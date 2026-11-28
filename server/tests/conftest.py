import pytest
from fastapi.testclient import TestClient

ENV = {
    "DEVICE_KEY": "test-key",
    "MCP_TOKEN": "test-mcp",
    "PUBLIC_BASE_URL": "https://gb.example",
    "AGORA_APP_ID": "970ca35de60c44645bbae8a215061b33",
    "AGORA_APP_CERT": "0123456789abcdef0123456789abcdef",
    "AGORA_CUSTOMER_ID": "cid",
    "AGORA_CUSTOMER_SECRET": "csecret",
    "LLM_API_KEY": "sk-test",
    "TTS_VENDOR": "microsoft",
    "TTS_PARAMS": '{"key":"k","region":"southeastasia","voice_name":"en-US-AnaNeural"}',
}


@pytest.fixture(autouse=True)
def settings(monkeypatch, tmp_path):
    # never read the developer's real server/.env in tests
    import os
    from app import config as _config
    monkeypatch.setattr(_config, "load_dotenv", lambda *a, **k: None)
    for k in list(os.environ):
        if k.startswith(("LLM_", "VISION_", "OPENROUTER_", "META_", "MUSE_")):
            monkeypatch.delenv(k)
    for k, v in ENV.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    from app import config, db, screen
    screen.reset()
    from app import convoai
    convoai.ACTIVE.clear()
    convoai._probe_cache.clear()
    from app import fall
    fall._pending.clear()
    from app import parts
    parts._loaded = False
    config.get_settings.cache_clear()
    db.reset()
    yield config.get_settings()
    db.reset()


@pytest.fixture
def client():
    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture
def dev_headers():
    return {"X-Device-Key": "test-key"}
