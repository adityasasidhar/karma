"""Run Karma: python3 -m karma"""

import argparse
import os
import shutil
import subprocess
import threading
import time
import webbrowser
from pathlib import Path

from . import desktop, sarvam, store
from .engine import Karma
from .server import Access, lan_address, make_server


def app_browsers():
    """Browsers that can give a page its own window, wherever Linux, macOS and Windows keep them."""
    names = "google-chrome google-chrome-stable chromium chromium-browser microsoft-edge brave-browser chrome msedge".split()
    places = [shutil.which(name) for name in names]
    for apps in (Path("/Applications"), Path.home() / "Applications"):
        places += [apps / f"{app}.app" / "Contents" / "MacOS" / app for app in ("Google Chrome", "Chromium", "Microsoft Edge", "Brave Browser")]
    for programs in filter(None, map(os.environ.get, ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"))):
        places += [Path(programs, app) for app in ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe", "BraveSoftware/Brave-Browser/Application/brave.exe")]
    return [str(place) for place in places if place and Path(place).is_file()]


def open_window(url):
    """A window of its own where such a browser is installed, otherwise the default browser."""
    for browser in app_browsers():
        try:
            subprocess.Popen([browser, f"--app={url}", "--window-size=1280,840"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            return
        except OSError:
            continue
    webbrowser.open(url)


def show_links(port, phone, new_code, window, say):
    here = f"http://localhost:{port}/pair?code={new_code()}"
    say(f"  This laptop: {here}")
    if phone:
        address = lan_address()
        if address:
            say(f"  Your phone:  http://{address}:{port}/pair?code={new_code()}")
            say("  Same Wi-Fi only, and use a network you trust: the connection isn't encrypted. Links work once, for 10 minutes.")
        else:
            say("  I couldn't find a Wi-Fi address for your phone.")
    if window:
        open_window(here)


def main():
    parser = argparse.ArgumentParser(prog="karma", description="The to-do list you never have to update.")
    parser.add_argument("--port", type=int, help="the port to use (default 4747, or the next one that's free)")
    parser.add_argument("--phone", action="store_true", help="also let a phone on the same Wi-Fi connect")
    parser.add_argument("--no-window", action="store_true", help="don't open a window")
    parser.add_argument("--install", action="store_true", help="add Karma to your apps, so an icon opens it")
    parser.add_argument("--uninstall", action="store_true", help="take that icon away again")
    parser.add_argument("--app", action="store_true", help=argparse.SUPPRESS)  # how the icon starts it
    args = parser.parse_args()

    if args.install or args.uninstall:
        try:
            if args.uninstall:
                print("Karma's icon is gone. Your tasks are still there." if desktop.remove() else "Karma had no icon.")
            else:
                print(f"Karma is now one of your apps: {desktop.install()}\nOpen it like any other. If you move this folder, run this again.")
                if os.environ.get("KARMA_HOME"):
                    print("The icon uses Karma's usual data folder, not your KARMA_HOME.")
        except (OSError, subprocess.SubprocessError) as error:
            parser.exit(1, f"That didn't work: {error}\n")
        return

    say = (lambda *words: None) if args.app else print
    deadline = time.monotonic() + 20
    while True:  # the icon may have been clicked twice, or Karma may be on its way out
        if open_running(args, parser, say):
            return
        if lock := desktop.only_one():
            break
        if time.monotonic() > deadline:
            parser.exit(1, "Another Karma is running on the same data, but it doesn't answer. Stop it, then try again.\n")
        time.sleep(0.25)
    if args.app:
        desktop.settle_in()
    sarvam.load_env(store.home() / ".env")
    sarvam.load_env(Path.cwd() / ".env")

    karma = Karma(store.Store())
    access = Access()
    for port in [args.port] if args.port else range(4747, 4757):
        try:
            server = make_server(karma, access, "0.0.0.0" if args.phone else "127.0.0.1", port)
            break
        except OSError:
            continue
    else:
        parser.exit(1, f"Port {port} is busy. Try another one with --port.\n")
    desktop.note_port(port)

    threading.Thread(target=karma.run, daemon=True).start()
    say("Karma is running. Press Ctrl+C to stop.")
    show_links(port, args.phone, access.new_code, not args.no_window, say)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        say("\nStopped.")
    finally:
        desktop.forget_port()
        karma.stop.set()
        karma.store.save()
        lock.close()


def open_running(args, parser, say):
    """Two copies on the same data would undo each other's work, so a second start opens the first one's window."""
    there = desktop.running()
    if not there:
        return False
    if args.phone and not there["phone"]:
        parser.exit(1, "Karma is already running, but not for phones. In its window, choose Quit Karma, which is under Watching if the window is narrow. Then run this again.\n")
    say("Karma is already running.")
    codes = iter([there["code"]])
    show_links(there["port"], there["phone"], lambda: next(codes, None) or desktop.running()["code"], not args.no_window, say)
    return True


if __name__ == "__main__":
    main()
