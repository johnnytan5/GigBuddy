"""Fixed parts catalog: SQLite FTS5 keyword search (BM25), optional photo -> VLM keywords -> same search.

ponytail: keyword search, not embeddings. Fine for a few thousand parts with good keywords;
swap search() for an embedding index if the catalog grows or queries get fuzzy.
"""
import json
import re
from functools import lru_cache
from pathlib import Path

from . import jobs, photos, vision
from .db import get_db

CATALOG = Path(__file__).parent / "parts" / "catalog.json"
FIELDS = ("sku", "name", "category", "brand", "fits", "keywords", "price_rm", "stock", "image")
DESCRIBE_PROMPT = (
    "You see a part from a Coway water dispenser: a control-board component on a breadboard (LED, resistor, servo, jumper wire) or a dispenser part (filter, valve, sensor, heater). Reply with ONE line of search keywords: "
    "part type, brand, and any rating or model text printed on it (e.g. 'dual run capacitor 35+5 uF 450V'). No sentences."
)


_loaded = False


@lru_cache
def _catalog() -> list[dict]:
    return json.loads(CATALOG.read_text())["parts"]


def ensure_loaded() -> None:
    db = get_db()
    db.executescript("""
      CREATE TABLE IF NOT EXISTS parts(sku TEXT PRIMARY KEY, name TEXT, category TEXT, brand TEXT, fits TEXT,
        keywords TEXT, price_rm REAL, stock INT, image TEXT);
      CREATE VIRTUAL TABLE IF NOT EXISTS parts_fts USING fts5(sku, name, category, brand, fits, keywords);
    """)
    global _loaded
    if _loaded:
        return
    # reload from catalog.json once per process so edits to the file reach a running server after restart
    db.execute("DELETE FROM parts")
    db.execute("DELETE FROM parts_fts")
    _loaded = True
    rows = [tuple(p.get(f, "") for f in FIELDS) for p in _catalog()]
    db.executemany(f"INSERT INTO parts({','.join(FIELDS)}) VALUES({','.join('?' * len(FIELDS))})", rows)
    db.executemany("INSERT INTO parts_fts(sku, name, category, brand, fits, keywords) VALUES(?,?,?,?,?,?)",
                   [r[:6] for r in rows])


def _dict(row) -> dict:
    return {f: row[f] for f in FIELDS}


def list_parts(category: str = "", limit: int = 20) -> list[dict]:
    ensure_loaded()
    if category:
        rows = get_db().execute("SELECT * FROM parts WHERE category=? ORDER BY price_rm LIMIT ?",
                                (category.strip().lower(), limit)).fetchall()
    else:
        rows = get_db().execute("SELECT * FROM parts ORDER BY category, price_rm LIMIT ?", (limit,)).fetchall()
    return [_dict(r) for r in rows]


def search(text: str, limit: int = 5) -> list[dict]:
    ensure_loaded()
    # only word characters reach FTS: no query-syntax injection; each token is a prefix match, OR-ed, ranked by BM25
    # split like FTS5's unicode61 tokenizer ("35+5 uF" -> 35, 5, uf); drop 1-char noise except digits
    tokens = [t for t in re.findall(r"\w+", text.lower()) if len(t) > 1 or t.isdigit()][:12]
    if not tokens:
        return []
    query = " OR ".join(f"{t}*" for t in tokens)
    rows = get_db().execute(
        "SELECT p.* FROM parts_fts f JOIN parts p ON p.sku = f.sku WHERE parts_fts MATCH ? ORDER BY bm25(parts_fts) LIMIT ?",
        (query, limit)).fetchall()
    return [_dict(r) for r in rows]


def get_part(sku_or_name: str) -> dict | None:
    ensure_loaded()
    row = get_db().execute("SELECT * FROM parts WHERE upper(sku)=upper(?)", (sku_or_name.strip(),)).fetchone()
    if row:
        return _dict(row)
    hits = search(sku_or_name, 1)
    return hits[0] if hits else None


async def find_part(device_id: str, text: str = "", photo_ref: str = "") -> dict:
    """photo_ref: 'latest' for the job's newest photo, or a ph_<n> ref. Returns {'seen', 'hits'}."""
    seen = ""
    if photo_ref:
        job = jobs.open_job(device_id)
        rows = photos.for_job(job["id"])
        row = rows[-1] if photo_ref == "latest" and rows else next((r for r in rows if r["ref"] == photo_ref), None)
        if row is None:
            raise ValueError("no photo to look at; take one with request_photo first")
        try:
            seen = await vision.ask(row["path"], DESCRIBE_PROMPT)
        except vision.VisionError:
            seen = ""  # fall back to the spoken description
    return {"seen": seen, "hits": search(f"{text} {seen}")}


def quote_part(device_id: str, sku: str, qty: int = 1) -> tuple[str, float]:
    """Price comes from the catalog, never from the LLM. Shows the approval view to the customer."""
    if qty < 1 or qty > 50:
        raise ValueError("qty must be 1 to 50")
    part = get_part(sku)
    if part is None or part["sku"].upper() != sku.strip().upper():
        raise ValueError(f"unknown SKU {sku}; use find_part first")
    total = round(part["price_rm"] * qty, 2)
    item = f"{part['name']} x{qty}" if qty > 1 else part["name"]
    return jobs.request_approval(device_id, item, total), total
