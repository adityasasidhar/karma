"""Karma as a desktop app: an icon that opens it without a terminal, and only one copy at a time."""

import http.client
import json
import os
import plistlib
import re
import shlex
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path

from . import store
from .server import proof

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None
    import msvcrt

ROOT = Path(__file__).resolve().parent.parent  # python -m karma is run from here, so a cloned copy works too
WEB = ROOT / "karma" / "web"
ABOUT = "The to-do list you never have to update"
QUIETLY = "--app --no-window"  # how it starts at login: at work, but out of the way
SHORTCUT = """
$ErrorActionPreference = 'Stop'
$link = (New-Object -ComObject WScript.Shell).CreateShortcut($env:KARMA_LINK)
$link.TargetPath = $env:KARMA_PYTHON
$link.Arguments = $env:KARMA_ARGS
$link.WorkingDirectory = $env:KARMA_ROOT
$link.IconLocation = $env:KARMA_ICON
$link.Description = $env:KARMA_ABOUT
$link.Save()
"""


def place():
    """Where this system keeps the icon for an app of one user."""
    if sys.platform == "darwin":
        return Path.home() / "Applications" / "Karma.app"
    if sys.platform == "win32":
        return Path(os.environ["APPDATA"], "Microsoft", "Windows", "Start Menu", "Programs", "Karma.lnk")
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share", "applications", "karma.desktop")


def login_place():
    """Where this system keeps what starts when the user logs in."""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "LaunchAgents" / "app.karma.local.plist"
    if sys.platform == "win32":
        return Path(os.environ["APPDATA"], "Microsoft", "Windows", "Start Menu", "Programs", "Startup", "Karma.lnk")
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config", "autostart", "karma.desktop")


def starts_at_login():
    return login_place().exists()


def start_at_login(on):
    """Start Karma quietly, without its window, whenever the user logs in. Or stop doing that."""
    there = login_place()
    if not on:
        there.unlink(missing_ok=True)
        return
    there.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform == "darwin":
        with open(there, "wb") as file:
            plistlib.dump({"Label": "app.karma.local", "ProgramArguments": [sys.executable, "-m", "karma", *QUIETLY.split()], "WorkingDirectory": str(ROOT), "RunAtLoad": True}, file)
    else:
        (windows if sys.platform == "win32" else linux)(there, QUIETLY)


def install():
    """Add the icon, or bring it up to date. Returns where it is."""
    there = place()
    there.parent.mkdir(parents=True, exist_ok=True)
    {"darwin": mac, "win32": windows}.get(sys.platform, linux)(there)
    return there


def remove():
    """Take the icon away again. Tasks and settings stay. True when there was one."""
    start_at_login(False)
    there = place()
    found = there.exists()
    if there.is_dir():
        shutil.rmtree(there)
    else:
        there.unlink(missing_ok=True)
    return found


def linux(there, how="--app"):
    def quoted(word):
        return '"' + re.sub(r'(["`$\\])', r"\\\1", word).replace("%", "%%") + '"'

    def text(value):
        return value.replace("\\", "\\\\")

    there.write_text("\n".join([
        "[Desktop Entry]", "Type=Application", "Name=Karma", f"Comment={ABOUT}",
        f"Exec={text(quoted(sys.executable))} -m karma {how}", f"Path={text(str(ROOT))}", f"Icon={text(str(WEB / 'icon-512.png'))}",
        "Terminal=false", "Categories=Office;ProjectManagement;", "Keywords=todo;tasks;to-do;",
        "StartupWMClass=chrome-localhost__pair-Default",  # what Chrome calls Karma's window, so the dock shows it under this icon
    ]) + "\n", encoding="utf-8")


