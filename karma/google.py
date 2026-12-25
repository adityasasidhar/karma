"""Google Classroom and Google Drive. Both sign in through the user's own Google app, in their browser, and can only read."""

import base64
import hashlib
import json
import re
import secrets
import time
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, quote, urlencode, urlsplit

from .apps import App, Refused, Trouble, fetch, fetch_json, flat, happened, seconds, utc, waits
from .i18n import t

AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
CLASSROOM = "https://classroom.googleapis.com/v1"
DRIVE = "https://www.googleapis.com/drive/v3"
DAY = 86400
PATIENCE = 180  # seconds to finish signing in


def wait_for_code(send_to):
    """Open the sign-in page and wait for Google to send the browser back here with a code."""
    state, got = secrets.token_urlsafe(24), {}

    class Back(BaseHTTPRequestHandler):
        timeout = 5  # a browser may open a connection and say nothing

        def log_message(self, *args):
            pass

        def do_GET(self):
            given = {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}
            ours = secrets.compare_digest(given.get("state", "").encode(), state.encode())
            if ours:
                got.update(given)
            body = ("You can close this tab and go back to Karma." if ours else "Karma didn't ask for this.").encode()
            self.send_response(200 if ours else 404)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with HTTPServer(("127.0.0.1", 0), Back) as server:
        here = f"http://127.0.0.1:{server.server_port}"
        if not webbrowser.open(send_to(here, state)):
            raise Trouble(t("I couldn't open your browser to sign in."))
        server.timeout, end = 1, time.monotonic() + PATIENCE
        while not got and time.monotonic() < end:
            server.handle_request()
    if not got.get("code"):
        raise Trouble(t("Google sign-in didn't finish. Try connecting again."))
    return got["code"], here


class Google(App):
    scopes = ()
    API = ""  # its name in Google Cloud, to switch on

    def __init__(self):
        self.access, self.until, self.held = "", 0.0, None

    @property
    def form(self):
        return {"steps": f"Google wants each person to bring their own app. In Google Cloud, switch on the {self.API}, then make an OAuth client of the kind \"Desktop app\" and paste its two values here. A browser tab opens to sign in.",
                "link": ["Open Google Cloud's sign-in clients", "https://console.cloud.google.com/auth/clients"],
                "fields": [{"name": "client", "label": "Client ID"}, {"name": "secret", "label": "Client secret", "secret": True}],
                "note": "While your Google app is in testing, Google signs you out every week. A school account may refuse it altogether."}

    def close(self):
        self.access, self.until, self.held = "", 0.0, None

    def connect(self, given):
        client, secret = str(given.get("client", "")).strip(), str(given.get("secret", "")).strip()
        if not re.fullmatch(r"[\w-]+\.apps\.googleusercontent\.com", client) or not secret:
            raise Trouble(t("Paste both the client ID, which ends in .apps.googleusercontent.com, and the client secret."))
        check = secrets.token_urlsafe(48)
        hashed = base64.urlsafe_b64encode(hashlib.sha256(check.encode()).digest()).rstrip(b"=").decode()
        code, here = wait_for_code(lambda here, state: f"{AUTH}?" + urlencode({
            "client_id": client, "redirect_uri": here, "response_type": "code", "scope": " ".join(self.scopes),
            "code_challenge": hashed, "code_challenge_method": "S256", "state": state, "access_type": "offline", "prompt": "consent"}))
        reply = self.token(client_id=client, client_secret=secret, code=code, code_verifier=check, redirect_uri=here, grant_type="authorization_code")
        if not reply.get("refresh_token"):
            raise Trouble(t("Google didn't let me stay signed in. Try connecting again."))
        missing = [s for s in self.scopes if s not in reply.get("scope", "").split()]
        if missing:
            raise Trouble(t("Tick every box on Google's page, or I can't see what you do there."))
        key = {"client": client, "secret": secret, "refresh": reply["refresh_token"]}
        self.close()
        return self.who(key), key

    def token(self, **given):
        try:
            return fetch_json(self.name, TOKEN, urlencode(given).encode())
        except Trouble as error:
            if error.code == 400:  # the sign-in ran out, or was taken back
                raise Refused(t("Google signed me out of {name}.", name=self.name)) from error
            raise

    def get(self, key, url, raw=False):
        if self.held != key["refresh"] or time.monotonic() >= self.until:
            reply = self.token(client_id=key["client"], client_secret=key["secret"], refresh_token=key["refresh"], grant_type="refresh_token")
            self.access, self.held = reply["access_token"], key["refresh"]
            self.until = time.monotonic() + reply.get("expires_in", 3600) - 60
        try:
            return (fetch if raw else fetch_json)(self.name, url, headers={"Authorization": f"Bearer {self.access}"})
        except Trouble as error:
            if error.code == 403:
                raise Trouble(t("Google said no. Check that the {api} is switched on, and that your school allows it.", api=self.API), 403) from error
            raise


