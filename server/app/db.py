import sqlite3
import threading

from .config import get_settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs(
  id INTEGER PRIMARY KEY, device_id TEXT NOT NULL, customer_name TEXT NOT NULL,
  units INT NOT NULL DEFAULT 1, address TEXT NOT NULL DEFAULT '', quote_rm REAL NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','closed')),
  step_index INT NOT NULL DEFAULT 0, consent INT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY, job_id INT NOT NULL REFERENCES jobs(id), ts TEXT NOT NULL,
  kind TEXT NOT NULL, text TEXT NOT NULL, ref TEXT NULL);
CREATE TABLE IF NOT EXISTS agreements(
  id INTEGER PRIMARY KEY, job_id INT NOT NULL REFERENCES jobs(id), items_json TEXT NOT NULL,
  notes TEXT NOT NULL DEFAULT '', total_rm REAL NOT NULL, token TEXT UNIQUE NOT NULL,
  strokes_json TEXT NULL, signed_at TEXT NULL);
CREATE TABLE IF NOT EXISTS photos(
  id INTEGER PRIMARY KEY, job_id INT NOT NULL REFERENCES jobs(id), ref TEXT UNIQUE, kind TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '', step_n INT NOT NULL DEFAULT 0, token TEXT UNIQUE NOT NULL,
  path TEXT NULL, ts TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS transcripts(
  id INTEGER PRIMARY KEY, job_id INT NOT NULL REFERENCES jobs(id), role TEXT NOT NULL, content TEXT NOT NULL);
"""

_conn: sqlite3.Connection | None = None
_lock = threading.Lock()


def connect(path: str) -> sqlite3.Connection:
    # ponytail: one shared autocommit connection; fine for one demo device, use a pool/Postgres for fleets
    conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript(SCHEMA)
    try:  # ponytail: one-column migration for DBs created before the phone page; use real migrations if this grows
        conn.execute("ALTER TABLE jobs ADD COLUMN view_token TEXT")
    except sqlite3.OperationalError:
        pass
    return conn


def get_db() -> sqlite3.Connection:
    global _conn
    with _lock:
        if _conn is None:
            _conn = connect(get_settings().db_path)
        return _conn


def reset() -> None:
    global _conn
    with _lock:
        if _conn is not None:
            _conn.close()
        _conn = None