def mac(there):
    """A small app that starts Karma and ends at once. If it stayed open, macOS would answer the next click by doing nothing."""
    program, looks = there / "Contents" / "MacOS" / "Karma", there / "Contents" / "Resources" / "karma.icns"
    program.parent.mkdir(parents=True, exist_ok=True)
    looks.parent.mkdir(exist_ok=True)
    program.write_text(f"#!/bin/sh\ncd {shlex.quote(str(ROOT))} && nohup {shlex.quote(sys.executable)} -m karma --app >/dev/null 2>&1 &\n", encoding="utf-8")
    program.chmod(0o755)
    picture = (WEB / "icon-512.png").read_bytes()
    looks.write_bytes(b"icns" + struct.pack(">I", len(picture) + 16) + b"ic09" + struct.pack(">I", len(picture) + 8) + picture)
    with open(there / "Contents" / "Info.plist", "wb") as file:
        plistlib.dump({"CFBundleName": "Karma", "CFBundleIdentifier": "app.karma.local", "CFBundleExecutable": "Karma", "CFBundleIconFile": "karma",
                       "CFBundlePackageType": "APPL", "CFBundleVersion": "1", "CFBundleShortVersionString": "1.0", "LSUIElement": True}, file)


def windows(there, how="--app"):
    """A Start menu shortcut. The values travel as data, never as part of the script."""
    picture, icon = (WEB / "icon-192.png").read_bytes(), store.home() / "karma.ico"
    icon.parent.mkdir(parents=True, exist_ok=True)
    icon.write_bytes(struct.pack("<3H4B2H2I", 0, 1, 1, 192, 192, 0, 0, 1, 32, len(picture), 22) + picture)
    silent = Path(sys.executable).with_name("pythonw.exe")  # the Python that opens no console
    given = {"KARMA_LINK": there, "KARMA_PYTHON": silent if silent.exists() else sys.executable, "KARMA_ROOT": ROOT, "KARMA_ICON": icon, "KARMA_ABOUT": ABOUT, "KARMA_ARGS": f"-m karma {how}"}
    done = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", SHORTCUT], env={**os.environ, **{k: str(v) for k, v in given.items()}},
                          capture_output=True, encoding="utf-8", errors="replace", timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if done.returncode:
        raise OSError(done.stderr.strip() or "Windows didn't make the shortcut.")


def settle_in():
    """What a terminal would have given Karma: git and gh on the PATH, and somewhere to put errors."""
    usual = [Path(sys.executable).parent, "/opt/homebrew/bin", "/usr/local/bin", "/home/linuxbrew/.linuxbrew/bin", Path.home() / ".local" / "bin"]
    now = [folder for folder in os.environ.get("PATH", "").split(os.pathsep) if folder]
    os.environ["PATH"] = os.pathsep.join(dict.fromkeys([*now, *(str(folder) for folder in usual if os.path.isdir(folder))]))
    store.home().mkdir(parents=True, exist_ok=True)
    sys.stdout = sys.stderr = open(store.home() / "karma.log", "w", encoding="utf-8", buffering=1)


def only_one():
    """Takes the data folder for this process, or returns None while another Karma has it. The system lets go of it when the process ends, however it ends."""
    store.home().mkdir(parents=True, exist_ok=True)
    lock = open(store.home() / "lock", "a+b")
    try:
        if fcntl:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        else:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    except (BlockingIOError, PermissionError):
        lock.close()
        return None
    except OSError:
        pass  # a disk that knows no locks: go without
    return lock


def note_port(port):
    """Lets the next start find this one."""
    (store.home() / "port").write_text(str(port))


def forget_port():
    (store.home() / "port").unlink(missing_ok=True)


def running():
    """The Karma that already runs on the same data, as {port, code, phone} with a fresh code to open it, or None."""
    try:
        port, secret = int((store.home() / "port").read_text()), (store.home() / "device.key").read_text().strip()
    except (OSError, ValueError):
        return None
    talk = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        talk.request("POST", "/api/open", headers={"X-Karma": proof(secret, int(time.time()))})  # not the secret itself: another program may have the port now
        reply = talk.getresponse()
        said = json.loads(reply.read())
        return {"port": port, "code": str(said["code"]), "phone": bool(said["phone"])} if reply.status == 200 else None
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError):
        return None
    finally:
        talk.close()
