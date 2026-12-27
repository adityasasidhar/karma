"""A small web server for Karma's own screen. Only devices you paired can use it."""

import hmac
import json
import os
import secrets
import socket
import socketserver
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import files, sarvam, store, ws
from .ahead import from_day
from .engine import Problem
from .i18n import t
from .live import Live

WEB = Path(__file__).parent / "web"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".svg": "image/svg+xml", ".woff2": "font/woff2", ".webmanifest": "application/manifest+json", ".png": "image/png", ".json": "application/json"}
MAX_BODY = 12_000_000
PAIR_SECONDS = 600
PROOF_SECONDS = 60


def lan_address():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))  # picks a network card; nothing is sent
            return probe.getsockname()[0]
        except OSError:
            return None


def proof(secret, moment):
    """Shows that whoever asks can read the secret, without telling it."""
    return f"{moment}.{hmac.new(secret.encode(), f'open {moment}'.encode(), 'sha256').hexdigest()}"


class Access:
    """One lasting secret for paired devices, and short single-use codes to pair a new one."""

    def __init__(self):
        path = store.home() / "device.key"
        if not path.exists():
            path.touch(mode=0o600)
            path.write_text(secrets.token_urlsafe(32))
        self.secret = path.read_text().strip()
        self.codes = {}

    def new_code(self):
        code = secrets.token_urlsafe(16)
        self.codes[code] = time.time() + PAIR_SECONDS
        return code

    def redeem(self, code):
        return self.codes.pop(code, 0) > time.time()

    def proves(self, given):
        moment = given.partition(".")[0]
        return moment.isdecimal() and abs(time.time() - int(moment)) < PROOF_SECONDS and hmac.compare_digest(given.encode(), proof(self.secret, moment).encode())

    def allows(self, cookie):
        for part in (cookie or "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == "karma" and hmac.compare_digest(value.encode(), self.secret.encode()):
                return True
        return False


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"  # on Windows this would let two programs have the same port

    def server_bind(self):
        socketserver.TCPServer.server_bind(self)  # HTTPServer's own also looks up this computer's name, which can take seconds on a Mac
        self.server_name, self.server_port = self.server_address[:2]

    def handle_error(self, request, client_address):
        if not isinstance(sys.exception(), ConnectionError):  # a browser that hangs up early is nothing to report
            super().handle_error(request, client_address)


def make_server(karma, access, host="127.0.0.1", port=4747):
    from . import desktop  # here, because it needs this module itself
    names = {f"127.0.0.1:{port}", f"localhost:{port}"}
    if host != "127.0.0.1" and lan_address():
        names.add(f"{lan_address()}:{port}")

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "Karma"
        sys_version = ""

        def log_message(self, *args):
            pass

        def reply(self, status, body=b"", kind="application/json", extra=()):
            if not isinstance(body, bytes):
                body = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            for name, value in extra:
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def refuse(self, status, text):
            self.close_connection = True
            self.reply(status, {"error": text}, extra=[("Connection", "close")])

        def known_host(self):
            # Stops other websites from reaching Karma through DNS tricks.
            return self.headers.get("Host", "") in names

        def is_local(self):
            return self.client_address[0] == "127.0.0.1"

        def do_GET(self):
            if not self.known_host():
                return self.refuse(403, t("Open Karma at the address it printed."))
            url = urlsplit(self.path)
            query = {k: v[0] for k, v in parse_qs(url.query).items()}
            if url.path == "/pair":
                if not access.redeem(query.get("code", "")):
                    return self.reply(403, b"This link has expired. Run karma again for a new one.", "text/plain; charset=utf-8")
                cookie = f"karma={access.secret}; Path=/; HttpOnly; SameSite=Strict; Max-Age=31536000"
                # A page, not a redirect: strict cookies aren't sent on a redirect that began elsewhere.
                page = b'<!doctype html><meta http-equiv="refresh" content="0;url=/"><title>Karma</title>'
                return self.reply(200, page, TYPES[".html"], [("Set-Cookie", cookie)])
            if not url.path.startswith("/api/"):
                return self.static(url.path)
            if not access.allows(self.headers.get("Cookie")):
                return self.refuse(401, t("This device isn't paired with Karma yet."))
            if url.path == "/api/state":
                since = int(query["since"]) if query.get("since", "").isdigit() else 0
                with karma.changed:
                    karma.changed.wait_for(lambda: karma.version != since, timeout=20)
                return self.reply(200, {**karma.view(), "local": self.is_local(), "login": self.is_local() and desktop.starts_at_login(), "icon": self.is_local() and desktop.place().exists()})
            if url.path == "/api/live":
                return self.live()
            if url.path == "/api/folders" and self.is_local():
                return self.folders(query.get("path"))
            if url.path == "/api/places":
                try:
                    return self.reply(200, karma.places_for(query.get("task", "")))
                except Problem as error:
                    return self.reply(400, {"error": str(error)})
            return self.refuse(404, t("Not found"))

        def live(self):
            # Browsers let any website open a WebSocket to this address, so unlike a page it must say where it comes from.
            if urlsplit(self.headers.get("Origin", "")).netloc not in names:
                return self.refuse(403, t("Not allowed"))
            if not karma.state["started"] or not sarvam.has_key():
                return self.refuse(409, t("Finish setting Karma up first."))
            browser = ws.accept(self)
            if not browser:
                return self.refuse(400, t("This is only for live mode."))
            Live(karma, browser).run()

        def static(self, path):
            name = "index.html" if path == "/" else path.lstrip("/")
            file = (WEB / name).resolve()
            if WEB.resolve() not in file.parents or not file.is_file() or file.suffix not in TYPES:
                return self.refuse(404, t("Not found"))
            return self.reply(200, file.read_bytes(), TYPES[file.suffix])

        def folders(self, path):
            home = files.home()
            here = Path(path).expanduser().resolve() if path else home
            if here != home and home not in here.parents:
                here = home
            inside = [{"name": e.name, "path": e.path} for e in sorted(files.subfolders(here), key=lambda e: e.name.lower())]
            up = "" if here == home else str(here.parent)
            return self.reply(200, {"path": str(here), "label": files.nice(here), "up": up, "home": here == home, "folders": inside[:200]})

        def do_POST(self):
            origin = self.headers.get("Origin")
            if not self.known_host() or (origin and urlsplit(origin).netloc not in names):
                return self.refuse(403, t("Not allowed"))
            if self.path == "/api/open" and self.is_local() and access.proves(self.headers.get("X-Karma", "")):
                return self.reply(200, {"code": access.new_code(), "phone": host != "127.0.0.1"})  # Karma was started again: it opens this one instead
            if not access.allows(self.headers.get("Cookie")):
                return self.refuse(401, t("This device isn't paired with Karma yet."))
            size = self.headers.get("Content-Length", "")
            if not size.isdigit() or int(size) > MAX_BODY:
                return self.refuse(413, t("That's too large."))
            body, kind = self.rfile.read(int(size)), self.headers.get("Content-Type", "")
            try:
                if self.path == "/api/voice" and kind.startswith("audio/"):
                    if len(body) < 1000:
                        raise Problem(t("I didn't catch anything. Try again."))
                    karma.store.log_sent("Saaras", "A voice note", "To turn your speech into text", "")
                    text = sarvam.listen(body, kind)
                    karma.touch()
                    return self.reply(200, {"text": text})
                if self.path == "/api/do" and kind.startswith("application/json"):
                    result = self.act(json.loads(body)) or {}
                    karma.touch()
                    return self.reply(200, {"ok": True, **result})
            except (Problem, sarvam.SarvamError) as error:
                return self.reply(400, {"error": str(error)})
            except (KeyError, TypeError, ValueError):
                return self.reply(400, {"error": t("I couldn't read that request.")})
            return self.refuse(404, t("Not found"))

        def act(self, do):
            action = do["action"]
            if action in ("folders", "key", "notify", "connect", "disconnect", "quit", "login", "icon", "open") and not self.is_local():
                raise Problem(t("Do that on your laptop."))
            if action == "say":
                karma.hear(str(do["text"]))
            elif action == "add":
                karma.add(str(do["text"]))
            elif action == "folders":
                karma.set_folders(list(do["paths"]))
            elif action == "begin":
                karma.begin()
            elif action == "toggle_folder":
                karma.toggle_folder(do["path"])
            elif action == "key":
                save_key(str(do["key"]))
                karma.trouble = ""
            elif action == "connect":
                karma.connect(str(do["app"]), dict(do["given"]))
            elif action == "disconnect":
                karma.disconnect(str(do["app"]))
            elif action == "toggle_app":
                karma.apps.toggle(str(do["app"]))
            elif action == "track":
                karma.track(str(do["item"]))
            elif action == "notify":
                karma.state["notify"] = not karma.state["notify"]
            elif action == "quit":
                threading.Thread(target=server.shutdown, daemon=True).start()  # from another thread, so this answer still goes out
            elif action == "pause":
                karma.state["paused"] = not karma.state["paused"]
            elif action == "confirm":
                karma.confirm(do["message"], str(do["name"]), [str(c) for c in do["checks"]], str(do["target"]), from_day(str(do["due"])) if "due" in do else None)
            elif action == "drop":
                karma.drop(do["message"])
            elif action == "edit":
                karma.edit_task(do["task"], list(do["checks"]), from_day(str(do["due"])) if "due" in do else None, str(do.get("name") or ""), str(do["target"]) if "target" in do else None)
            elif action == "open":
                karma.open_file(do["task"])
            elif action == "later":
                karma.ahead.later(do["task"])
            elif action == "take":
                karma.in_background(karma.take, str(do["noticed"]))
            elif action == "hush":
                karma.ahead.hush(str(do["noticed"]))
            elif action == "language":
                karma.set_language(str(do["code"]))
            elif action == "brief":
                karma.set_brief(str(do["at"]))
            elif action == "login":
                try:
                    desktop.start_at_login(not desktop.starts_at_login())
                except (OSError, subprocess.SubprocessError) as error:
                    raise Problem(t("I couldn't change that on this system.")) from error
            elif action == "icon":
                try:
                    desktop.install()
                except (OSError, subprocess.SubprocessError) as error:
                    raise Problem(t("I couldn't add the icon on this system.")) from error
            elif action == "guide":
                karma.state["guide"] = False
            elif action == "flip":
                karma.flip(do["task"], do["check"])
            elif action == "answer":
                karma.answer(do["message"], bool(do["yes"]))
            elif action == "delete":
                karma.delete(do["task"])
            elif action == "restore":
                karma.restore()
            elif action == "draft":
                karma.in_background(karma.draft, do["task"], do["check"])
            elif action == "apply":
                karma.apply(do["suggestion"], str(do["text"]))
            elif action == "forget":
                karma.forget(str(do["memory"]))
            elif action == "told":
                karma.told(do["suggestion"])
            elif action == "undo":
                karma.undo(do["suggestion"])
            else:
                raise Problem(t("I don't know how to do that."))

    server = Server((host, port), Handler)
    return server


def save_key(key):
    key = key.strip()
    if not 8 <= len(key) <= 200 or any(c.isspace() for c in key):
        raise Problem(t("That doesn't look like a Sarvam API key."))
    if sarvam.refuses(key):
        raise Problem(t("Sarvam didn't accept that key. Copy it again, and check that no part is missing."))
    path = store.home() / ".env"
    path.touch(mode=0o600)
    os.chmod(path, 0o600)
    path.write_text(f"SARVAM_API_KEY={key}\n")
    os.environ["SARVAM_API_KEY"] = key
    sarvam.rejected = False
