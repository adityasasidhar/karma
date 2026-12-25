"""Desktop notifications, sent with what each system already has, so there's nothing to install."""

import functools
import html
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

ICON = Path(__file__).parent / "web" / "icon-192.png"
APPLE = b"on run argv\ndisplay notification (item 2 of argv) with title (item 1 of argv)\nend run\n"
# Windows ties a toast to an installed app, so this borrows PowerShell's own entry. Where toasts aren't available, a tray balloon does.
WINDOWS = r"""
$ErrorActionPreference = 'Stop'
try {
  [void][Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
  $toast = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
  $lines = $toast.GetElementsByTagName('text')
  [void]$lines.Item(0).AppendChild($toast.CreateTextNode($env:KARMA_TITLE))
  [void]$lines.Item(1).AppendChild($toast.CreateTextNode($env:KARMA_BODY))
  $app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
  [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show([Windows.UI.Notifications.ToastNotification]::new($toast))
} catch {
  Add-Type -AssemblyName System.Windows.Forms, System.Drawing
  $icon = New-Object System.Windows.Forms.NotifyIcon
  $icon.Icon = [System.Drawing.SystemIcons]::Information
  $icon.Visible = $true
  $icon.ShowBalloonTip(8000, $env:KARMA_TITLE, $env:KARMA_BODY, 'Info')
  Start-Sleep 8
  $icon.Dispose()
}
"""


@functools.cache
def tool():
    """The program that shows notifications here, or None."""
    return shutil.which({"darwin": "osascript", "win32": "powershell"}.get(sys.platform, "notify-send"))


def able():
    return tool() is not None


def command(title, body):
    """What to run, what to add to its environment, and what to feed it. The words are always passed as data, never as part of a script."""
    if sys.platform == "darwin":
        return [tool(), "-", title, body], {}, APPLE  # after "-", even a title like "-e ..." is only a word
    if sys.platform == "win32":
        return [tool(), "-NoProfile", "-NonInteractive", "-Command", WINDOWS], {"KARMA_TITLE": title, "KARMA_BODY": body}, b""
    return [tool(), "--app-name=Karma", f"--icon={ICON}", "--", title, html.escape(body, quote=False)], {}, b""


def tidy(text, limit):
    text = " ".join(text.replace("\0", " ").split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "\u2026"


def deliver(title, body):
    """Show one notification. True when the system took it."""
    if not able():
        return False
    words, extra, script = command(tidy(title, 80), tidy(body, 220) or "Karma")
    try:
        done = subprocess.run(
            words, env={**os.environ, **extra}, input=script, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return done.returncode == 0


def send(title, body):
    """Show one without making Karma wait for it."""
    threading.Thread(target=deliver, args=(title, body), daemon=True).start()