def when_due(work):
    """Classroom gives a day and a time apart, both in UTC."""
    day, at = work.get("dueDate"), work.get("dueTime") or {}
    if not day:
        return 0.0
    hour, minute = (at.get("hours", 0), at.get("minutes", 0)) if at else (23, 59)
    return datetime(day["year"], day["month"], day["day"], hour, minute, tzinfo=timezone.utc).timestamp()


class Classroom(Google):
    id, name, every = "classroom", "Classroom", 300.0
    sees = "assignments they turn in on Google Classroom"
    says = "I look at your coursework, and send Sarvam what you turn in when a task may need it."
    API = "Google Classroom API"
    scopes = ("https://www.googleapis.com/auth/classroom.courses.readonly", "https://www.googleapis.com/auth/classroom.coursework.me.readonly")
    OPEN_FOR = 14 * DAY
    MOST = 12

    def who(self, key):
        courses = self.get(key, f"{CLASSROOM}/courses?studentId=me&courseStates=ACTIVE&pageSize=50").get("courses", [])
        return f"{len(courses)} course{'' if len(courses) == 1 else 's'}"

    def look(self, key, since, known, wanted):
        now, found, due = time.time(), [], []
        for course in self.get(key, f"{CLASSROOM}/courses?studentId=me&courseStates=ACTIVE&pageSize=50").get("courses", [])[:self.MOST]:
            base = f"{CLASSROOM}/courses/{quote(course['id'])}/courseWork"
            work = {w["id"]: w for w in self.get(key, f"{base}?pageSize=50&orderBy=updateTime%20desc").get("courseWork", [])}
            if not work:
                continue
            for mine in self.get(key, f"{base}/-/studentSubmissions?userId=me&pageSize=100").get("studentSubmissions", []):
                thing = work.get(mine["courseWorkId"])
                if not thing:
                    continue
                item, title, at = f"{course['id']}:{thing['id']}", flat(thing["title"], 120), when_due(thing)
                turned_in = mine.get("state") in ("TURNED_IN", "RETURNED")
                done = max((seconds(h["stateHistory"]["stateTimestamp"]) for h in mine.get("submissionHistory", [])
                            if h.get("stateHistory", {}).get("state") == "TURNED_IN"), default=0.0)
                if turned_in and done >= since:
                    found.append(happened(self.id, item, done, f'Turned in "{title}" in {flat(course["name"], 80)}', item=f"classroom:{item}"))
                if not turned_in and mine.get("state") != "RETURNED" and (not at or at > now - self.OPEN_FOR or f"classroom:{item}" in wanted):
                    due.append(waits(self.id, item, f"Turn in {thing['title']}", "Turned in on Classroom", course["name"], at))
        return found, due


class Drive(Google):
    id, name, every = "drive", "Google Drive", 120.0
    kind = "Writing and email"
    sees = "documents they edit in Google Drive"
    says = "I look at files you edited lately. Sarvam gets one only when a task looks in Drive, or when the two share a word."
    API = "Google Drive API"
    scopes = ("https://www.googleapis.com/auth/drive.readonly",)
    private, waiting = True, False
    MOST = 6  # documents whose words are read in one go
    READABLE = {"application/vnd.google-apps.document": "document", "application/vnd.google-apps.presentation": "presentation"}

    def who(self, key):
        return flat(self.get(key, f"{DRIVE}/about?fields=user(emailAddress)")["user"]["emailAddress"], 80)

    def look(self, key, since, known, wanted):
        ask = urlencode({"q": f"modifiedTime > '{utc(since)}' and trashed = false", "orderBy": "modifiedTime desc", "pageSize": 50,
                         "fields": "files(id,name,mimeType,modifiedByMeTime)"})
        found, read = [], 0
        for file in self.get(key, f"{DRIVE}/files?{ask}").get("files", []):
            at = seconds(file.get("modifiedByMeTime"))
            if at < since or file["mimeType"] == "application/vnd.google-apps.folder":
                continue  # someone else's edit is not the user's work
            more, kind = "", self.READABLE.get(file["mimeType"])
            if kind and read < self.MOST:
                read += 1
                try:
                    text = self.get(key, f"{DRIVE}/files/{quote(file['id'])}/export?mimeType=text/plain", raw=True).decode("utf-8-sig", "replace")
                    text = " ".join(text.split())
                    more = text if len(text) <= 900 else f"{text[:450]} \u2026 {text[-450:]}"  # how it starts, and how it ends
                except Refused:
                    raise
                except Trouble:
                    pass  # too large to export
            found.append(happened(self.id, file["id"], at, f'Edited the Google {kind or "Drive file"} "{flat(file["name"], 120)}"', more))
        return found, []


def apps():
    return [Classroom(), Drive()]
