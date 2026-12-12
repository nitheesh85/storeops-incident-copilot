"""SQLite storage for incidents, the audit trail and the outbox of drafts."""
import json
import sqlite3
import threading
from datetime import datetime, timezone


def utcnow():
    return datetime.now(timezone.utc)


def iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse(ts):
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


class Repository:
    def __init__(self, path=":memory:"):
        self._lock = threading.RLock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        with self._lock:
            self._db.executescript(
                """
                CREATE TABLE IF NOT EXISTS incidents (
                    id TEXT PRIMARY KEY, created_at TEXT NOT NULL, store_id TEXT,
                    category TEXT, status TEXT, priority INTEGER, data TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS idx_inc_created ON incidents(created_at);
                CREATE TABLE IF NOT EXISTS audit (
                    n INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, incident_id TEXT,
                    event TEXT NOT NULL, actor TEXT NOT NULL, detail TEXT);
                CREATE TABLE IF NOT EXISTS outbox (
                    n INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, incident_id TEXT,
                    kind TEXT, to_team TEXT, subject TEXT, body TEXT);
                """
            )

    # incidents -------------------------------------------------------
    def next_id(self):
        with self._lock:
            row = self._db.execute("SELECT COUNT(*) AS c FROM incidents").fetchone()
            return "INC-%05d" % (row["c"] + 1)

    def save(self, inc):
        with self._lock:
            self._db.execute(
                "INSERT OR REPLACE INTO incidents (id, created_at, store_id, category, status, priority, data) VALUES (?,?,?,?,?,?,?)",
                (inc["id"], inc["created_at"], inc.get("store_id"), inc["category"], inc["status"], inc["priority"], json.dumps(inc)),
            )
            self._db.commit()

    def get(self, incident_id):
        with self._lock:
            row = self._db.execute("SELECT data FROM incidents WHERE id=?", (incident_id,)).fetchone()
        return json.loads(row["data"]) if row else None

    def list(self, status=None, limit=300):
        sql, args = "SELECT data FROM incidents", []
        if status:
            sql += " WHERE status=?"
            args.append(status)
        sql += " ORDER BY priority ASC, created_at DESC LIMIT ?"
        args.append(limit)
        with self._lock:
            return [json.loads(r["data"]) for r in self._db.execute(sql, args).fetchall()]

    def since(self, ts_iso):
        with self._lock:
            rows = self._db.execute("SELECT data FROM incidents WHERE created_at>=? ORDER BY created_at", (ts_iso,)).fetchall()
        return [json.loads(r["data"]) for r in rows]

    def all(self):
        with self._lock:
            rows = self._db.execute("SELECT data FROM incidents ORDER BY created_at").fetchall()
        return [json.loads(r["data"]) for r in rows]

    def count(self):
        with self._lock:
            return self._db.execute("SELECT COUNT(*) AS c FROM incidents").fetchone()["c"]

    def clear(self):
        with self._lock:
            for table in ("incidents", "audit", "outbox"):
                self._db.execute(f"DELETE FROM {table}")
            self._db.commit()

    # audit + outbox --------------------------------------------------
    def audit(self, incident_id, event, actor, detail=None, now=None):
        with self._lock:
            self._db.execute(
                "INSERT INTO audit (ts, incident_id, event, actor, detail) VALUES (?,?,?,?,?)",
                (iso(now or utcnow()), incident_id, event, actor, json.dumps(detail or {})),
            )
            self._db.commit()

    def audit_for(self, incident_id):
        with self._lock:
            rows = self._db.execute("SELECT ts, event, actor, detail FROM audit WHERE incident_id=? ORDER BY n", (incident_id,)).fetchall()
        return [{"ts": r["ts"], "event": r["event"], "actor": r["actor"], "detail": json.loads(r["detail"])} for r in rows]

    def outbox_add(self, incident_id, kind, to_team, subject, body, now=None):
        with self._lock:
            self._db.execute(
                "INSERT INTO outbox (ts, incident_id, kind, to_team, subject, body) VALUES (?,?,?,?,?,?)",
                (iso(now or utcnow()), incident_id, kind, to_team, subject, body),
            )
            self._db.commit()

    def outbox_list(self, limit=100):
        with self._lock:
            rows = self._db.execute("SELECT * FROM outbox ORDER BY n DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]
