"""Run Karma: python3 -m karma"""

import argparse
import shutil
import subprocess
import threading
import webbrowser
from pathlib import Path

from . import sarvam, store
from .engine import Karma
from .server import Access, lan_address, make_server


def open_window(url):
    """A small window of its own where Chrome is installed, otherwise the default browser."""
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "brave-browser"):
        if shutil.which(name):
            subprocess.Popen([name, f"--app={url}", "--window-size=440,900"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            return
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
