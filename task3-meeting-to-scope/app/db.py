"""Tiny SQLite layer. Plain SQL, one connection per call."""
import json
import sqlite3
from contextlib import contextmanager

from app import config
from app.models import ScopeOfWork

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    number INTEGER NOT NULL,
    meeting_title TEXT,
    scope TEXT, estimate TEXT, diff TEXT, questions TEXT,   -- JSON
    proposal TEXT,                                           -- markdown
    status TEXT NOT NULL DEFAULT 'pending_approval',         -- pending_approval | approved | rejected
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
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


def create_project(name: str) -> int:
    with connect() as conn:
        return conn.execute("INSERT INTO projects (name) VALUES (?)", (name,)).lastrowid


def list_projects() -> list[dict]:
    with connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM projects ORDER BY id")]


def project_exists(project_id: int) -> bool:
    with connect() as conn:
        return conn.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone() is not None


def add_version(project_id: int, meeting_title: str, scope: str, estimate: str,
                diff: str | None, questions: list[str], proposal: str) -> int:
    with connect() as conn:
        number = conn.execute(
            "SELECT COALESCE(MAX(number), 0) + 1 AS n FROM versions WHERE project_id = ?", (project_id,)
        ).fetchone()["n"]
        return conn.execute(
            """INSERT INTO versions (project_id, number, meeting_title, scope, estimate, diff, questions, proposal)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (project_id, number, meeting_title, scope, estimate, diff, json.dumps(questions), proposal),
        ).lastrowid


def get_version(version_id: int) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM versions WHERE id = ?", (version_id,)).fetchone()
    return _expand(row) if row else None


def list_versions(project_id: int) -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM versions WHERE project_id = ? ORDER BY number", (project_id,)).fetchall()
    return [_expand(r) for r in rows]


def _expand(row: sqlite3.Row) -> dict:
    data = dict(row)
    for key in ("scope", "estimate", "diff", "questions"):
        data[key] = json.loads(data[key]) if data[key] else None
    return data


def set_status(version_id: int, status: str) -> None:
    with connect() as conn:
        conn.execute("UPDATE versions SET status = ? WHERE id = ?", (status, version_id))


def update_proposal(version_id: int, proposal: str) -> None:
    with connect() as conn:
        conn.execute("UPDATE versions SET proposal = ? WHERE id = ?", (proposal, version_id))


def latest_approved_scope(project_id: int) -> ScopeOfWork | None:
    """The scope the client agreed to. New meetings are compared against this."""
    with connect() as conn:
        row = conn.execute(
            "SELECT scope FROM versions WHERE project_id = ? AND status = 'approved' ORDER BY number DESC LIMIT 1",
            (project_id,),
        ).fetchone()
    return ScopeOfWork.model_validate_json(row["scope"]) if row else None
