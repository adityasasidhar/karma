"""Everything Karma remembers, in one SQLite file on this laptop."""

import json
import os
import sqlite3
import threading
import time
from pathlib import Path

EMPTY = {"folders": [], "started": False, "paused": False, "tasks": [], "messages": [], "suggestions": {}, "next": 1}


def home():
    return Path(os.environ.get("KARMA_HOME") or Path.home() / ".local" / "share" / "karma")


class Store:
    def __init__(self, folder=None):
        folder = Path(folder or home())
        folder.mkdir(parents=True, exist_ok=True)
        os.chmod(folder, 0o700)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(folder / "karma.db", check_same_thread=False)
        self.db.executescript(
            "create table if not exists state (id integer primary key, body text);"
            "create table if not exists snapshots (task text, path text, mtime integer, size integer, body text,"
            " primary key (task, path));"
            "create table if not exists sent (id integer primary key, at real, model text, what text, why text, body text);"
        )
        row = self.db.execute("select body from state where id = 1").fetchone()
        self.state = {**json.loads(json.dumps(EMPTY)), **(json.loads(row[0]) if row else {})}

    def save(self):
        with self.lock:
            self.db.execute("insert or replace into state values (1, ?)", (json.dumps(self.state),))
            self.db.commit()

    def new_id(self):
        with self.lock:
            self.state["next"] += 1
            return str(self.state["next"])

    def snapshot(self, task, files):
        with self.lock:
            self.db.execute("delete from snapshots where task = ?", (task,))
            self.db.executemany("insert into snapshots values (?, ?, ?, ?, ?)", [(task, *f) for f in files])
            self.db.commit()

    def remember(self, task, files):
        """Add files to a baseline without touching what it already holds."""
        with self.lock:
            self.db.executemany("insert or ignore into snapshots values (?, ?, ?, ?, ?)", [(task, *f) for f in files])
            self.db.commit()

    def snapshots(self, task):
        with self.lock:
            rows = self.db.execute("select path, mtime, size, body from snapshots where task = ?", (task,)).fetchall()
        return {path: (mtime, size, body) for path, mtime, size, body in rows}

    def forget(self, task):
        with self.lock:
            self.db.execute("delete from snapshots where task = ?", (task,))
            self.db.commit()

    def log_sent(self, model, what, why, body):
        with self.lock:
            self.db.execute("insert into sent (at, model, what, why, body) values (?, ?, ?, ?, ?)", (time.time(), model, what, why, body))
            self.db.commit()

    def sent(self, limit=30):
        with self.lock:
            rows = self.db.execute("select id, at, model, what, why, body from sent order by id desc limit ?", (limit,)).fetchall()
        return [dict(zip(("id", "at", "model", "what", "why", "body"), row)) for row in rows]
