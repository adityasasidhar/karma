"""The apps Karma can connect to. It only ever reads from them. Gmail, GitHub and Moodle are here, the rest in study.py, work.py and google.py.

Each one answers two questions: what has the user done there since a certain time, and what still waits for them.
What they did becomes evidence for their tasks, next to the changes in their files.
"""

import email
import email.policy
import imaplib
import json
import os
import re
import shutil
import ssl
import subprocess
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from email.header import decode_header, make_header
from urllib.parse import urlencode, urlsplit

from . import files
from .i18n import t

IMAP = "imap.gmail.com"
GITHUB = "https://api.github.com/graphql"
WAIT = 25  # seconds before an app that doesn't answer counts as out of reach
MAX_REPLY = 8_000_000
MAX_EVENTS = 200  # remembered for each app
MAX_BACK = 30 * 86400.0  # how far back to look for work that was done while Karma wasn't running
SLOWEST = 900.0  # an app that can't be reached is tried at least this often
IDLE = 1800.0  # with no task that needs an app, look only this often, for what's new there
LOCAL = {"localhost", "127.0.0.1"}


class Trouble(ValueError):
    """Something didn't work. The message is shown to the user."""

    def __init__(self, message, code=0):
        super().__init__(message)
        self.code = code  # what a web address answered, when it was that


class Refused(Trouble):
    """The app doesn't accept the key any more. Trying again won't help, and could lock the account."""


def flat(text, most=200):
    """One line of plain text, so nothing in a title or an email can pass for a line of its own."""
    text = " ".join(str(text or "").split())
    return text if len(text) <= most else text[:most - 1].rstrip() + "\u2026"


def happened(app, key, at, text, more="", item=""):
    """One thing the user did. `more` is only for judging. `item` is what it settles, when that is beyond doubt."""
    return {"id": f"{app}:{key}", "app": app, "at": at, "text": text, "more": more, "item": item}


def waits(app, key, name, check, where, at=0):
    """One thing that still waits for the user, with the task it would become."""
    return {"item": f"{app}:{key}", "app": app, "name": flat(name, 80), "check": check, "where": flat(where, 80), "at": at}


