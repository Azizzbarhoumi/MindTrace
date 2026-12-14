"""Per-user risk history in SQLite (data/processed/history.sqlite) for the Temporal agent.

Set MINDTRACE_HISTORY_DB to use another file (the tests do).
"""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from ..config import resolve

DEFAULT_DB = "data/processed/history.sqlite"


def db_path() -> Path:
    return resolve(os.environ.get("MINDTRACE_HISTORY_DB") or DEFAULT_DB)


def _connect() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.execute("""CREATE TABLE IF NOT EXISTS history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id TEXT NOT NULL,
        timestamp TEXT NOT NULL,
        label TEXT NOT NULL,
        risk_score REAL NOT NULL,
        excerpt TEXT)""")
    # Files made before excerpts existed: add the column in place (old rows keep NULL).
    cols = {row[1] for row in con.execute("PRAGMA table_info(history)")}
    if "excerpt" not in cols:
        con.execute("ALTER TABLE history ADD COLUMN excerpt TEXT")
    con.execute("CREATE INDEX IF NOT EXISTS ix_history_user ON history(user_id, id)")
    return con


EXCERPT_CHARS = 200


def make_excerpt(text: str | None) -> str | None:
    """First 200 characters of the analysed text (typed text plus any OCR text), whitespace collapsed."""
    clean = " ".join((text or "").split())
    return clean[:EXCERPT_CHARS] or None


def add_entry(user_id: str, label: str, risk_score: float, timestamp: str | None = None,
              text: str | None = None) -> dict:
    ts = timestamp or datetime.now(timezone.utc).isoformat(timespec="seconds")
    excerpt = make_excerpt(text)
    with _connect() as con:
        con.execute("INSERT INTO history (user_id, timestamp, label, risk_score, excerpt) VALUES (?, ?, ?, ?, ?)",
                    (user_id, ts, label, float(risk_score), excerpt))
    return {"user_id": user_id, "timestamp": ts, "label": label, "risk_score": float(risk_score), "excerpt": excerpt}


def get_history(user_id: str, limit: int = 200) -> list[dict]:
    """Oldest first."""
    with _connect() as con:
        rows = con.execute("SELECT timestamp, label, risk_score, excerpt FROM history WHERE user_id = ? "
                           "ORDER BY id DESC LIMIT ?", (user_id, limit)).fetchall()
    return [{"timestamp": t, "label": l, "risk_score": r, "excerpt": e} for t, l, r, e in reversed(rows)]


def get_scores(user_id: str, limit: int = 50) -> list[float]:
    return [h["risk_score"] for h in get_history(user_id, limit)]
