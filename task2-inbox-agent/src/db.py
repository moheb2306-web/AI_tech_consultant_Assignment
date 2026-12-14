"""Tiny SQLite layer. Plain SQL, one connection per call."""
import json
import sqlite3
from contextlib import contextmanager

from src import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS emails (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sender TEXT, subject TEXT, body TEXT,
    received_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS drafts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email_id INTEGER NOT NULL,
    category TEXT, topic TEXT,
    subject TEXT, body TEXT,
    confidence REAL, sources TEXT, needs_human_reason TEXT,
    status TEXT NOT NULL,            -- pending | sent | auto_sent
    review_needed INTEGER DEFAULT 0, -- 1 = an auto-sent email a human should spot-check
    lesson_version INTEGER DEFAULT 0,
    prompt_version TEXT,
    final_text TEXT, outcome TEXT, edit_ratio REAL,  -- outcome: as_is | edited | rewritten
    learned INTEGER DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS lessons (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category TEXT, version INTEGER, rules TEXT,   -- rules is a JSON list
    active INTEGER DEFAULT 1,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS category_state (
    category TEXT PRIMARY KEY,
    streak INTEGER DEFAULT 0,        -- drafts in a row sent unchanged
    auto_enabled INTEGER DEFAULT 0
);
"""


@contextmanager
def connect():
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)


# ---------- emails and drafts ----------
def save_email(sender: str, subject: str, body: str) -> int:
    with connect() as conn:
        return conn.execute(
            "INSERT INTO emails (sender, subject, body) VALUES (?, ?, ?)", (sender, subject, body)
        ).lastrowid


def save_draft(email_id: int, category: str, topic: str, subject: str, body: str, confidence: float,
               sources: list[str], needs_human_reason: str | None, status: str, review_needed: bool,
               lesson_version: int, prompt_version: str) -> int:
    with connect() as conn:
        return conn.execute(
            """INSERT INTO drafts (email_id, category, topic, subject, body, confidence, sources,
               needs_human_reason, status, review_needed, lesson_version, prompt_version)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (email_id, category, topic, subject, body, confidence, json.dumps(sources),
             needs_human_reason, status, int(review_needed), lesson_version, prompt_version),
        ).lastrowid


def get_draft(draft_id: int) -> dict | None:
    with connect() as conn:
        row = conn.execute(
            """SELECT d.*, e.sender, e.subject AS email_subject, e.body AS email_body
               FROM drafts d JOIN emails e ON e.id = d.email_id WHERE d.id = ?""", (draft_id,)
        ).fetchone()
    return dict(row) if row else None


def list_drafts(where: str) -> list[dict]:
    """`where` is written by our own code only (never by users)."""
    with connect() as conn:
        rows = conn.execute(
            f"""SELECT d.*, e.sender, e.subject AS email_subject, e.body AS email_body
                FROM drafts d JOIN emails e ON e.id = d.email_id WHERE {where} ORDER BY d.id"""
        ).fetchall()
    return [dict(r) for r in rows]


def save_outcome(draft_id: int, final_text: str, outcome: str, edit_ratio: float, status: str) -> None:
    with connect() as conn:
        conn.execute(
            """UPDATE drafts SET final_text = ?, outcome = ?, edit_ratio = ?, status = ?,
               review_needed = 0 WHERE id = ?""",
            (final_text, outcome, edit_ratio, status, draft_id),
        )


def unlearned_edits(category: str) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            """SELECT id, body, final_text FROM drafts
               WHERE category = ? AND outcome IN ('edited', 'rewritten') AND learned = 0""",
            (category,),
        ).fetchall()
    return [dict(r) for r in rows]


def mark_learned(draft_ids: list[int]) -> None:
    with connect() as conn:
        conn.executemany("UPDATE drafts SET learned = 1 WHERE id = ?", [(i,) for i in draft_ids])


def recent_edits(category: str, limit: int) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            """SELECT body, final_text FROM drafts
               WHERE category = ? AND outcome IN ('edited', 'rewritten') ORDER BY id DESC LIMIT ?""",
            (category, limit),
        ).fetchall()
    return [dict(r) for r in rows]


# ---------- auto-send state ----------
def get_state(category: str) -> dict:
    with connect() as conn:
        row = conn.execute("SELECT * FROM category_state WHERE category = ?", (category,)).fetchone()
    return dict(row) if row else {"category": category, "streak": 0, "auto_enabled": 0}


def set_state(category: str, streak: int, auto_enabled: bool) -> None:
    with connect() as conn:
        conn.execute(
            """INSERT INTO category_state (category, streak, auto_enabled) VALUES (?, ?, ?)
               ON CONFLICT(category) DO UPDATE SET streak = excluded.streak, auto_enabled = excluded.auto_enabled""",
            (category, streak, int(auto_enabled)),
        )


# ---------- lessons (versioned, can be rolled back) ----------
def active_lesson(category: str) -> tuple[int, list[str]]:
    with connect() as conn:
        row = conn.execute(
            "SELECT version, rules FROM lessons WHERE category = ? AND active = 1 ORDER BY version DESC LIMIT 1",
            (category,),
        ).fetchone()
    return (row["version"], json.loads(row["rules"])) if row else (0, [])


def save_lesson(category: str, rules: list[str]) -> int:
    with connect() as conn:
        last = conn.execute("SELECT COALESCE(MAX(version), 0) AS v FROM lessons WHERE category = ?", (category,)).fetchone()["v"]
        conn.execute("UPDATE lessons SET active = 0 WHERE category = ?", (category,))
        conn.execute(
            "INSERT INTO lessons (category, version, rules) VALUES (?, ?, ?)",
            (category, last + 1, json.dumps(rules)),
        )
    return last + 1


def rollback_lesson(category: str) -> int:
    """Switch off the newest lesson and go back to the one before it. Returns the active version."""
    version, _ = active_lesson(category)
    with connect() as conn:
        conn.execute("UPDATE lessons SET active = 0 WHERE category = ?", (category,))
        conn.execute("UPDATE lessons SET active = 1 WHERE category = ? AND version = ?", (category, version - 1))
    return max(version - 1, 0)


# ---------- stats ----------
def stats() -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            """SELECT d.category,
                      COUNT(d.outcome) AS reviewed,
                      SUM(d.outcome = 'as_is') AS unchanged,
                      ROUND(AVG(d.edit_ratio), 3) AS avg_edit_ratio,
                      COALESCE(s.streak, 0) AS streak,
                      COALESCE(s.auto_enabled, 0) AS auto_enabled
               FROM drafts d LEFT JOIN category_state s ON s.category = d.category
               GROUP BY d.category"""
        ).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["lesson_version"] = active_lesson(item["category"])[0]
        result.append(item)
    return result
