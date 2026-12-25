"""What Karma may look at on disk, and how it reads it."""

import fnmatch
import os
import re
import subprocess
from pathlib import Path

SKIP_DIRS = {"node_modules", "__pycache__", "venv", "env", "dist", "build", "target", "site-packages", "vendor"}
SECRET_NAMES = ["*.pem", "*.key", "*.p12", "*.pfx", "id_rsa*", "id_ed25519*", "*token*", "*secret*", "*credential*", "*password*", "*.kdbx"]
MAX_FILES = 3000
MAX_BYTES = 200_000

STOP_WORDS = set(
    "the a an my our your this that and or of to in on for with from is are be it its do done make finish complete "
    "update write fix add new work before after by at need have should all some file files".split()
)


def is_secret(name):
    low = name.lower()
    return any(fnmatch.fnmatch(low, pattern) for pattern in SECRET_NAMES)


def scan(root):
    """Map every visible file under root to (mtime, size). Links, hidden files and secrets are skipped."""
    found, stack = {}, [str(root)]
    while stack and len(found) < MAX_FILES:
        try:
            entries = list(os.scandir(stack.pop()))
        except OSError:
            continue
        for entry in entries:
            if entry.name.startswith(".") or entry.is_symlink():
                continue
            try:
                if entry.is_dir():
                    if entry.name not in SKIP_DIRS:
                        stack.append(entry.path)
                elif entry.is_file() and not is_secret(entry.name) and len(found) < MAX_FILES:
                    info = entry.stat()
                    found[entry.path] = (info.st_mtime_ns, info.st_size)
            except OSError:
                continue
    return found


def read_text(path):
    """The file's text, or None when it's binary, too large or gone."""
    try:
        if os.path.getsize(path) > MAX_BYTES:
            return None
        data = Path(path).read_bytes()
    except OSError:
        return None
    if b"\0" in data[:4096]:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def words(text):
    return {w for w in re.findall(r"[a-z0-9]{3,}", text.lower()) if w not in STOP_WORDS}


def best_matches(text, paths, limit=3):
    """Paths whose names share words with the task. Runs locally; no names leave the laptop."""
    wanted, scored = words(text), []
    for path in paths:
        stem = words(Path(path).stem)
        folder = words(Path(path).parent.name)
        score = 3 * sum(any(w in s or s in w for s in stem) for w in wanted) + sum(w in folder for w in wanted)
        if score >= 3:
            scored.append((score, os.path.getmtime(path) if os.path.exists(path) else 0, path))
    return [path for _, _, path in sorted(scored, reverse=True)[:limit]]


def git_root(path, within):
    """The repository that holds path, if it lies inside the folder the user allowed."""
    here, limit = Path(path), Path(within)
    here = here if here.is_dir() else here.parent
    while here == limit or limit in here.parents:
        if (here / ".git").exists():
            return str(here)
        here = here.parent
    return None


def _git(root, *args):
    try:
        done = subprocess.run(
            ["git", "-c", "core.fsmonitor=false", "-C", root, *args], capture_output=True, text=True, timeout=10
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


def git_head(root):
    return _git(root, "rev-parse", "HEAD")


def commits_since(root, head):
    if not head:
        return _git(root, "log", "--format=%h %s", "-n", "20")
    return _git(root, "log", "--format=%h %s", "-n", "20", f"{head}..HEAD")
