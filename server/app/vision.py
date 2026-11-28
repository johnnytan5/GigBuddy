import base64
from pathlib import Path

import httpx

from .config import get_settings


class VisionError(Exception):
    pass


async def ask(jpeg_path: str, prompt: str, max_tokens: int = 1500) -> str:
    """One image + prompt to the vision provider; on failure retries once on the fallback provider."""
    s = get_settings()
    data = base64.b64encode(Path(jpeg_path).read_bytes()).decode()
    primary = {"url": s.vision_url or s.llm_url, "api_key": s.vision_api_key or s.llm_api_key,
               "model": s.vision_model, "reasoning_effort": s.vision_reasoning_effort}
    try:
        return await _ask(primary, data, prompt, max_tokens)
    except VisionError:
        if s.vision_fallback is None:
            raise
        return await _ask(s.vision_fallback, data, prompt, max_tokens)


async def _ask(p: dict, data: str, prompt: str, max_tokens: int) -> str:
    body = {
        "model": p["model"],
        "max_tokens": max_tokens,
        **({"reasoning_effort": p["reasoning_effort"]} if p["reasoning_effort"] else {}),
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{data}"}},
        ]}],
    }
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.post(p["url"], json=body, headers={"Authorization": f"Bearer {p['api_key']}"})
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"].strip()
    except (httpx.HTTPError, KeyError, IndexError, ValueError, AttributeError) as e:  # AttributeError: content None
        raise VisionError(str(e)) from e
