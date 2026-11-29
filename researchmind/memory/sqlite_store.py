import json
import sqlite3

from pathlib import Path
from contextlib import contextmanager
from datetime import datetime, timezone


class ResearchMemory:

    def __init__(self, path="data/researchmind.db"):

        self.path = Path(path)
        self.path.parent.mkdir(
            parents=True, exist_ok=True
        )

        with self.connect() as connection:

            connection.execute("""
                CREATE TABLE IF NOT EXISTS research_runs (
                    owner TEXT NOT NULL,
                    run_id TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    PRIMARY KEY (owner, run_id)
                )
            """)

            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_research_owner
                ON research_runs(owner, created_at)
            """)

    @contextmanager
    def connect(self):

        connection = sqlite3.connect(
            self.path,
            timeout=10
        )

        connection.row_factory = sqlite3.Row

        try:

            connection.execute(
                "PRAGMA journal_mode=WAL"
            )

            with connection:
                yield connection

        finally:
            connection.close()

    def save(self, payload, owner="local"):

        if not owner or not payload.get("run_id"):
            raise ValueError("Owner and run ID required")

        status = (
            "completed"
            if payload.get("complete")
            else "partial"
        )

        with self.connect() as connection:

            connection.execute("""
                INSERT INTO research_runs (
                    owner, run_id, topic, mode,
                    status, created_at, payload
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(owner, run_id)
                DO UPDATE SET
                    topic=excluded.topic,
                    mode=excluded.mode,
                    status=excluded.status,
                    payload=excluded.payload
            """, (
                owner,
                payload["run_id"],
                payload.get("topic", ""),
                payload.get("mode", "quick"),
                status,
                datetime.now(timezone.utc).isoformat(),
                json.dumps(
                    payload,
                    ensure_ascii=False,
                    default=str
                )
            ))

    def get(self, run_id, owner="local"):

        with self.connect() as connection:

            row = connection.execute("""
                SELECT payload FROM research_runs
                WHERE owner=? AND run_id=?
            """, (owner, run_id)).fetchone()

        return json.loads(row["payload"]) if row else None

    def history(self, owner="local", limit=50):

        limit = max(1, min(int(limit), 100))

        with self.connect() as connection:

            rows = connection.execute("""
                SELECT run_id, topic, mode, status, created_at
                FROM research_runs
                WHERE owner=?
                ORDER BY created_at DESC
                LIMIT ?
            """, (owner, limit)).fetchall()

        return [dict(row) for row in rows]

    def search(self, query, owner="local", limit=20):

        limit = max(1, min(int(limit), 100))

        with self.connect() as connection:

            rows = connection.execute("""
                SELECT run_id, topic, mode, status, created_at
                FROM research_runs
                WHERE owner=?
                AND instr(lower(topic), lower(?)) > 0
                ORDER BY created_at DESC
                LIMIT ?
            """, (owner, query, limit)).fetchall()

        return [dict(row) for row in rows]

    def delete(self, run_id, owner="local"):

        with self.connect() as connection:

            cursor = connection.execute("""
                DELETE FROM research_runs
                WHERE owner=? AND run_id=?
            """, (owner, run_id))

            return cursor.rowcount > 0
