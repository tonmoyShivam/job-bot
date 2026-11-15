import sqlite3
from datetime import datetime, date
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    source TEXT, title TEXT, company TEXT, location TEXT, url TEXT,
    score REAL, reasons TEXT,
    status TEXT,          -- new | applied | dry_run | manual | skipped | failed | low_score
    note TEXT,
    first_seen TEXT, updated TEXT
);
"""


class DB:
    def __init__(self, data_dir):
        self.path = Path(data_dir) / "jobs.db"
        self.con = sqlite3.connect(self.path)
        self.con.row_factory = sqlite3.Row
        self.con.executescript(SCHEMA)

    def seen(self, job_id):
        r = self.con.execute("SELECT status FROM jobs WHERE id=?", (job_id,)).fetchone()
        # retry jobs that previously failed for a technical reason
        return r is not None and r["status"] not in ("failed", "new", "low_score")

    def upsert(self, job, score=None, reasons="", status="new", note=""):
        now = datetime.now().isoformat(timespec="seconds")
        self.con.execute(
            """INSERT INTO jobs (id, source, title, company, location, url, score, reasons, status, note, first_seen, updated)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET score=excluded.score, reasons=excluded.reasons,
               status=excluded.status, note=excluded.note, updated=excluded.updated""",
            (job.id, job.source, job.title, job.company, job.location, job.url,
             score, reasons, status, note, now, now))
        self.con.commit()

    def applied_today(self, source=None):
        today = date.today().isoformat()
        q = "SELECT COUNT(*) FROM jobs WHERE status='applied' AND updated LIKE ?"
        args = [today + "%"]
        if source:
            q += " AND source=?"
            args.append(source)
        return self.con.execute(q, args).fetchone()[0]

    def rows(self, status=None, since=None):
        q, args = "SELECT * FROM jobs WHERE 1=1", []
        if status:
            q += " AND status=?"
            args.append(status)
        if since:
            q += " AND updated >= ?"
            args.append(since)
        return [dict(r) for r in self.con.execute(q + " ORDER BY updated DESC", args)]
