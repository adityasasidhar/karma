"""Apps for study and practice: a calendar, Codeforces, LeetCode and Canvas."""

import json
import re
import time
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote, urlencode, urlsplit
from zoneinfo import ZoneInfo

from .apps import LOCAL, App, Refused, Trouble, fetch, fetch_json, flat, happened, seconds, site_of, waits
from .i18n import t

CODEFORCES = "https://codeforces.com/api"
LEETCODE = "https://leetcode.com/graphql"
DAY = 86400
AHEAD = 14 * DAY  # how far ahead the calendar is read
WEEKDAYS = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")


# ---------- a calendar, by its secret address ----------

def unfold(text):
    """A calendar's lines, with the ones it broke in two put back together."""
    return re.sub(r"\r?\n[ \t]", "", text).splitlines()


def events_in(text):
    """Each event as {NAME: (parameters, value)}, and the dates it skips."""
    event, inner = None, 0
    for line in unfold(text):
        if line == "BEGIN:VEVENT":
            event = {"EXDATE": []}
        elif event is None:
            continue
        elif line.startswith("BEGIN:"):
            inner += 1  # an alarm inside the event has a summary of its own
        elif line.startswith("END:") and inner:
            inner -= 1
        elif line == "END:VEVENT":
            yield event
            event = None
        elif not inner and ":" in line:
            head, value = line.split(":", 1)
            name, *given = head.split(";")
            field = (dict(g.split("=", 1) for g in given if "=" in g), value)
            if name == "EXDATE":
                event[name] += [(field[0], v) for v in value.split(",")]
            else:
                event[name] = field


def moment(field):
    """A time in a calendar, with its time zone, and whether it is a whole day."""
    given, value = field
    if len(value) == 8:
        return datetime.strptime(value, "%Y%m%d"), True
    at = datetime.strptime(value[:15], "%Y%m%dT%H%M%S")
    if value.endswith("Z"):
        return at.replace(tzinfo=timezone.utc), False
    try:
        return at.replace(tzinfo=ZoneInfo(given["TZID"].strip('"'))), False
    except (KeyError, ValueError, OSError):  # no zone, or one this computer doesn't know: take it as local
        return at, False


def stamp_of(at, whole):
    """A whole day lasts until it's over."""
    return (at.replace(hour=23, minute=59) if whole else at).timestamp()


def times(first, rule, until_stamp):
    """When a repeating event happens, up to a time. Covers what calendars make from their own menus."""
    parts = dict(p.split("=", 1) for p in rule.split(";") if "=" in p)
    often, step = parts.get("FREQ"), int(parts.get("INTERVAL", 1))
    count = int(parts["COUNT"]) if "COUNT" in parts else None
    last = until_stamp
    if "UNTIL" in parts:
        end, whole = moment(({}, parts["UNTIL"]))
        last = min(last, stamp_of(end, whole))
    days = [d for d in parts.get("BYDAY", "").split(",") if d]
    made = 0
    for n in range(20_000):
        if often == "DAILY":
            found = [first + timedelta(n * step)]
        elif often == "WEEKLY":
            monday = first - timedelta(first.weekday()) + timedelta(7 * n * step)
            found = [monday + timedelta(WEEKDAYS.index(d)) for d in sorted(days, key=WEEKDAYS.index)] or [first + timedelta(7 * n * step)]
        elif often in ("MONTHLY", "YEARLY"):
            months = first.month - 1 + n * step * (12 if often == "YEARLY" else 1)
            year, month = first.year + months // 12, months % 12 + 1
            found = []
            if often == "MONTHLY" and days:
                for d in days:  # such as 2TU, the second Tuesday, or -1FR, the last Friday
                    which, weekday = int(d[:-2] or 1), WEEKDAYS.index(d[-2:])
                    all_of = [x for x in range(1, 32) if exists(year, month, x) and date(year, month, x).weekday() == weekday]
                    if -len(all_of) <= which <= len(all_of) and which:
                        found.append(first.replace(year=year, month=month, day=all_of[which - 1 if which > 0 else which]))
            elif exists(year, month, first.day):
                found = [first.replace(year=year, month=month)]
        else:
            found = [first] if n == 0 else []
            if n:
                return
        for at in found:
            if at < first:
                continue
            if at.timestamp() > last or (count is not None and made >= count):
                return
            made += 1
            yield at


def exists(year, month, day):
    try:
        date(year, month, day)
        return True
    except ValueError:
        return False


