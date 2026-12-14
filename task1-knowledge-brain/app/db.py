"""Tiny SQLite layer. Plain SQL, one connection per call, no ORM."""
import sqlite3
from contextlib import contextmanager

from app import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS pages (
    url          TEXT PRIMARY KEY,
    lastmod      TEXT,
    content_hash TEXT,
    title        TEXT,
    status       TEXT NOT NULL DEFAULT 'pending'   -- pending | done | failed | removed
);
CREATE TABLE IF NOT EXISTS chunks (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    url       TEXT NOT NULL,     -- the article (or expert://<task id>)
    title     TEXT,
    kind      TEXT NOT NULL,     -- text | image | expert
    text      TEXT NOT NULL,
    image_url TEXT
);
CREATE INDEX IF NOT EXISTS chunks_url ON chunks (url);
CREATE TABLE IF NOT EXISTS images (
    image_url   TEXT PRIMARY KEY,
    article_url TEXT,
    description TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tasks (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    question   TEXT NOT NULL,
    status     TEXT NOT NULL DEFAULT 'open',       -- open | done
    answer     TEXT,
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


# ---------- pages ----------
def known_pages() -> dict[str, sqlite3.Row]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM pages").fetchall()
    return {row["url"]: row for row in rows}


def mark_pending(url: str, lastmod: str | None) -> None:
    with connect() as conn:
        conn.execute(
            """INSERT INTO pages (url, lastmod, status) VALUES (?, ?, 'pending')
               ON CONFLICT(url) DO UPDATE SET lastmod = excluded.lastmod, status = 'pending'""",
            (url, lastmod),
        )


def set_status(url: str, status: str) -> None:
    with connect() as conn:
        conn.execute("UPDATE pages SET status = ? WHERE url = ?", (status, url))


def mark_done(url: str, title: str, content_hash: str) -> None:
    with connect() as conn:
        conn.execute(
            "UPDATE pages SET title = ?, content_hash = ?, status = 'done' WHERE url = ?",
            (title, content_hash, url),
        )


def pending_urls() -> list[str]:
    with connect() as conn:
        rows = conn.execute("SELECT url FROM pages WHERE status IN ('pending', 'failed')").fetchall()
    return [row["url"] for row in rows]


def remove_page(url: str) -> None:
    """The article is gone: forget its text and screenshot notes so it never appears in answers."""
    with connect() as conn:
        conn.execute("UPDATE pages SET status = 'removed' WHERE url = ?", (url,))
        conn.execute("DELETE FROM chunks WHERE url = ?", (url,))


def page_counts() -> dict:
    with connect() as conn:
        rows = conn.execute("SELECT status, COUNT(*) AS n FROM pages GROUP BY status").fetchall()
        chunks = conn.execute("SELECT COUNT(*) AS n FROM chunks").fetchone()["n"]
    return {"pages": {row["status"]: row["n"] for row in rows}, "chunks": chunks}


# ---------- chunks ----------
def add_chunk(url: str, title: str, kind: str, text: str, image_url: str | None = None) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO chunks (url, title, kind, text, image_url) VALUES (?, ?, ?, ?, ?)",
            (url, title, kind, text, image_url),
        )


def replace_chunks(url: str, title: str, chunks: list[tuple[str, str, str | None]]) -> None:
    """Swap all chunks of one article for new ones. Each chunk is (kind, text, image_url)."""
    with connect() as conn:
        conn.execute("DELETE FROM chunks WHERE url = ?", (url,))
        conn.executemany(
            "INSERT INTO chunks (url, title, kind, text, image_url) VALUES (?, ?, ?, ?, ?)",
            [(url, title, kind, text, image_url) for kind, text, image_url in chunks],
        )


def all_chunks() -> list[sqlite3.Row]:
    with connect() as conn:
        return conn.execute("SELECT * FROM chunks").fetchall()


def chunk_fingerprint() -> tuple:
    """Changes whenever chunks are added or removed. The search index uses it to know when to rebuild."""
    with connect() as conn:
        row = conn.execute("SELECT COUNT(*) AS n, COALESCE(MAX(id), 0) AS last FROM chunks").fetchone()
    return (config.DB_PATH, row["n"], row["last"])


# ---------- images ----------
def get_image_description(image_url: str) -> str | None:
    with connect() as conn:
        row = conn.execute("SELECT description FROM images WHERE image_url = ?", (image_url,)).fetchone()
    return row["description"] if row else None


def save_image(image_url: str, article_url: str, description: str) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO images (image_url, article_url, description) VALUES (?, ?, ?)",
            (image_url, article_url, description),
        )


# ---------- human expert tasks ----------
def find_open_task(question: str) -> int | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT id FROM tasks WHERE status = 'open' AND lower(question) = lower(?)", (question,)
        ).fetchone()
    return row["id"] if row else None


def create_task(question: str) -> int:
    with connect() as conn:
        return conn.execute("INSERT INTO tasks (question) VALUES (?)", (question,)).lastrowid


def get_task(task_id: int) -> sqlite3.Row | None:
    with connect() as conn:
        return conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()


def list_tasks(status: str) -> list[sqlite3.Row]:
    with connect() as conn:
        return conn.execute("SELECT * FROM tasks WHERE status = ? ORDER BY id", (status,)).fetchall()


def close_task(task_id: int, answer: str) -> None:
    with connect() as conn:
        conn.execute("UPDATE tasks SET status = 'done', answer = ? WHERE id = ?", (answer, task_id))
