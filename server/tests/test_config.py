from app.config import get_settings


def fresh(monkeypatch, **env):
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()
    return get_settings()


def test_openrouter_provider(monkeypatch):
    s = fresh(monkeypatch, LLM_PROVIDER="openrouter", OPENROUTER_API_KEY="or-key", OPENROUTER_MODEL="openai/gpt-4o-mini")
    assert s.llm_url == "https://openrouter.ai/api/v1/chat/completions"
    assert (s.llm_api_key, s.llm_model, s.llm_reasoning_effort) == ("or-key", "openai/gpt-4o-mini", "")
    assert (s.vision_url, s.vision_api_key, s.vision_model) == (s.llm_url, "or-key", "openai/gpt-4o-mini")


def test_meta_provider(monkeypatch):
    s = fresh(monkeypatch, LLM_PROVIDER="meta", MUSE_API_KEY="meta-key")
    assert s.llm_url == "https://api.meta.ai/v1/chat/completions"
    assert (s.llm_api_key, s.llm_model, s.llm_reasoning_effort) == ("meta-key", "muse-ember-1.0", "low")
    assert s.vision_reasoning_effort == "low"


def test_vision_provider_can_differ(monkeypatch):
    s = fresh(monkeypatch, LLM_PROVIDER="openrouter", OPENROUTER_API_KEY="or-key",
              VISION_PROVIDER="meta", MUSE_API_KEY="meta-key", META_VISION_MODEL="muse-spark-1.3")
    assert s.llm_api_key == "or-key"
    assert (s.vision_url, s.vision_api_key, s.vision_model) == ("https://api.meta.ai/v1/chat/completions", "meta-key", "muse-spark-1.3")


def test_custom_provider_uses_llm_vars(monkeypatch):
    s = fresh(monkeypatch, LLM_PROVIDER="custom", LLM_URL="https://my.llm/v1/chat/completions", LLM_API_KEY="k", LLM_MODEL="qwen")
    assert (s.llm_url, s.llm_api_key, s.llm_model) == ("https://my.llm/v1/chat/completions", "k", "qwen")


def test_unknown_provider_fails_loudly(monkeypatch):
    import pytest
    with pytest.raises(ValueError):
        fresh(monkeypatch, LLM_PROVIDER="gemini")


def test_fallback_block(monkeypatch):
    s = fresh(monkeypatch, LLM_PROVIDER="meta", MUSE_API_KEY="m", LLM_FALLBACK_PROVIDER="openrouter", OPENROUTER_API_KEY="or")
    assert s.llm_fallback == {"url": "https://openrouter.ai/api/v1/chat/completions", "api_key": "or",
                              "model": "openai/gpt-4o-mini", "reasoning_effort": ""}
    assert s.vision_fallback["api_key"] == "or"


def test_fallback_without_key_is_off(monkeypatch):
    s = fresh(monkeypatch, LLM_PROVIDER="meta", MUSE_API_KEY="m", LLM_FALLBACK_PROVIDER="openrouter")
    assert s.llm_fallback is None and s.vision_fallback is None
