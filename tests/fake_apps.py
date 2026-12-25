"""Stand-ins for Gmail, GitHub and Moodle, so the tests need no account and no network. They are not used by the app."""

import email.message
import json
import socketserver
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs


def stamp(at):
    return datetime.fromtimestamp(at, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Mail(socketserver.StreamRequestHandler):
    """Enough of IMAP for one mailbox. The Sent folder has a Hindi name, as it does for a Gmail account in Hindi."""

    password = "abcdefghijklmnop"
    sent = []  # (when, message)
    commands = []
    dropping = False  # hang up at the next command

    def handle(self):
        self.wfile.write(b"* OK ready\r\n")
        while line := self.rfile.readline().decode().strip():
            tag, command, rest = [*line.split(" ", 2), ""][:3]
            if command == "UID":
                command, rest = rest.split(" ", 1)
            self.commands.append(f"{command} {rest}")
            if Mail.dropping:
                Mail.dropping = False
                return
            answer = getattr(self, command.lower(), lambda rest: "OK done")(rest)
            self.wfile.write(f"{tag} {answer}\r\n".encode())
            if command == "LOGOUT":
                return

    def tell(self, line):
        self.wfile.write(line if isinstance(line, bytes) else line.encode() + b"\r\n")

    def capability(self, rest):
        self.tell("* CAPABILITY IMAP4rev1")
        return "OK done"

    def login(self, rest):
        return "OK done" if rest.endswith(f'"{self.password}"') else "NO [AUTHENTICATIONFAILED] Invalid credentials (Failure)"

    def list(self, rest):
        self.tell('* LIST (\\HasNoChildren) "/" "INBOX"')
        self.tell('* LIST (\\HasNoChildren \\Sent) "/" "[Gmail]/&CS0JRwkcCTAJPw-"')
        return "OK done"

    def examine(self, rest):
        self.tell(f"* {len(self.sent)} EXISTS")
        return "OK [READ-ONLY] done"

    def search(self, rest):
        self.tell("* SEARCH " + " ".join(str(i + 1) for i in range(len(self.sent))))
        return "OK done"

    def fetch(self, rest):
        which, what = rest.split(" ", 1)
        for uid in map(int, which.split(",")):
            at, message = self.sent[uid - 1]
            if "INTERNALDATE" in what:
                self.tell(f'* {uid} FETCH (UID {uid} INTERNALDATE "{time.strftime("%d-%b-%Y %H:%M:%S +0000", time.gmtime(at))}")')
            else:
                raw = message.as_bytes()[:32768]
                names = " ".join(f'("APPLICATION" "PDF" ("NAME" "{p.get_filename()}") NIL NIL "BASE64" 100)' for p in message.iter_attachments())
                self.tell(f'* {uid} FETCH (UID {uid} BODYSTRUCTURE (("TEXT" "PLAIN" ("CHARSET" "utf-8") NIL NIL "7BIT" 10 1){names} "MIXED") BODY[]<0> {{{len(raw)}}}')
                self.tell(raw)
                self.tell(")")
        return "OK done"


def write(to, subject, body, at=None, attach=(), kind="plain"):
    message = email.message.EmailMessage()
    message["To"], message["Subject"] = to, subject
    message.set_content(body, subtype=kind)
    for name in attach:
        message.add_attachment(b"%PDF secret inside", maintype="application", subtype="pdf", filename=name)
    Mail.sent.append((at or time.time() + 1, message))


class Web(BaseHTTPRequestHandler):
    """GitHub at /graphql, and Moodle everywhere else."""

    token = "ghp_" + "a1" * 18
    key = "0123456789abcdef0123456789abcdef"
    seen = []  # (path, body, authorization)
    github = {}  # parts of the answer that aren't empty
    errors = []
    courses, quizzes, status, attempts = [], [], {}, {}
    down = False
    moved = ""

    def log_message(self, *args):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"])).decode()
        self.seen.append((self.path, body, self.headers.get("Authorization")))
        if self.moved:
            self.send_response(302)
            self.send_header("Location", self.moved)
            self.send_header("Content-Length", "0")
            return self.end_headers()
        if self.down:
            return self.send_error(503)
        if self.path == "/graphql":
            if self.headers.get("Authorization") != f"Bearer {self.token}":
                return self.send_error(401)
            viewer = {"login": "asha", "contributionsCollection": {"pullRequestReviewContributions": {"nodes": self.github.get("reviews", [])}}, "repositories": {"nodes": self.github.get("repositories", [])}}
            return self.answer({"data": {"viewer": viewer, **{k: {"nodes": self.github.get(k, [])} for k in ("prs", "issues", "assigned", "asked")}}, **({"errors": self.errors} if self.errors else {})})
        given = {k: v[0] for k, v in parse_qs(body).items()}
        if self.path == "/lms/login/token.php":
            right = given["username"] == "asha" and given["password"] == "p&ss word" and given["service"] == "moodle_mobile_app"
            return self.answer({"token": self.key, "privatetoken": None} if right else {"error": "Invalid login, please try again", "errorcode": "invalidlogin"})
        if given["wstoken"] != self.key:
            return self.answer({"exception": "moodle_exception", "errorcode": "invalidtoken", "message": "Invalid token - token not found"})
        self.answer(getattr(self, given["wsfunction"], lambda given: {"exception": "dml_missing_record_exception", "errorcode": "invalidrecord", "message": "Can't find data record in database table external_functions."})(given))

    def core_webservice_get_site_info(self, given):
        return {"userid": 7, "fullname": "Asha Rao", "sitename": "ABC College"}

    def mod_assign_get_assignments(self, given):
        return {"courses": self.courses, "warnings": []}

    def mod_quiz_get_quizzes_by_courses(self, given):
        return {"quizzes": self.quizzes, "warnings": []}

    def mod_assign_get_submission_status(self, given):
        status, at = self.status.get(int(given["assignid"]), ("new", 0))
        return {"lastattempt": {"submission": {"status": status, "timemodified": int(at)}, "extensionduedate": 0}, "warnings": []}

    def mod_quiz_get_user_quiz_attempts(self, given):  # a new site, where the old name is gone
        at = self.attempts.get(int(given["quizid"]))
        return {"attempts": [{"state": "finished", "timefinish": int(at)}] if at else [], "warnings": []}

    def answer(self, reply):
        data = json.dumps(reply).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def reset():
    Mail.sent, Mail.commands, Mail.dropping, Mail.password = [], [], False, "abcdefghijklmnop"
    Web.seen, Web.github, Web.errors, Web.courses, Web.quizzes, Web.status, Web.attempts = [], {}, [], [], [], {}, {}
    Web.down, Web.moved, Web.token, Web.key = False, "", "ghp_" + "a1" * 18, "0123456789abcdef0123456789abcdef"


def pull(number, title, created=0, merged=0, tests=None, repo="asha/orbit", draft=False):
    last = {"commit": {"oid": "f" * 40, "committedDate": stamp(created), "statusCheckRollup": tests and {"state": tests}}}
    return {"number": number, "title": title, "url": f"https://github.com/{repo}/pull/{number}", "repository": {"nameWithOwner": repo}, "createdAt": stamp(created),
            "mergedAt": stamp(merged) if merged else None, "isDraft": draft, "commits": {"nodes": [last]}}


def issue(number, title, created=0, closed=0, author="ravi", repo="asha/orbit"):
    return {"number": number, "title": title, "url": f"https://github.com/{repo}/issues/{number}", "repository": {"nameWithOwner": repo}, "createdAt": stamp(created),
            "closedAt": stamp(closed) if closed else None, "author": {"login": author}}


def start():
    """Returns what to shut down, the web address, and the mail port."""
    web = ThreadingHTTPServer(("127.0.0.1", 0), Web)
    mail = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Mail)
    web.daemon_threads = mail.daemon_threads = True
    for server in (web, mail):
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    return (web, mail), f"http://127.0.0.1:{web.server_port}", mail.server_address[1]
