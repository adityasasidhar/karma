"""Everything Karma remembers, in one SQLite file on this laptop."""

import hashlib
import json
import os
import sqlite3
import threading
import time
import zlib
from pathlib import Path

from . import files

EMPTY = {"folders": [], "started": False, "paused": False, "tasks": [], "messages": [], "suggestions": {}, "notify": True, "next": 1, "apps": {}, "lang": "en", "lang_picked": False,
         "brief": "08:00", "briefed": "", "briefed_at": 0.0, "introduced": False, "hushed": [], "known_due": {}, "log": [], "guide": False, "memory": [],
         "voice": {"name": "simran", "speed": "normal", "language": "auto", "hold": False, "last": "en-IN"}}


def home():
    return Path(os.environ.get("KARMA_HOME") or Path.home() / ".local" / "share" / "karma")


def key_of(text):
    return hashlib.sha256(text.encode()).hexdigest()


class Store:
    def __init__(self, folder=None):
        self.folder = folder = Path(folder or home())
        folder.mkdir(parents=True, exist_ok=True)
        os.chmod(folder, 0o700)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(folder / "karma.db", check_same_thread=False)
        self.db.executescript(
            "create table if not exists state (id integer primary key, body text);"
            "create table if not exists baseline (task text, path text, mtime integer, size integer, text text,"
            " primary key (task, path));"
            "create table if not exists texts (key text primary key, body blob);"
            "create table if not exists sent (id integer primary key, at real, model text, what text, why text, body text);"
        )
        row = self.db.execute("select body from state where id = 1").fetchone()
        self.upgrade()
        self.state = {**json.loads(json.dumps(EMPTY)), **(json.loads(row[0]) if row else {})}

    def close(self):
        """Waits for a save that's under way: closing the database in the middle of one crashes Python itself."""
        with self.lock:
            self.db.close()

    def save(self):
        with self.lock:
            self.db.execute("insert or replace into state values (1, ?)", (json.dumps(self.state),))
            self.db.commit()

    def new_id(self):
        with self.lock:
            self.state["next"] += 1
            return str(self.state["next"])

    def upgrade(self):
        """Carry over baselines from the first version, which kept a full copy of every file for every task."""
        if not self.db.execute("select 1 from sqlite_master where name = 'snapshots'").fetchone():
            return
        for task, path, mtime, size, body in self.db.execute("select task, path, mtime, size, body from snapshots").fetchall():
            self.db.execute("insert or ignore into baseline values (?, ?, ?, ?, ?)", (task, path, mtime, size, self.keep(body)))
        self.db.execute("drop table snapshots")
        self.db.commit()

    def keep(self, text):
        """Store a text once, however many tasks share it, and return its key. No key means it wasn't readable as text."""
        if text is None:
            return ""
        key = key_of(text)
        self.db.execute("insert or ignore into texts values (?, ?)", (key, zlib.compress(text.encode(), 1)))
        return key

    def remember(self, task, found):
        """Add files, path -> (mtime, size), to a task's baseline as they are now. What it already holds stays."""
        with self.lock:
            known = {row[:3]: row[3] for row in self.db.execute("select path, mtime, size, text from baseline")}
            for path, info in found.items():
                key = known.get((path, *info))
                if key is None:
                    key = self.keep(files.read_text(path))
                self.db.execute("insert or ignore into baseline values (?, ?, ?, ?, ?)", (task, path, *info, key))
            self.db.commit()

    def baseline(self, task):
        """What a task's files were at the start: path -> (mtime, size, key of the text)."""
        with self.lock:
            rows = self.db.execute("select path, mtime, size, text from baseline where task = ?", (task,)).fetchall()
        return {path: (mtime, size, key) for path, mtime, size, key in rows}

    def text(self, key):
        with self.lock:
            row = self.db.execute("select body from texts where key = ?", (key,)).fetchone()
        return zlib.decompress(row[0]).decode() if row else ""

    def forget(self, task):
        with self.lock:
            self.db.execute("delete from baseline where task = ?", (task,))
            self.db.execute("delete from texts where key not in (select text from baseline)")
            self.db.commit()

    def log_sent(self, model, what, why, body):
        with self.lock:
            row = self.db.execute("insert into sent (at, model, what, why, body) values (?, ?, ?, ?, ?)", (time.time(), model, what, why, body)).lastrowid
            self.db.commit()
            return row

    def add_to_sent(self, row, more):
        """A conversation is one entry that grows."""
        with self.lock:
            self.db.execute("update sent set body = body || ? where id = ?", (more, row))
            self.db.commit()

    def sent(self, limit=30):
        with self.lock:
            rows = self.db.execute("select id, at, model, what, why, body from sent order by id desc limit ?", (limit,)).fetchall()
        return [dict(zip(("id", "at", "model", "what", "why", "body"), row)) for row in rows]