def coming(text, start, end):
    """What happens between two times, as (key, title, time)."""
    events = list(events_in(text))
    moved = {(e["UID"][1], stamp_of(*moment(e["RECURRENCE-ID"]))) for e in events if "UID" in e and "RECURRENCE-ID" in e}
    found = []
    for event in events:
        try:
            if "DTSTART" not in event or event.get("STATUS", ({}, ""))[1] == "CANCELLED":
                continue
            first, whole = moment(event["DTSTART"])
            uid = event.get("UID", ({}, ""))[1]
            title = event.get("SUMMARY", ({}, ""))[1].replace("\\,", ",").replace("\\;", ";").replace("\\n", " ").replace("\\\\", "\\")
            repeats = "RRULE" in event and "RECURRENCE-ID" not in event
            skipped = {stamp_of(*moment(x)) for x in event["EXDATE"]}
            for at in times(first, event["RRULE"][1], end + DAY) if repeats else [first]:
                when = stamp_of(at, whole)
                if start <= when <= end and when not in skipped and not (repeats and (uid, when) in moved):
                    found.append((f"{uid}:{int(when)}", title or "Something in your calendar", when))
        except (ValueError, KeyError, OverflowError):
            continue  # one odd event must not hide the others
    return sorted(found, key=lambda f: f[2])


class Calendar(App):
    id, name, every = "calendar", "Calendar", 900.0
    kind = "Planning"
    sees = "what's coming up in their calendar"
    says = "I look at what's coming in the next two weeks. A calendar can't show that something got done, so for that I watch your work. In live mode, Sarvam hears what's coming up."
    proves, news = False, False  # a new day of a weekly class is no news, and an event passing proves nothing
    form = {"steps": "Paste your calendar's secret address. In Google Calendar: Settings, pick your calendar, then \"Secret address in iCal format\". Outlook and Apple calendars have a link like it.",
            "link": ["Open Google Calendar's settings", "https://calendar.google.com/calendar/r/settings"],
            "fields": [{"name": "address", "label": "Secret iCal address", "secret": True}],
            "note": "Anyone with this address can read your calendar. It's saved only on this laptop."}

    def connect(self, given):
        address = re.sub(r"^webcals?://", "https://", str(given.get("address", "")).strip())
        url = urlsplit(address)
        if url.scheme != "https" and url.hostname not in LOCAL:
            raise Trouble(t("Paste the whole address. It starts with https:// or webcal://."))
        key = {"address": address}
        text = self.read(key)
        name = next((line.split(":", 1)[1] for line in unfold(text) if line.startswith("X-WR-CALNAME:")), url.hostname)
        return flat(name, 60), key

    def read(self, key):
        try:
            text = fetch(self.name, key["address"], headers={"Accept": "text/calendar"}).decode("utf-8", "replace")
        except Trouble as error:
            if error.code in (403, 404):
                raise Refused(t("That calendar address doesn't work any more.")) from error
            raise
        if "BEGIN:VCALENDAR" not in text:
            raise Trouble(t("That address doesn't lead to a calendar. Copy the one that ends in .ics."))
        return text

    def look(self, key, since, known, wanted):
        now = time.time()
        return [], [waits(self.id, uid, title, f"{flat(title, 80)} is done", "In your calendar", at) for uid, title, at in coming(self.read(key), now, now + AHEAD)[:20]]


# ---------- Codeforces ----------

class Codeforces(App):
    id, name, every = "codeforces", "Codeforces", 300.0
    kind = "Coding practice"
    sees = "problems they solve on Codeforces"
    says = "I look at the problems you solve there, and send Sarvam what's new when a task may need it."
    waiting = False
    form = {"steps": "Type your Codeforces handle. What you submit there is public, so there's no password.",
            "fields": [{"name": "handle", "label": "Codeforces handle"}]}

    def ask(self, method, **given):
        try:
            reply = fetch_json(self.name, f"{CODEFORCES}/{method}?{urlencode(given)}")
        except Trouble as error:
            if error.code == 400:
                raise Trouble(t("Codeforces doesn't know that handle.")) from error
            raise
        if reply.get("status") != "OK":
            raise Trouble(t("Codeforces said: {words}", words=flat(reply.get("comment"))))
        return reply["result"]

    def connect(self, given):
        handle = str(given.get("handle", "")).strip()
        if not re.fullmatch(r"[\w.-]{2,30}", handle):
            raise Trouble(t("Type your Codeforces handle."))
        handle = self.ask("user.info", handles=handle)[0]["handle"]
        return handle, {"handle": handle}

    def look(self, key, since, known, wanted):
        solved = {}
        for sent in self.ask("user.status", handle=key["handle"], **{"from": 1, "count": 100}):
            problem, at = sent["problem"], sent["creationTimeSeconds"]
            if sent.get("verdict") != "OK" or at < since:
                continue
            code = f"{problem.get('contestId', '')}{problem.get('index', '')}"
            rating = f", rated {problem['rating']}" if problem.get("rating") else ""
            solved[code] = happened(self.id, code, at, f'Solved the Codeforces problem {code} "{flat(problem["name"], 100)}"{rating}')
        return list(solved.values()), []


