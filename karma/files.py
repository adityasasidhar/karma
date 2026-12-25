"""What Karma may look at on disk, and how it reads it."""

import fnmatch
import os
import re
import stat
import subprocess
import sys
from collections import deque, namedtuple
from pathlib import Path

SKIP_DIRS = {"node_modules", "__pycache__", "venv", "env", "dist", "build", "target", "site-packages", "vendor"}
SECRET_NAMES = ["*.pem", "*.key", "*.p12", "*.pfx", "id_rsa*", "id_ed25519*", "*token*", "*secret*", "*credential*", "*password*", "*.kdbx"]
DOCUMENTS = {".md", ".markdown", ".txt", ".tex", ".rst", ".pdf", ".doc", ".docx", ".odt", ".rtf", ".ppt", ".pptx", ".odp", ".xls", ".xlsx", ".ods", ".csv", ".png", ".jpg", ".jpeg"}
MAX_FILES = 20_000  # followed in one picked folder; past this the deepest are left out, and the user is told
MAX_BYTES = 200_000

STOP_WORDS = set(
    "the a an my our your this that and or of to in on for with from is are be it its do done make finish complete "
    "update write fix add new work before after by at need have should all some file files".split()
)
VAGUE = set(  # how many, when, and what to do with it. None of these is a reason to pick a file on its own
    "one two three four five six seven eight nine ten first second third number today tomorrow tonight please think want like "
    "apply submit send create build prepare read study learn check run get put use ask look try start keep open close clean call buy push commit merge".split()
)


SECRET = re.compile("|".join(fnmatch.translate(pattern) for pattern in SECRET_NAMES))
JUNCTION = 0xA0000003  # the Windows link that isn't reported as a symlink

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # without it, every command flashes a console on Windows when Karma runs without one

Walk = namedtuple("Walk", "files repos full")


def is_secret(name):
    return bool(SECRET.match(name.lower()))


def is_marked(info):
    """Hidden by a flag instead of a leading dot, as Windows does with AppData and macOS with Library. Also Windows junctions."""
    return bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_HIDDEN
        or getattr(info, "st_flags", 0) & stat.UF_HIDDEN
        or getattr(info, "st_reparse_tag", 0) == JUNCTION
    )


def home():
    return Path.home().resolve()  # some systems keep the home folder behind a link


def nice(path):
    """A path as people read it: ~/notes/plan.md, with forward slashes on every system."""
    path = Path(path)
    return ("~/" + path.relative_to(home()).as_posix()).removesuffix("/.") if path.is_relative_to(home()) else path.as_posix()


def off_limits(path):
    """Whole disks, the home folder and what holds it, and anything hidden can't be picked."""
    path, base = Path(path), home()
    if path == base or path in base.parents or path == path.parent:
        return True
    mine = path.is_relative_to(base)
    if any(part.startswith(".") for part in (path.relative_to(base) if mine else path).parts):
        return True
    # Outside home the flag means little: macOS sets it on /Volumes, where external drives are.
    return mine and any(is_marked(os.stat(p)) for p in (path, *path.parents) if p != base and p.is_relative_to(base))


def visible(folder):
    """What's in one folder, in name order, as (entry, info). Links and hidden items are left out, except .git."""
    try:
        with os.scandir(folder) as entries:
            entries = sorted(entries, key=lambda e: e.name)
    except OSError:
        return
    for entry in entries:
        try:
            if entry.is_symlink() or (entry.name.startswith(".") and entry.name != ".git"):
                continue
            info = entry.stat(follow_symlinks=False)
        except OSError:
            continue
        if entry.name == ".git" or not is_marked(info):
            yield entry, info


def subfolders(folder):
    return [e for e, info in visible(folder) if stat.S_ISDIR(info.st_mode) and e.name != ".git" and e.name not in SKIP_DIRS]


