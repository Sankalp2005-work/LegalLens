"""Durable single-host queue. Immediate transactions serialize admission and claims."""

import json
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.getenv("LEGALLENS_DATA", ROOT / ".local" / "web")).resolve()
RETENTION = 24 * 3600
CAPACITY = 12
SUBMISSIONS_PER_MINUTE = 5
RUNNING = ("fetching", "scanning", "preparing")


class Busy(Exception):
    pass


class Jobs:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY, owner TEXT, client TEXT, repository TEXT,
                    created REAL, expires REAL, stage TEXT, sha TEXT, message TEXT,
                    report TEXT, artifacts TEXT
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS expiry ON jobs(expires)")

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def enqueue(self, repo: str, owner: str, client: str) -> str:
        now = time.time()
        job_id = secrets.token_urlsafe(18)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            recent = db.execute(
                "SELECT count(*) FROM jobs WHERE created > ? AND (client = ? OR owner = ?)",
                (now - 60, client, owner),
            ).fetchone()[0]
            if recent >= SUBMISSIONS_PER_MINUTE:
                raise Busy("Too many requests. Wait a minute before scanning again.")
            active = db.execute(
                "SELECT count(*) FROM jobs WHERE stage NOT IN ('complete', 'failed') AND expires > ?",
                (now,),
            ).fetchone()[0]
            if active >= CAPACITY:
                raise Busy("The scan queue is full. Try again in a few minutes.")
            db.execute(
                """INSERT INTO jobs(id, owner, client, repository, created, expires, stage)
                   VALUES (?, ?, ?, ?, ?, ?, 'queued')""",
                (job_id, owner, client, repo, now, now + RETENTION),
            )
        return job_id

    def read(self, job_id: str, owner: str, *, results: bool = False) -> dict | None:
        fields = "stage, repository, sha, message, expires"
        if results:
            fields += ", report, artifacts"
        with self.connect() as db:
            row = db.execute(
                f"SELECT {fields} FROM jobs WHERE id = ? AND owner = ? AND expires > ?",
                (job_id, owner, time.time()),
            ).fetchone()
            return dict(row) if row else None

    def claim(self) -> dict | None:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM jobs WHERE expires <= ?", (time.time(),))
            row = db.execute(
                "SELECT id, repository FROM jobs WHERE stage = 'queued' ORDER BY created LIMIT 1"
            ).fetchone()
            if row:
                db.execute("UPDATE jobs SET stage = 'fetching' WHERE id = ?", (row["id"],))
                return dict(row)
        return None

    def recover(self):
        with self.connect() as db:
            db.execute(
                """UPDATE jobs SET stage = 'failed', message = ?
                   WHERE stage IN (?, ?, ?)""",
                ("The worker restarted. Submit the repository again.", *RUNNING),
            )

    def progress(self, job_id: str, stage: str, sha: str):
        with self.connect() as db:
            db.execute(
                """UPDATE jobs SET stage = ?, sha = ?
                   WHERE id = ? AND stage IN (?, ?, ?)""",
                (stage, sha, job_id, *RUNNING),
            )

    def fail(self, job_id: str, message: str):
        with self.connect() as db:
            db.execute(
                """UPDATE jobs SET stage = 'failed', message = ?
                   WHERE id = ? AND stage IN (?, ?, ?)""",
                (message, job_id, *RUNNING),
            )

    def finish(self, job_id: str, report: dict, artifacts: dict):
        with self.connect() as db:
            db.execute(
                """UPDATE jobs SET stage = 'complete', report = ?, artifacts = ?
                   WHERE id = ? AND stage = 'preparing'""",
                (json.dumps(report), json.dumps(artifacts), job_id),
            )
