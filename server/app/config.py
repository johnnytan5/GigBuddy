import os
from dataclasses import dataclass, fields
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
    "tts_vendor": "",
    "tts_params": "{}",
    "telegram_bot_token": "",
    "telegram_chat_id": "",
    "db_path": "./gigbuddy.db",
    "data_dir": ".",
    "port": "8100",
    "enable_string_uid": "false",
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
    tts_vendor: str
    tts_params: str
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


@lru_cache
def get_settings() -> Settings:
    load_dotenv()
    values = {f.name: os.environ.get(f.name.upper(), DEFAULTS[f.name]) for f in fields(Settings)}
    values["public_base_url"] = values["public_base_url"].rstrip("/")
    return Settings(**values)
