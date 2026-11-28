import base64
from pathlib import Path

import httpx

from .config import get_settings


class VisionError(Exception):
    pass


async def ask(jpeg_path: str, prompt: str, max_tokens: int = 1500) -> str:
    """One image + prompt to the OpenAI-compatible VISION_MODEL; returns the reply text."""
    s = get_settings()
    data = base64.b64encode(Path(jpeg_path).read_bytes()).decode()
    body = {
        "model": s.vision_model,
        "max_tokens": max_tokens,
        **({"reasoning_effort": s.vision_reasoning_effort} if s.vision_reasoning_effort else {}),
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{data}"}},
        ]}],
    }
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.post(s.vision_url or s.llm_url, json=body,
                                  headers={"Authorization": f"Bearer {s.vision_api_key or s.llm_api_key}"})
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"].strip()
    except (httpx.HTTPError, KeyError, IndexError, ValueError) as e:
        raise VisionError(str(e)) from e
