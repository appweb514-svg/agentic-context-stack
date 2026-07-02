"""SQLite cache for Headroom compressed chunks.

Stores original content with a content-hash key so it can be
decompressed on demand when the LLM signals it needs the full text.
"""

import hashlib
import sqlite3
import json
import time
import os
from pathlib import Path
from typing import Optional, Dict, Any


class HeadroomCache:
    """SQLite cache for original content chunks.

    Thread-safe for single-process use. Each chunk_id maps to the
    original, pre-compression content so the LLM can request it back.
    """

    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            db_path = os.environ.get(
                "HEADROOM_CACHE_PATH",
                str(Path.cwd() / ".cache_headroom" / "headroom.db"),
            )
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn: Optional[sqlite3.Connection] = None
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(self.db_path)
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
        return self._conn

    def _init_db(self):
        conn = self._connect()
        conn.execute("""
            CREATE TABLE IF NOT EXISTS chunks (
                chunk_id TEXT PRIMARY KEY,
                original TEXT NOT NULL,
                pattern TEXT NOT NULL DEFAULT '',
                summary TEXT NOT NULL DEFAULT '',
                created_at REAL NOT NULL DEFAULT (julianday('now')),
                access_count INTEGER NOT NULL DEFAULT 0,
                last_access REAL NOT NULL DEFAULT (julianday('now')),
                original_tokens INTEGER NOT NULL DEFAULT 0,
                compressed_tokens INTEGER NOT NULL DEFAULT 0
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_chunks_created
            ON chunks(created_at)
        """)
        conn.commit()

    def put(self, chunk_id: str, original: str, pattern: str = "",
            summary: str = "", compressed_tokens: int = 0) -> str:
        """Store original content. Returns chunk_id for reference."""
        conn = self._connect()
        conn.execute(
            """INSERT OR REPLACE INTO chunks
               (chunk_id, original, pattern, summary, created_at,
                access_count, original_tokens, compressed_tokens)
               VALUES (?, ?, ?, ?, julianday('now'), 0, ?, ?)""",
            (chunk_id, original, pattern, summary,
             len(original), compressed_tokens),
        )
        conn.commit()
        return chunk_id

    def get(self, chunk_id: str) -> Optional[str]:
        """Retrieve original content by chunk_id.

        Returns None if not found (expired or never cached).
        """
        conn = self._connect()
        row = conn.execute(
            """UPDATE chunks SET
                   access_count = access_count + 1,
                   last_access = julianday('now')
               WHERE chunk_id = ?
               RETURNING original""",
            (chunk_id,),
        ).fetchone()
        if row:
            return row[0]
        return None

    def stats(self) -> Dict[str, Any]:
        """Return cache statistics."""
        conn = self._connect()
        row = conn.execute(
            """SELECT
                   COUNT(*) as total,
                   SUM(original_tokens) as total_original,
                   SUM(compressed_tokens) as total_compressed,
                   SUM(access_count) as total_accesses,
                   AVG(CAST(compressed_tokens AS REAL) / NULLIF(original_tokens, 0)) as avg_ratio
               FROM chunks"""
        ).fetchone()

        # Recent items
        recent = conn.execute(
            "SELECT chunk_id, pattern, original_tokens, compressed_tokens, access_count "
            "FROM chunks ORDER BY created_at DESC LIMIT 5"
        ).fetchall()

        return {
            "total_chunks": row[0] or 0,
            "total_original_tokens": row[1] or 0,
            "total_compressed_tokens": row[2] or 0,
            "total_decompressions": row[3] or 0,
            "avg_compression_ratio": round(row[4] or 0, 4),
            "db_path": self.db_path,
            "recent": [
                {"chunk_id": r[0][:20] + "...", "pattern": r[1],
                 "original": r[2], "compressed": r[3], "accesses": r[4]}
                for r in recent
            ],
        }

    def clear(self, max_age_days: int = 7):
        """Remove chunks older than max_age_days."""
        conn = self._connect()
        conn.execute(
            "DELETE FROM chunks WHERE julianday('now') - created_at > ?",
            (max_age_days,),
        )
        conn.commit()

    def close(self):
        if self._conn:
            self._conn.close()
            self._conn = None


def make_chunk_id(content: str, prefix: str = "hr") -> str:
    """Generate a deterministic chunk ID from content."""
    digest = hashlib.sha256(content.encode()).hexdigest()[:12]
    return f"{prefix}_{digest}"
