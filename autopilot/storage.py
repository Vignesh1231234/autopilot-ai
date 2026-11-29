from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
import json
import sqlite3


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def uid():
    return uuid4().hex


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


class Store:
    def __init__(self, root: Path):
        self.root = root
        root.mkdir(parents=True, exist_ok=True)
        self.workspace = root / "workspace"
        self.artifacts = root / "artifacts"
        self.imports = root / "imports"
        for location in (self.artifacts, self.imports, *(self.workspace / name for name in ("Inbox", "Projects", "Notes"))):
            location.mkdir(parents=True, exist_ok=True)
        self.database = root / "autopilot.sqlite3"
        with closing(self.connect()) as db, db:
            db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS tasks(
                id TEXT PRIMARY KEY, title TEXT NOT NULL, prompt TEXT NOT NULL, plan TEXT NOT NULL,
                digest TEXT NOT NULL, mode TEXT NOT NULL, source TEXT NOT NULL,
                usage TEXT, state TEXT NOT NULL, created TEXT NOT NULL, started TEXT, ended TEXT, error TEXT);
            CREATE TABLE IF NOT EXISTS events(
                id INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT REFERENCES tasks(id),
                type TEXT NOT NULL, message TEXT NOT NULL, details TEXT NOT NULL, created TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS events_task ON events(task_id, id);
            CREATE TABLE IF NOT EXISTS workflows(
                id TEXT PRIMARY KEY, name TEXT NOT NULL, plan TEXT NOT NULL, trusted INTEGER NOT NULL, created TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS settings(id TEXT PRIMARY KEY, body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS attachments(id TEXT PRIMARY KEY, name TEXT NOT NULL, size INTEGER NOT NULL,
                created TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS memory(id TEXT PRIMARY KEY, title TEXT NOT NULL, text TEXT NOT NULL, created TEXT NOT NULL);
            """)
            db.execute(
                "UPDATE tasks SET state = 'stopped', ended = ?, error = 'Companion restarted during execution.' "
                "WHERE state IN ('running','paused')", (utc(),)
            )

    def connect(self):
        db = sqlite3.connect(self.database, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def query(self, sql, params=(), one=False):
        with closing(self.connect()) as db:
            result = db.execute(sql, params)
            if one:
                row = result.fetchone()
                return dict(row) if row else None
            return [dict(row) for row in result]

    def write(self, sql, params=()):
        with closing(self.connect()) as db, db:
            result = db.execute(sql, params)
            return result.rowcount

    def settings(self, key, default=None):
        result = self.query("SELECT body FROM settings WHERE id=?", (key,), one=True)
        return json.loads(result["body"]) if result else default

    def put_settings(self, key, value):
        self.write(
            "INSERT INTO settings VALUES(?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body",
            (key, encode(value)),
        )

    @staticmethod
    def task_row(row):
        if row:
            row["plan"] = json.loads(row["plan"])
            row["usage"] = json.loads(row["usage"]) if row["usage"] else None
        return row

    def tasks(self):
        rows = self.query("SELECT * FROM tasks ORDER BY created DESC LIMIT 100")
        return [self.task_row(row) for row in rows]

    def task(self, identifier):
        return self.task_row(self.query("SELECT * FROM tasks WHERE id=?", (identifier,), one=True))

    def events(self, identifier, after=0, limit=2500):
        rows = self.query(
            "SELECT * FROM events WHERE task_id=? AND id>? ORDER BY id LIMIT ?", (identifier, after, limit)
        )
        for row in rows:
            row["details"] = json.loads(row["details"])
        return rows

    def event(self, identifier, event_type, message, details):
        self.write(
            "INSERT INTO events(task_id,type,message,details,created) VALUES(?,?,?,?,?)",
            (identifier, event_type, message, encode(details), utc()),
        )

    @staticmethod
    def workflow_row(row):
        if row:
            row["plan"] = json.loads(row["plan"])
            row["trusted"] = bool(row["trusted"])
        return row

    def workflows(self):
        return [self.workflow_row(row) for row in self.query("SELECT * FROM workflows ORDER BY created DESC LIMIT 100")]

    def workflow(self, identifier):
        return self.workflow_row(self.query("SELECT * FROM workflows WHERE id=?", (identifier,), one=True))