def walk(root, deep=True):
    """Every visible file under root as path -> (mtime, size), and every git repository.

    Goes level by level in name order, so the result is the same on any disk and a limit only ever costs the deepest files.
    """
    found, repos, queue = {}, [], deque([str(root)])
    while queue:
        folder = queue.popleft()
        for entry, info in visible(folder):
            if entry.name == ".git":
                repos.append(folder)
            elif stat.S_ISDIR(info.st_mode):
                if deep and entry.name not in SKIP_DIRS:
                    queue.append(entry.path)
            elif stat.S_ISREG(info.st_mode) and not is_secret(entry.name):
                if len(found) >= MAX_FILES:
                    return Walk(found, repos, True)
                found[entry.path] = (info.st_mtime_ns, info.st_size)
    return Walk(found, repos, False)


def read_text(path):
    """The file's text, or None when it's binary, too large or gone."""
    try:
        if os.path.getsize(path) > MAX_BYTES:
            return None
        with open(path, "rb") as file:
            data = file.read(4096)
            if b"\0" in data:
                return None
            data += file.read()
    except OSError:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def opens(path):
    """Whether a file can be shown in its usual app. Only documents: opening a script could run it."""
    return Path(path).suffix.lower() in DOCUMENTS and os.path.isfile(path)


def show(path):
    """Open a document the way a double click does. True when the system took it."""
    try:
        if sys.platform == "win32":
            os.startfile(path)
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        return False
    return True


def words(text):
    return {w for w in re.findall(r"[a-z0-9]{3,}", text.lower()) if w not in STOP_WORDS}


def singular(word):
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    return re.sub(r"(?<=x|z)es$|(?<=ch|sh|ss)es$|(?<=[^s])s$", "", word) if len(word) > 3 else word


def terms(text):
    """The words of a task or a file name -> how much sharing one says. LabReport2.docx has lab and report in it, and "lab report" has labreport."""
    parts = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", text)
    parts = re.findall(r"[a-z]+|[0-9]+", parts.lower())
    found = {singular(a + b): 2 for a, b in zip(parts, parts[1:]) if {a, b} - STOP_WORDS and len(a + b) > 2}
    return found | {singular(w): 1 for w in words(text) | words(" ".join(parts))}


def best_matches(text, paths, limit=3):
    """Paths whose names share whole words with the task. Runs locally; no names leave the laptop."""
    wanted, scored = terms(text), []
    for path in paths:
        shared = wanted.keys() & terms(Path(path).stem).keys()
        if shared - VAGUE:
            folder = wanted.keys() & terms(Path(path).parent.name).keys()
            scored.append((3 * sum(wanted[w] for w in shared) + len(folder), os.path.getmtime(path) if os.path.exists(path) else 0, path))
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
            # These two settings can start other programs, and a repository someone else made could set them.
            ["git", "-c", "core.fsmonitor=false", "-c", "log.showSignature=false", "-C", root, *args],
            capture_output=True, encoding="utf-8", errors="replace", timeout=10, creationflags=NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


def _git_records(root):
    """Marks that move whenever a repository gets a commit or changes branch. Reading them is far cheaper than running git."""
    folder = Path(root, ".git")
    if folder.is_file():  # worktrees and submodules keep their records elsewhere
        folder = Path(root, (read_text(folder) or "").removeprefix("gitdir:").strip())
    marks = []
    for name in ("HEAD", "logs/HEAD", "index", "COMMIT_EDITMSG", "packed-refs", "reftable/tables.list"):
        try:
            info = os.stat(folder / name)
            marks.append((info.st_mtime_ns, info.st_size))
        except OSError:
            marks.append(None)
    return marks


_heads = {}  # repository -> (its records, the commit it was on)


def git_head(root):
    """The commit a repository is on. Git is only run again after the repository's records have moved."""
    marks = _git_records(root)
    if root not in _heads or _heads[root][0] != marks:
        _heads[root] = (marks, _git(root, "rev-parse", "HEAD"))
    return _heads[root][1]


def commits_since(root, head, when):
    """Commits made after `when` that weren't there at `head`. Old ones that arrive with a clone or a branch don't count."""
    return _git(root, "log", "--format=%h %s", "-n", "20", f"--max-age={int(when)}", *([f"{head}..HEAD"] if head else []))
