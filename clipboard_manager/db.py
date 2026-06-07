"""SQLite storage with FTS5 full-text search."""

import hashlib
import sqlite3
from pathlib import Path
from typing import Optional

from .config import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    content_type TEXT NOT NULL,
    text_content TEXT,
    image_path TEXT,
    content_hash TEXT NOT NULL UNIQUE,
    preview TEXT,
    byte_size INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    pinned BOOLEAN DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_created ON entries(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_hash ON entries(content_hash);
"""

FTS_SCHEMA = """
CREATE VIRTUAL TABLE IF NOT EXISTS entries_fts USING fts5(
    text_content, content='entries', content_rowid='id'
);
"""

FTS_TRIGGERS = """
CREATE TRIGGER IF NOT EXISTS entries_ai AFTER INSERT ON entries BEGIN
    INSERT INTO entries_fts(rowid, text_content) VALUES (new.id, new.text_content);
END;

CREATE TRIGGER IF NOT EXISTS entries_ad AFTER DELETE ON entries BEGIN
    INSERT INTO entries_fts(entries_fts, rowid, text_content)
        VALUES ('delete', old.id, old.text_content);
END;

CREATE TRIGGER IF NOT EXISTS entries_au AFTER UPDATE ON entries BEGIN
    INSERT INTO entries_fts(entries_fts, rowid, text_content)
        VALUES ('delete', old.id, old.text_content);
    INSERT INTO entries_fts(rowid, text_content) VALUES (new.id, new.text_content);
END;
"""


def content_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class ClipboardDB:
    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = db_path or config.db_path
        self._conn = None

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(str(self.db_path))
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA foreign_keys=ON")
        return self._conn

    def init_db(self):
        """Create tables, indexes, FTS, and triggers."""
        self.conn.executescript(SCHEMA)
        self.conn.executescript(FTS_SCHEMA)
        self.conn.executescript(FTS_TRIGGERS)
        self.conn.commit()

    def add_text(self, text: str) -> Optional[int]:
        """Add a text entry. Returns entry id, or None if duplicate (updated instead)."""
        if not text or len(text.encode("utf-8")) > 1_048_576:
            return None
        h = content_hash(text.encode("utf-8"))
        preview = text[:200].replace("\n", " ")
        byte_size = len(text.encode("utf-8"))

        existing = self.conn.execute(
            "SELECT id FROM entries WHERE content_hash = ?", (h,)
        ).fetchone()
        if existing:
            self.conn.execute(
                "UPDATE entries SET created_at = CURRENT_TIMESTAMP WHERE id = ?",
                (existing["id"],),
            )
            self.conn.commit()
            return existing["id"]

        cursor = self.conn.execute(
            """INSERT INTO entries (content_type, text_content, content_hash, preview, byte_size)
               VALUES ('text', ?, ?, ?, ?)""",
            (text, h, preview, byte_size),
        )
        self.conn.commit()
        self._prune()
        return cursor.lastrowid

    def add_image(self, image_path: str, data: bytes) -> Optional[int]:
        """Add an image entry. Returns entry id, or None if duplicate."""
        if not data or len(data) > 10_485_760:
            return None
        h = content_hash(data)

        existing = self.conn.execute(
            "SELECT id FROM entries WHERE content_hash = ?", (h,)
        ).fetchone()
        if existing:
            self.conn.execute(
                "UPDATE entries SET created_at = CURRENT_TIMESTAMP WHERE id = ?",
                (existing["id"],),
            )
            self.conn.commit()
            return existing["id"]

        cursor = self.conn.execute(
            """INSERT INTO entries (content_type, image_path, content_hash, byte_size)
               VALUES ('image', ?, ?, ?)""",
            (image_path, h, len(data)),
        )
        self.conn.commit()
        self._prune()
        return cursor.lastrowid

    def get_all(self, limit: int = 100, offset: int = 0) -> list:
        """Get entries ordered by most recent."""
        rows = self.conn.execute(
            "SELECT * FROM entries ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
        return [dict(r) for r in rows]

    def search(self, query: str, limit: int = 100) -> list:
        """Full-text search on text entries."""
        if not query.strip():
            return self.get_all(limit)
        # Escape special FTS characters and add prefix matching
        safe_query = query.replace('"', '""')
        rows = self.conn.execute(
            """SELECT e.* FROM entries e
               JOIN entries_fts f ON e.id = f.rowid
               WHERE entries_fts MATCH ? AND e.content_type = 'text'
               ORDER BY e.created_at DESC LIMIT ?""",
            (f'"{safe_query}"*', limit),
        ).fetchall()
        return [dict(r) for r in rows]

    def delete(self, entry_id: int):
        """Delete an entry by id."""
        row = self.conn.execute(
            "SELECT image_path FROM entries WHERE id = ?", (entry_id,)
        ).fetchone()
        if row and row["image_path"]:
            image = Path(row["image_path"])
            if image.exists():
                image.unlink()
            # Remove thumbnail too
            thumb = config.thumbs_dir / image.name
            if thumb.exists():
                thumb.unlink()
        self.conn.execute("DELETE FROM entries WHERE id = ?", (entry_id,))
        self.conn.commit()

    def toggle_pin(self, entry_id: int):
        """Toggle the pinned state of an entry."""
        self.conn.execute(
            "UPDATE entries SET pinned = NOT pinned WHERE id = ?", (entry_id,)
        )
        self.conn.commit()

    def clear_unpinned(self):
        """Delete all non-pinned entries."""
        rows = self.conn.execute(
            "SELECT id, image_path FROM entries WHERE pinned = 0"
        ).fetchall()
        for row in rows:
            if row["image_path"]:
                p = Path(row["image_path"])
                if p.exists():
                    p.unlink()
                thumb = config.thumbs_dir / p.name
                if thumb.exists():
                    thumb.unlink()
        self.conn.execute("DELETE FROM entries WHERE pinned = 0")
        self.conn.commit()

    def get_by_id(self, entry_id: int) -> Optional[dict]:
        """Get a single entry by id."""
        row = self.conn.execute(
            "SELECT * FROM entries WHERE id = ?", (entry_id,)
        ).fetchone()
        return dict(row) if row else None

    def _prune(self):
        """Remove oldest non-pinned entries beyond max_entries."""
        count = self.conn.execute("SELECT COUNT(*) as c FROM entries").fetchone()["c"]
        excess = count - config.max_entries
        if excess <= 0:
            return
        rows = self.conn.execute(
            """SELECT id, image_path FROM entries
               WHERE pinned = 0
               ORDER BY created_at ASC LIMIT ?""",
            (excess,),
        ).fetchall()
        for row in rows:
            if row["image_path"]:
                p = Path(row["image_path"])
                if p.exists():
                    p.unlink()
                thumb = config.thumbs_dir / p.name
                if thumb.exists():
                    thumb.unlink()
        ids = [row["id"] for row in rows]
        if ids:
            placeholders = ",".join("?" * len(ids))
            self.conn.execute(
                f"DELETE FROM entries WHERE id IN ({placeholders})", ids
            )
            self.conn.commit()

    def close(self):
        if self._conn:
            self._conn.close()
            self._conn = None
