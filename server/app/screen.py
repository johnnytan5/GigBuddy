import threading
import time

LIMITS = {"title": 64, "detail": 256, "item": 96, "url": 192, "caption": 64, "text": 128}
MAX_LINES, LINE_LEN = 8, 64

_views: dict[str, dict] = {}
_lock = threading.Lock()
# ponytail: in-memory views; the counter starts from wall time so versions keep rising across restarts
_counter = int(time.time())


def _clip(data: dict) -> dict:
    out = dict(data)
    for key, limit in LIMITS.items():
        if isinstance(out.get(key), str):
            out[key] = out[key][:limit]
    if isinstance(out.get("lines"), list):
        out["lines"] = [str(l)[:LINE_LEN] for l in out["lines"][:MAX_LINES]]
    return out


def set_view(device_id: str, view: str, data: dict) -> int:
    global _counter
    with _lock:
        _counter += 1
        _views[device_id] = {"version": _counter, "view": view, "data": _clip(data)}
        return _counter


def get(device_id: str) -> dict:
    with _lock:
        return dict(_views.get(device_id, {"version": 0, "view": "idle", "data": {}}))


def reset() -> None:
    with _lock:
        _views.clear()