class StayPut(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None  # a key must not be carried on to some other address


web = urllib.request.build_opener(StayPut)


def fetch(name, url, data=None, headers=None):
    """What an address answers, as bytes. With `data` it is sent as a POST."""
    request = urllib.request.Request(url, data, {"User-Agent": "Karma", "Accept": "application/json", **(headers or {})})
    try:
        with web.open(request, timeout=WAIT) as reply:
            return reply.read(MAX_REPLY)
    except urllib.error.HTTPError as error:
        with error:
            if error.code == 401:
                raise Refused(t("{name} didn't accept that sign-in.", name=name)) from error
            if error.code in (301, 302, 303, 307, 308):
                raise Trouble(t("{name} has moved to {address}. Use that address.", name=name, address=flat(error.headers.get("Location"), 120))) from error
            raise Trouble(t("{name} answered with error {code}.", name=name, code=error.code), error.code) from error
    except ValueError as error:
        raise Trouble(t("I couldn't read what {name} answered.", name=name)) from error
    except OSError as error:  # no network, no such address, or no answer in time
        raise Trouble(t("I can't reach {name} right now.", name=name)) from error


def fetch_json(name, url, data=None, headers=None):
    raw = fetch(name, url, data, headers)
    try:
        return json.loads(raw)
    except ValueError as error:
        raise Trouble(t("I couldn't read what {name} answered.", name=name)) from error


def seconds(stamp):
    """A time as APIs write it, as seconds."""
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp() if stamp else 0.0


def utc(at, form="%Y-%m-%dT%H:%M:%SZ"):
    return datetime.fromtimestamp(at, timezone.utc).strftime(form)


def site_of(text, app="Moodle", example="moodle.yourcollege.edu", secret="password"):
    """The address of a site, from whatever page of it was pasted."""
    text = text.strip()
    url = urlsplit(text if "://" in text else f"https://{text}")
    if not url.hostname or not re.fullmatch(r"[\w.-]+", url.hostname) or ("." not in url.hostname and url.hostname not in LOCAL):
        raise Trouble(t("Type your {app} site's address, such as {example}.", app=app, example=example))
    if url.scheme != "https" and url.hostname not in LOCAL:
        raise Trouble(t("That address starts with http, so your {secret} could be read on the way. Try it with https.", secret=t(secret)))
    path = re.sub(r"/(login|my|course|courses|user|users|mod|grade|calendar|message|profile|dashboard|index\.php|\?).*$", "", url.path).rstrip("/")
    return f"{url.scheme}://{url.netloc.rpartition('@')[2]}{path}"


class App:
    """What every app has, unless it says otherwise."""

    every = 300.0
    kind = "Study"  # which group the screen lists it under
    back = 0.0
    private = False  # its events are about more than work, so with no app named only the ones that share a word go out
    proves = True  # its own word is enough to tick what waits there
    waiting = True  # it can say what waits for the user
    news = True  # something new waiting there is worth a notification
    form = None  # how to connect it, for the apps the screen has no card of its own for

    def close(self):
        pass


# ---------- Gmail ----------

def open_mailbox():
    # imaplib doesn't check who it is talking to unless it's given a context that does.
    return imaplib.IMAP4_SSL(IMAP, timeout=WAIT, ssl_context=ssl.create_default_context())


def own_words(text):
    """What the user wrote themselves, without the message they answered or forwarded."""
    lines = []
    for line in text.splitlines():
        if line.startswith(">") or line.rstrip() == "--" or re.match(r"(On .{6,200}wrote:|-{3,} ?(Forwarded|Original) message)", line.strip()):
            break
        lines.append(line)
    return " ".join(lines)


def readable(raw):
    """A header as text: they can be encoded in several ways."""
    try:
        return str(make_header(decode_header(raw)))
    except (LookupError, ValueError):
        return raw


class Gmail(App):
    id, name, every = "gmail", "Gmail", 60.0
    sees = "emails they send"
    kind, private, waiting = "Writing and email", True, False
    says = "I open only your Sent folder. Sarvam gets an email only when a task looks in Gmail, or when the two share a word."
    back = 3 * 86400.0  # email from before the tasks is kept this long, to spot what the user promised. That happens on this laptop

    def __init__(self):
        self.box = None

    def connect(self, given):
        address, password = str(given.get("address", "")).strip(), re.sub(r"\s", "", str(given.get("password", "")))
        if not re.fullmatch(r"[^\s@\"\\]+@[^\s@\"\\]+\.[^\s@\"\\]+", address):
            raise Trouble(t("Type your whole Gmail address."))
        if not re.fullmatch(r"[A-Za-z]{16}", password):
            raise Trouble(t("An app password has 16 letters. Your normal password won't work here, so please don't type it."))
        key = {"address": address, "password": password}
        self.open(key)
        return address, key

    def open(self, key):
        self.close()
        try:
            box = open_mailbox()
            try:
                box.login(key["address"], key["password"])
            except imaplib.IMAP4.abort:
                raise
            except imaplib.IMAP4.error as error:
                box.shutdown()
                raise Refused(t("Gmail didn't accept that address and app password.")) from error
            sent = '"[Gmail]/Sent Mail"'
            for line in box.list()[1]:  # it has another name in every language
                found = re.search(rb'\\Sent\b[^)]*\) "[^"]*" (.+)$', line if isinstance(line, bytes) else b"")
                sent = found[1].decode("ascii", "replace") if found else sent
            if box.select(sent, readonly=True)[0] != "OK":
                raise Trouble(t("I can't find your Sent folder in Gmail."))
        except (OSError, imaplib.IMAP4.error) as error:
            raise Trouble(t("I can't reach Gmail right now.")) from error
        self.box = box

    def close(self):
        box, self.box = self.box, None
        if box:
            try:
                box.shutdown()
            except OSError:
                pass

    def look(self, key, since, known, wanted):
        for fresh in (self.box is None, True):  # a connection that sat idle may be gone, so try once more on a new one
            try:
                if self.box is None:
                    self.open(key)
                return self.sent(since, known), []
            except (OSError, imaplib.IMAP4.error) as error:
                self.close()
                if fresh:
                    raise Trouble(t("I can't reach Gmail right now.")) from error

    def ask(self, *command):
        status, answer = self.box.uid(*command)
        if status != "OK":
            raise imaplib.IMAP4.abort("refused")
        return answer

    def sent(self, since, known):
        """Emails sent since then. Only their envelope and first words are fetched, never the attachments."""
        self.box.noop()  # lets it tell what's new
        day = time.strftime("%d-%b-%Y", time.gmtime(since - 86400))
        fresh = [uid for uid in (self.ask("SEARCH", None, "SINCE", day)[0] or b"").decode().split() if f"gmail:{uid}" not in known][-MAX_EVENTS:]
        if not fresh:
            return []
        found = []
        for line in self.ask("FETCH", ",".join(fresh), "(INTERNALDATE)"):
            line = line if isinstance(line, bytes) else b""
            uid, when = re.search(rb"UID (\d+)", line), imaplib.Internaldate2tuple(line)
            if uid and when and time.mktime(when) >= since:
                found.append(self.read(uid[1].decode(), time.mktime(when)))
        return found

    def read(self, uid, at):
        parts = self.ask("FETCH", uid, "(BODYSTRUCTURE BODY.PEEK[]<0.32768>)")
        raw = next((p[1] for p in parts if isinstance(p, tuple) and b"BODY[]" in p[0]), b"")
        shape = b"".join(b"".join(p) if isinstance(p, tuple) and b"BODY[]" not in p[0] else p[0] if isinstance(p, tuple) else p for p in parts if p)
        message = email.message_from_bytes(raw, policy=email.policy.default)
        try:
            body = message.get_body(("plain", "html"))
            text = body.get_content() if body else ""
            if body and body.get_content_type() == "text/html":
                text = re.sub(r"<[^>]*>", " ", re.sub(r"(?is)<(style|script|blockquote).*?(</\1>|\Z)|<br[^>]*>|</p>|</div>", "\n", text))
        except (LookupError, ValueError, AttributeError):
            text = ""
        names = [readable(n.decode("utf-8", "replace")) for n in re.findall(rb'"(?:FILE)?NAME" "((?:\\.|[^"\\])*)"', shape, re.I)]
        to = ", ".join(str(message[h]) for h in ("To", "Cc", "Bcc") if message[h])
        files = f", with {flat(', '.join(dict.fromkeys(names)), 120)} attached" if names else ""
        return happened(self.id, uid, at, f'Sent an email to {flat(to, 120) or "someone"}, subject "{flat(message["Subject"], 120)}"{files}', flat(own_words(text), 300))


# ---------- GitHub ----------

GITHUB_QUERY = """
query($prs: String!, $issues: String!, $assigned: String!, $asked: String!, $since: DateTime!, $pushed: GitTimestamp!) {
  viewer {
    login
    contributionsCollection(from: $since) { pullRequestReviewContributions(first: 20) { nodes { occurredAt pullRequest { ...pr } } } }
    repositories(first: 5, orderBy: {field: PUSHED_AT, direction: DESC}, ownerAffiliations: [OWNER, COLLABORATOR, ORGANIZATION_MEMBER]) { nodes {
      nameWithOwner pushedAt
      defaultBranchRef { name target { ... on Commit { history(first: 10, since: $pushed) { nodes { messageHeadline author { user { login } } } } } } }
    } }
  }
  prs: search(type: ISSUE, first: 20, query: $prs) { nodes { ... on PullRequest {
    ...pr createdAt mergedAt isDraft commits(last: 1) { nodes { commit { oid committedDate statusCheckRollup { state } } } }
  } } }
  issues: search(type: ISSUE, first: 20, query: $issues) { nodes { ...issue } }
  assigned: search(type: ISSUE, first: 15, query: $assigned) { nodes { ...issue } }
  asked: search(type: ISSUE, first: 15, query: $asked) { nodes { ... on PullRequest { ...pr } } }
}
fragment pr on PullRequest { number title url repository { nameWithOwner } }
fragment issue on Issue { number title url createdAt closedAt author { login } repository { nameWithOwner } }
"""


def nodes(part):
    """Whatever the token isn't allowed to see comes back as nothing."""
    return [n for n in (part or {}).get("nodes") or [] if n]


class GitHub(App):
    id, name, every = "github", "GitHub", 60.0
    kind = "Code"
    sees = "pull requests, issues, reviews and pushes on GitHub"
    says = "I look at your pull requests, issues, reviews and pushes, and send Sarvam what's new when a task may need it."

    def connect(self, given):
        if given.get("gh"):
            key = {"gh": True}
        else:
            key = {"token": str(given.get("token", "")).strip()}
            if not re.fullmatch(r"(github_pat|ghp|gho)_\w{20,255}", key["token"]):
                raise Trouble(t("That doesn't look like a GitHub token. It starts with github_pat_ or ghp_."))
        reply = self.query(key, "query { viewer { login } }")
        return reply["viewer"]["login"], key

    @staticmethod
    def able():
        """Whether this computer has GitHub's own command, which may be signed in already."""
        return bool(shutil.which("gh"))

    def token(self, key):
        if not key.get("gh"):
            return key["token"]
        try:
            done = subprocess.run(["gh", "auth", "token", "--hostname", "github.com"], capture_output=True, encoding="utf-8", timeout=15, creationflags=files.NO_WINDOW)
        except (OSError, subprocess.TimeoutExpired) as error:
            raise Trouble(t("I couldn't run gh, GitHub's command.")) from error
        if done.returncode or not done.stdout.strip():
            raise Refused(t("GitHub's gh command isn't signed in. Run gh auth login in a terminal, or use a token."))
        return done.stdout.strip()

    def query(self, key, query, **variables):
        body = json.dumps({"query": query, "variables": variables}).encode()
        reply = fetch_json(self.name, GITHUB, body, {"Authorization": f"Bearer {self.token(key)}", "Content-Type": "application/json"})
        data = reply.get("data")
        if not data or not data.get("viewer"):  # with only some errors, the rest of the answer is still good
            raise Trouble(t("GitHub couldn't answer that.") + " " + flat(next((e.get("message") for e in reply.get("errors") or []), "")))
        return data

    def look(self, key, since, known, wanted):
        stamp = datetime.fromtimestamp(since, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        data = self.query(
            key, GITHUB_QUERY, since=stamp, pushed=stamp, prs=f"is:pr author:@me updated:>={stamp} sort:updated-desc",
            issues=f"is:issue involves:@me updated:>={stamp} sort:updated-desc", assigned="is:open is:issue assignee:@me archived:false sort:updated-desc",
            asked="is:open is:pr review-requested:@me archived:false sort:updated-desc")
        me, found = data["viewer"], []

        def add(what, thing, at, words, item=""):
            if at >= since:
                found.append(happened(self.id, f"{what}:{thing}:{int(at)}", at, words, item=item))

        def called(kind, thing):
            return f'{kind} #{thing["number"]} "{flat(thing["title"], 120)}" in {thing["repository"]["nameWithOwner"]}'

        for pr in nodes(data.get("prs")):
            name = called("pull request", pr)
            add("opened", pr["url"], seconds(pr["createdAt"]), f"Opened {'draft ' if pr['isDraft'] else ''}{name}")
            add("merged", pr["url"], seconds(pr["mergedAt"]), f"Merged {name}")
            for last in nodes(pr.get("commits")):
                if ((last["commit"].get("statusCheckRollup") or {}).get("state")) == "SUCCESS":
                    add("passed", pr["url"], seconds(last["commit"]["committedDate"]), f"All tests and checks passed on {name}")
        for issue in nodes(data.get("issues")):
            name = called("issue", issue)
            if (issue["author"] or {}).get("login") == me["login"]:
                add("opened", issue["url"], seconds(issue["createdAt"]), f"Opened {name}")
            add("closed", issue["url"], seconds(issue["closedAt"]), f"Closed {name}", f"github:{issue['url']}")
        for review in nodes((me.get("contributionsCollection") or {}).get("pullRequestReviewContributions")):
            pr = review["pullRequest"]
            add("reviewed", pr["url"], seconds(review["occurredAt"]), f"Reviewed {called('pull request', pr)}", f"github:{pr['url']}")
        for repo in nodes(me.get("repositories")):
            branch = repo.get("defaultBranchRef") or {}
            mine = [flat(c["messageHeadline"], 90) for c in nodes((branch.get("target") or {}).get("history")) if ((c["author"] or {}).get("user") or {}).get("login") == me["login"]]
            if mine:
                add("pushed", repo["nameWithOwner"], seconds(repo["pushedAt"]), f"Pushed to {repo['nameWithOwner']}, branch {branch['name']}: " + ", ".join(f'"{m}"' for m in mine[:5]))
        due = [waits(self.id, i["url"], i["title"], f"Issue #{i['number']} is closed", f"Issue #{i['number']} in {i['repository']['nameWithOwner']}") for i in nodes(data.get("assigned"))]
        due += [waits(self.id, p["url"], f"Review {p['title']}", f"Pull request #{p['number']} is reviewed", f"Pull request #{p['number']} in {p['repository']['nameWithOwner']}") for p in nodes(data.get("asked"))]
        return found, due


# ---------- Moodle ----------

class Moodle(App):
    id, name, every = "moodle", "Moodle", 300.0
    sees = "assignments and quizzes they hand in on Moodle"
    says = "I look at your assignments and quizzes, and send Sarvam what you hand in when a task may need it."
    OPEN_FOR = 14 * 86400  # still worth showing this long after it was due
    MOST = 25  # assignments and quizzes looked at in one go, to go easy on the college's server

    def connect(self, given):
        site, user, password = site_of(str(given.get("site", ""))), str(given.get("user", "")).strip(), str(given.get("password", ""))
        if not user or not password:
            raise Trouble(t("Type your Moodle username and password."))
        # This is how Moodle's own app signs in. The password is swapped for a key here, and isn't kept.
        reply = fetch_json(self.name, f"{site}/login/token.php", urlencode({"username": user, "password": password, "service": "moodle_mobile_app"}).encode())
        if not isinstance(reply, dict) or not reply.get("token"):
            raise Trouble(t("Moodle said: {words}", words=flat((reply or {}).get("error") if isinstance(reply, dict) else "") or "no"))
        key = {"site": site, "token": reply["token"]}
        me = self.call(key, "core_webservice_get_site_info")
        key["user"] = me["userid"]
        return f"{flat(me['fullname'], 60)}, {flat(me['sitename'], 60)}", key

    def call(self, key, function, **given):
        body = urlencode({"wstoken": key["token"], "wsfunction": function, "moodlewsrestformat": "json", **given}).encode()
        reply = fetch_json(self.name, f"{key['site']}/webservice/rest/server.php", body)
        if isinstance(reply, dict) and reply.get("exception"):
            if reply.get("errorcode") == "invalidtoken":  # keys run out after a while, usually twelve weeks
                raise Refused(t("Moodle signed me out."))
            raise Trouble(t("Moodle said: {words}", words=flat(reply.get("message"))))
        return reply

    def look(self, key, since, known, wanted):
        now, found, due, tasks = time.time(), [], [], []
        courses = self.call(key, "mod_assign_get_assignments")["courses"]
        for course in courses:
            tasks += [("assign", a, a.get("duedate") or 0, course["fullname"]) for a in course["assignments"] if not a.get("nosubmissions")]
        names = {course["id"]: course["fullname"] for course in courses}
        try:
            tasks += [("quiz", q, q.get("timeclose") or 0, names.get(q["course"], "")) for q in self.call(key, "mod_quiz_get_quizzes_by_courses")["quizzes"]]
        except Refused:
            raise
        except Trouble:
            pass  # a site can switch quizzes off
        tasks = [t for t in tasks if f"moodle:{t[0]}:{t[1]['id']}" in wanted or not t[2] or t[2] > now - self.OPEN_FOR]
        # What the user is waiting for comes first, then whatever is due soonest, then what has no date.
        tasks.sort(key=lambda t: (f"moodle:{t[0]}:{t[1]['id']}" not in wanted, not t[2], t[2]))
        for kind, thing, at, course in tasks[:self.MOST]:
            done, at = getattr(self, kind)(key, thing, at)
            name, item = flat(thing["name"], 120), f"{kind}:{thing['id']}"
            if done >= since:
                words = f'Submitted the assignment "{name}"' if kind == "assign" else f'Finished the quiz "{name}"'
                found.append(happened(self.id, f"{item}:{int(done)}", done, f"{words} in {flat(course, 80)}", item=f"moodle:{item}"))
            if not done:
                due.append(waits(self.id, item, f"{'Submit' if kind == 'assign' else 'Finish'} {thing['name']}", "Submitted on Moodle" if kind == "assign" else "Quiz is finished", course, at))
        return found, due

    def assign(self, key, thing, at):
        """When it was handed in, or 0, and when it's due for this student."""
        last = self.call(key, "mod_assign_get_submission_status", assignid=thing["id"]).get("lastattempt") or {}
        done = [s["timemodified"] for s in (last.get("submission"), last.get("teamsubmission")) if s and s["status"] == "submitted"]
        return max(done, default=0), last.get("extensionduedate") or at

    def quiz(self, key, thing, at):
        try:
            tries = self.call(key, "mod_quiz_get_user_attempts", quizid=thing["id"], status="finished")["attempts"]
        except Refused:
            raise
        except Trouble:  # newer sites have it under another name
            tries = self.call(key, "mod_quiz_get_user_quiz_attempts", quizid=thing["id"], status="all")["attempts"]
        return max((t["timefinish"] for t in tries if t["state"] in ("finished", "submitted")), default=0), at


# ---------- all of them together ----------

class Apps:
    """Which apps are connected, and what was seen in them."""

    def __init__(self, karma):
        from . import google, study, work  # here, because they build on what's above

        every = [Gmail(), GitHub(), Moodle(), *study.apps(), *work.apps(), *google.apps()]
        self.karma, self.all = karma, {app.id: app for app in every}
        self.state = karma.state["apps"]  # app -> who, on, trouble, refused, events, due
        self.file = karma.store.folder / "apps.json"
        try:
            self.keys = json.loads(self.file.read_text())
        except (OSError, ValueError):
            self.keys = {}
        self.locks = {name: threading.Lock() for name in self.all}  # one look at a time
        self.next, self.slow = dict.fromkeys(self.all, 0.0), dict.fromkeys(self.all, 0)
        self.looked = dict.fromkeys(self.all, -IDLE)

    def save_keys(self):
        self.file.touch(mode=0o600)
        os.chmod(self.file, 0o600)
        self.file.write_text(json.dumps(self.keys))

    def find(self, name):
        if name not in self.all:
            raise Trouble(t("I can't connect to that."))
        return self.all[name]

    def on(self):
        """The apps Karma may look at now."""
        return [name for name in self.all if name in self.keys and self.state.get(name, {}).get("on")]

    def connect(self, name, given):
        app = self.find(name)
        with self.locks[name]:
            who, key = app.connect(given)
            with self.karma.lock:
                self.keys[name] = key
                self.save_keys()
                self.state[name] = {"who": who, "on": True, "trouble": "", "refused": False, "events": [], "due": []}
        self.look(name)

    def disconnect(self, name):
        app = self.find(name)
        with self.locks[name], self.karma.lock:
            self.keys.pop(name, None)
            self.save_keys()
            self.state.pop(name, None)
            app.close()

    def toggle(self, name):
        self.find(name)
        with self.karma.lock:
            if name in self.state:
                self.state[name]["on"] = not self.state[name]["on"]
                self.next[name] = 0.0

    def look(self, name):
        """See what's new in one app. Never raises: what went wrong is kept for the screen."""
        app = self.all[name]
        with self.locks[name]:
            with self.karma.lock:
                key, mine = self.keys.get(name), self.state.get(name)
                if not key or not mine or mine["refused"]:
                    return
                tasks = self.karma.unfinished()
                recent = time.time() - app.back
                since = max(min([t["created"] for t in tasks] + [recent]), time.time() - MAX_BACK)
                known = {e["id"] for e in mine["events"]}
                wanted = {c.get("item") for t in tasks for c in t["checks"]}
            before = (mine["trouble"], mine["due"], len(known))
            try:
                events, due = app.look(key, since, known, wanted)
                trouble, self.slow[name] = "", 0
            except Trouble as error:
                events, due, trouble = [], mine["due"], str(error)
                self.slow[name] += 1
                mine["refused"] = isinstance(error, Refused)
            except (KeyError, TypeError, ValueError, AttributeError, IndexError) as error:  # an answer in a shape nobody expected
                print(f"karma {name}: {type(error).__name__}: {error}")
                events, due, trouble = [], mine["due"], t("I couldn't read what {name} answered.", name=app.name)
                self.slow[name] += 1
            with self.karma.lock:
                first = min([t["created"] for t in self.karma.unfinished()] + [recent])
                kept = {e["id"]: e for e in mine["events"] + events if e["at"] >= first}
                mine.update(trouble=trouble, due=due, events=sorted(kept.values(), key=lambda e: e["at"])[-MAX_EVENTS:])
                self.looked[name] = time.monotonic()
                self.next[name] = time.monotonic() + min(SLOWEST, app.every * 2 ** self.slow[name])
                changed = before != (trouble, due, len(mine["events"]))
        if changed:
            self.karma.touch()

    def look_now(self):
        """Ask every app that may have something waiting, at the same time."""
        threads = [threading.Thread(target=self.look, args=(name,), daemon=True) for name in self.on() if name != "gmail"]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

    def follow(self, name):
        """Runs in its own thread, so that a slow app holds up nothing else."""
        while not self.karma.stop.wait(1.0):
            state = self.karma.state
            if state["started"] and not state["paused"] and name in self.on() and time.monotonic() >= self.next[name]:
                with self.karma.lock:
                    needed = any(t["target"] in ("*", f"@{name}") for t in self.karma.unfinished())
                if needed or time.monotonic() - self.looked[name] >= IDLE:
                    self.look(name)

    def start(self):
        for name in self.all:
            threading.Thread(target=self.follow, args=(name,), daemon=True).start()

    def due(self):
        """What waits for the user, soonest first."""
        items = [d for name in self.on() for d in self.state[name]["due"]]
        return sorted(items, key=lambda d: (not d["at"], d["at"]))

    def view(self):
        return [{"id": name, "name": app.name, "connected": name in self.keys and name in self.state, "gh": name == "github" and app.able(),
                 "sees": app.sees, "form": app.form, "kind": app.kind,
                 **{k: self.state.get(name, {}).get(k, blank) for k, blank in (("who", ""), ("on", False), ("trouble", ""), ("refused", False))}}
                for name, app in self.all.items()]