# ---------- LeetCode ----------

class LeetCode(App):
    id, name, every = "leetcode", "LeetCode", 300.0
    kind = "Coding practice"
    sees = "problems they solve on LeetCode"
    says = "I look at the last 20 problems you solved there, and send Sarvam what's new when a task may need it."
    waiting = False
    form = {"steps": "Type your LeetCode username. Your recent solutions are public, so there's no password. Your profile has to show them.",
            "fields": [{"name": "user", "label": "LeetCode username"}]}

    def ask(self, query, **variables):
        body = json.dumps({"query": query, "variables": variables}).encode()
        reply = fetch_json(self.name, LEETCODE, body, {"Content-Type": "application/json", "Referer": "https://leetcode.com/"})
        if not reply.get("data"):
            raise Trouble(t("LeetCode couldn't answer that."))
        return reply["data"]

    def connect(self, given):
        user = str(given.get("user", "")).strip()
        if not re.fullmatch(r"[\w.-]{2,40}", user):
            raise Trouble(t("Type your LeetCode username."))
        try:
            found = self.ask("query($user: String!) { matchedUser(username: $user) { username } }", user=user)["matchedUser"]
        except Trouble as error:
            raise Trouble(t("LeetCode doesn't know that username, or isn't answering.")) from error
        if not found:
            raise Trouble(t("LeetCode doesn't know that username."))
        return found["username"], {"user": found["username"]}

    def look(self, key, since, known, wanted):
        data = self.ask("query($user: String!) { recentAcSubmissionList(username: $user, limit: 20) { title titleSlug timestamp } }", user=key["user"])
        solved = {}
        for sent in data["recentAcSubmissionList"] or []:
            at = float(sent["timestamp"])
            if at >= since:
                solved[sent["titleSlug"]] = happened(self.id, sent["titleSlug"], at, f'Solved the LeetCode problem "{flat(sent["title"], 100)}"')
        return list(solved.values()), []


# ---------- Canvas ----------

class Canvas(App):
    id, name, every = "canvas", "Canvas", 300.0
    sees = "assignments they hand in on Canvas"
    says = "I look at your assignments, and send Sarvam what you hand in when a task may need it."
    OPEN_FOR = 14 * DAY
    MOST = 12  # courses looked at in one go
    form = {"steps": "In Canvas, open Account, then Settings, and pick \"New access token\". Some colleges switch this off.",
            "fields": [{"name": "site", "label": "Canvas address, such as canvas.college.edu"}, {"name": "token", "label": "Access token", "secret": True}],
            "note": "The token could do more than read, but Karma only reads. It's saved only on this laptop."}

    def call(self, key, path, **given):
        query = f"?{urlencode(given, doseq=True)}" if given else ""
        return fetch_json(self.name, f"{key['site']}/api/v1/{path}{query}", headers={"Authorization": f"Bearer {key['token']}"})

    def connect(self, given):
        site = site_of(str(given.get("site", "")), self.name, "canvas.yourcollege.edu", "token")
        token = str(given.get("token", "")).strip()
        if not re.fullmatch(r"[\w~-]{20,200}", token):
            raise Trouble(t("That doesn't look like a Canvas access token."))
        key = {"site": site, "token": token}
        return flat(self.call(key, "users/self")["name"], 60), key

    def look(self, key, since, known, wanted):
        now, found, due = time.time(), [], []
        for course in self.call(key, "courses", enrollment_state="active", per_page=50)[:self.MOST]:
            if "name" not in course:
                continue  # a course that isn't open yet comes without one
            for thing in self.call(key, f"courses/{quote(str(course['id']))}/assignments", **{"include[]": "submission", "order_by": "due_at", "per_page": 100}):
                if set(thing.get("submission_types") or []) <= {"none", "not_graded", "on_paper"}:
                    continue
                item, name = f"{course['id']}:{thing['id']}", flat(thing["name"], 120)
                done = seconds((thing.get("submission") or {}).get("submitted_at"))
                at = seconds(thing.get("due_at"))
                if done >= since:
                    found.append(happened(self.id, item, done, f'Submitted the assignment "{name}" in {flat(course["name"], 80)}', item=f"canvas:{item}"))
                if not done and (not at or at > now - self.OPEN_FOR or f"canvas:{item}" in wanted):
                    due.append(waits(self.id, item, f"Submit {thing['name']}", "Submitted on Canvas", course["name"], at))
        return found, due


def apps():
    return [Calendar(), Codeforces(), LeetCode(), Canvas()]
