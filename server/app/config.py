import os
from dataclasses import dataclass, field, fields
from functools import lru_cache

from dotenv import load_dotenv

DEFAULTS = {
    "public_base_url": "http://localhost:8100",
    "device_key": "",
    "mcp_token": "",
    "agora_app_id": "",
    "agora_app_cert": "",
    "agora_customer_id": "",
    "agora_customer_secret": "",
    "llm_url": "https://openrouter.ai/api/v1/chat/completions",
    "llm_api_key": "",
    "llm_model": "openai/gpt-4o-mini",
    "vision_model": "openai/gpt-4o-mini",
    "asr_language": "en-US",
    "asr_vendor": "deepgram",  # deepgram (Agora managed) | assemblyai (BYOK) | ares
    "assemblyai_api_key": "",
    "tts_vendor": "",  # empty = Agora managed MiniMax; else BYOK vendor + TTS_PARAMS
    "tts_params": "{}",
    "tts_voice": "English_captivating_female1",
    "telegram_bot_token": "",
    "telegram_chat_id": "",
    "db_path": "./gigbuddy.db",
    "data_dir": ".",
    "port": "8100",
    "enable_string_uid": "true",  # device WHIP joins with ?stringuid=1001
    "llm_reasoning_effort": "",
    "vision_url": "",
    "vision_api_key": "",
    "vision_reasoning_effort": "",
}


@dataclass(frozen=True)
class Settings:
    public_base_url: str
    device_key: str
    mcp_token: str
    agora_app_id: str
    agora_app_cert: str
    agora_customer_id: str
    agora_customer_secret: str
    llm_url: str
    llm_api_key: str
    llm_model: str
    vision_model: str
    asr_language: str
    asr_vendor: str
    assemblyai_api_key: str
    tts_vendor: str
    tts_params: str
    tts_voice: str
    telegram_bot_token: str
    telegram_chat_id: str
    db_path: str
    data_dir: str
    port: str
    enable_string_uid: str
    llm_reasoning_effort: str
    vision_url: str  # empty = same as llm_url
    vision_api_key: str  # empty = same as llm_api_key
    vision_reasoning_effort: str
    # {"url","api_key","model","reasoning_effort"} used when the primary provider fails; None = no fallback
    llm_fallback: dict | None = field(default=None)
    vision_fallback: dict | None = field(default=None)


PROVIDER_DEFAULTS = {
    # name: (URL env, default URL, key env, model env, default model, effort env, default effort, vision model env)
    "openrouter": ("OPENROUTER_URL", "https://openrouter.ai/api/v1/chat/completions", "OPENROUTER_API_KEY",
                   "OPENROUTER_MODEL", "openai/gpt-4o-mini", "OPENROUTER_REASONING_EFFORT", "",
                   "OPENROUTER_VISION_MODEL"),
    "meta": ("META_URL", "https://api.meta.ai/v1/chat/completions", "MUSE_API_KEY",
             "META_MODEL", "muse-ember-1.0", "META_REASONING_EFFORT", "low", "META_VISION_MODEL"),
}


def _provider(name: str, values: dict, vision: bool) -> dict:
    """url/key/model/effort for one provider block. 'custom' = the plain LLM_* / VISION_* variables."""
    env = os.environ.get
    if name == "custom":
        if not vision:
            return {k: values[f"llm_{k}"] for k in ("url", "api_key", "model", "reasoning_effort")}
        return {"url": values["vision_url"] or values["llm_url"],
                "api_key": values["vision_api_key"] or values["llm_api_key"],
                "model": values["vision_model"],
                "reasoning_effort": values["vision_reasoning_effort"]}
    if name not in PROVIDER_DEFAULTS:
        raise ValueError(f"unknown provider {name!r}: use openrouter, meta or custom")
    url_env, url, key_env, model_env, model, effort_env, effort, vision_env = PROVIDER_DEFAULTS[name]
    chat_model = env(model_env) or model
    return {"url": env(url_env) or url, "api_key": env(key_env, ""),
            "model": (env(vision_env) or chat_model) if vision else chat_model,
            "reasoning_effort": env(effort_env, effort)}


@lru_cache
def get_settings() -> Settings:
    load_dotenv()
    values = {f.name: os.environ.get(f.name.upper(), DEFAULTS[f.name]) for f in fields(Settings) if f.name in DEFAULTS}
    values["public_base_url"] = values["public_base_url"].rstrip("/")
    llm_provider = os.environ.get("LLM_PROVIDER", "custom").strip().lower() or "custom"
    vision_provider = os.environ.get("VISION_PROVIDER", "").strip().lower() or llm_provider
    llm = _provider(llm_provider, values, vision=False)
    vis = _provider(vision_provider, values, vision=True)
    values.update({f"llm_{k}": v for k, v in llm.items()})
    values.update({f"vision_{k}": v for k, v in vis.items()})
    fallback = os.environ.get("LLM_FALLBACK_PROVIDER", "").strip().lower()
    if fallback:
        fb_llm, fb_vis = _provider(fallback, values, vision=False), _provider(fallback, values, vision=True)
        values["llm_fallback"] = fb_llm if fb_llm["api_key"] else None
        values["vision_fallback"] = fb_vis if fb_vis["api_key"] else None
    return Settings(**values)
