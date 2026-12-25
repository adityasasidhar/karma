"""Run Karma: python3 -m karma"""

import argparse
import os
import shutil
import subprocess
import threading
import webbrowser
from pathlib import Path

from . import sarvam, store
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
    """A small window of its own where such a browser is installed, otherwise the default browser."""
    for browser in app_browsers():
        try:
            subprocess.Popen([browser, f"--app={url}", "--window-size=440,900"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            return
        except OSError:
            continue
    webbrowser.open(url)


def main():
    parser = argparse.ArgumentParser(prog="karma", description="The to-do list you never have to update.")
    parser.add_argument("--port", type=int, default=4747)
    parser.add_argument("--phone", action="store_true", help="also let a phone on the same Wi-Fi connect")
    parser.add_argument("--no-window", action="store_true", help="don't open a window")
    args = parser.parse_args()

    sarvam.load_env(store.home() / ".env")
    sarvam.load_env(Path.cwd() / ".env")

    karma = Karma(store.Store())
    access = Access()
    try:
        server = make_server(karma, access, "0.0.0.0" if args.phone else "127.0.0.1", args.port)
    except OSError:
        parser.exit(1, f"Port {args.port} is busy. Karma may already be running. Try --port {args.port + 1}.\n")

    threading.Thread(target=karma.run, daemon=True).start()
    here = f"http://localhost:{args.port}/pair?code={access.new_code()}"
    print("Karma is running. Press Ctrl+C to stop.")
    print(f"  This laptop: {here}")
    if args.phone:
        address = lan_address()
        if address:
            print(f"  Your phone:  http://{address}:{args.port}/pair?code={access.new_code()}")
            print("  Same Wi-Fi only, and use a network you trust: the connection isn't encrypted. Links work once, for 10 minutes.")
        else:
            print("  I couldn't find a Wi-Fi address for your phone.")
    if not args.no_window:
        open_window(here)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        karma.stop.set()
        karma.store.save()


if __name__ == "__main__":
    main()
