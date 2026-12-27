"""What Karma says before it's asked: a brief each morning, loose ends it came across, and what's due soon.

All of it is worked out on this laptop, without a model.
"""

import calendar
import email.utils
import hashlib
import os
import re
import threading
import time
from collections import Counter
from datetime import date, datetime, timedelta
from datetime import time as moment
from pathlib import Path

from . import apps, files, indic
from .i18n import t

DAY = 86400.0
SCAN_EVERY = 60.0  # seconds between looks for loose ends, longer when a look is slow
MAX_LOAD = 0.02  # the share of the time those looks may take
RECENT = 14 * DAY  # a note nobody touched for longer is not a loose end but history
KEPT = apps.Gmail.back  # a promise is looked for in email no older than this
MOST_FILES, MOST_IN_FILE, MOST = 60, 2, 5  # files read, loose ends from each, and how many are shown
AT_ONCE = 20  # this many files written in the same minute were copied or cloned, not worked on
AWAKE = range(8, 22)  # the hours in which Karma may speak up by itself
SOON, LAST = DAY, 7 * 3600.0  # remind this long before something is due, and once more
NOTES = {".md", ".markdown", ".txt", ".tex", ".rst"}
NOT_NOTES = re.compile(r"(?i)(licen[sc]e|changelog|changes|contributing|code_of_conduct|security|history|requirements|.*template.*)\.")


# ---------- dates ----------

CUE = r"(?:by|before|until|till|due|on|for|this|next|coming)"
WEEKDAY = r"(?P<weekday>mon|tue|wed|thu|fri|sat|sun)"
WHOLE = r"(?:day|sday|nesday|rsday|urday)"
MONTH = r"(?P<month>jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)(?:uary|ruary|ch|il|e|y|ust|t|tember|ober|ember)?\b\.?"
NUMBER = r"(?P<number>\d{1,2})(?:st|nd|rd|th)?"
END = r"[\s.!]*$"
NAMED = [  # a day by name counts after a word such as "by", or as the last word: "the Sunday newsletter" isn't a deadline
    *(re.compile(rf"\b(?P<cue>{CUE}(?: {CUE})*) (?:the )?{form}\b") for form in (rf"{NUMBER}(?: of)? {MONTH}", rf"{MONTH} {NUMBER}", r"(?P<iso>20\d\d-\d\d-\d\d)")),
    re.compile(rf"\b(?P<cue>{CUE}(?: {CUE})*) {WEEKDAY}(?:s|rs|{WHOLE})?\b"),
    *(re.compile(rf"\b{form}{END}") for form in (rf"{WEEKDAY}{WHOLE}", rf"{NUMBER}(?: of)? {MONTH}", rf"{MONTH} {NUMBER}", r"(?P<iso>20\d\d-\d\d-\d\d)")),
]
HOUR = re.compile(r"\b(?:by|before|at|until|till) (?P<hour>1[0-2]|0?[1-9])(?:[:.](?P<minute>[0-5]\d))? ?(?P<half>am|pm)\b")
COUNTS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}


def end_of(day, at=moment(23, 59)):
    return datetime.combine(day, at).timestamp()


def from_day(text):
    """The end of a day written as 2026-12-28, or 0 for no day at all."""
    return end_of(date.fromisoformat(text)) if text else 0


def named_day(found, today):
    """The day a match stands for, or None when there's no such day."""
    part, cue = found.groupdict(), (found.groupdict().get("cue") or "").split()
    try:
        if part.get("iso"):
            day = date.fromisoformat(part["iso"])
        elif part.get("month"):
            month = [m.lower() for m in calendar.month_abbr].index(part["month"])
            day = date(today.year, month, int(part["number"]))
            day = day if day >= today else day.replace(year=today.year + 1)
        else:
            number = [d.lower() for d in calendar.day_abbr].index(part["weekday"])
            day = today + timedelta((number - today.weekday()) % 7)
            if "next" in cue:  # the one in next week, not the one that comes first
                day = today + timedelta(7 - today.weekday() + number)
    except ValueError:  # such as 31 February
        return None
    return max(today, day - timedelta(1)) if "before" in cue else day


def spoken_day(text, today):
    if re.search(r"\bday after tomorrow\b", text):
        return today + timedelta(2)
    if re.search(r"\btomorrow\b(?!'s)", text):
        return today + timedelta(1)
    if re.search(r"\b(today|tonight|end of (the )?day|eod)\b(?!'s)", text):
        return today
    if found := re.search(rf"\b(?:in|within) (\d{{1,2}}|{'|'.join(COUNTS)}) (day|week)s?\b", text):
        return today + timedelta((COUNTS.get(found[1]) or int(found[1])) * (7 if found[2] == "week" else 1))
    if re.search(r"\bthis weekend\b|\b(by|before|over|end of)( the| this)?( end of)?( the| this)? week(end)?\b(?!'s)", text):
        return today + timedelta(6 - today.weekday())
    if re.search(r"\bend of (the |this )?month\b", text):
        return today.replace(day=calendar.monthrange(today.year, today.month)[1])
    return None


def deadline(text, now=None):
    """When something is due, going by how people say it, or 0. A day without an hour lasts until it's over."""
    now = datetime.fromtimestamp(time.time() if now is None else now)
    if said := indic.in_english(text):
        text = f"{text} . {said}"
    text, today = re.sub(r"\s+", " ", text.lower().replace("\u2019", "'").replace(",", " ")), now.date()
    day = next((d for d in (named_day(m, today) for m in (form.search(text) for form in NAMED) if m) if d), None) or spoken_day(text, today)
    hour = HOUR.search(text)
    if not hour:
        return end_of(day) if day else 0
    at = moment(int(hour["hour"]) % 12 + 12 * (hour["half"] == "pm"), int(hour["minute"] or 0))
    if not day:
        day = today if datetime.combine(today, at) > now else today + timedelta(1)
    return end_of(day, at)


def day(at):
    """A day as people say it."""
    days = (date.fromtimestamp(at) - date.today()).days
    if near := {-1: "yesterday", 0: "today", 1: "tomorrow"}.get(days):
        return t(near)
    when = time.localtime(at)
    return f"{t(time.strftime('%a', when))} {when.tm_mday} {t(time.strftime('%b', when))}"


def due_label(at):
    """The day, and the hour when somebody named one."""
    hour = time.strftime("%H:%M", time.localtime(at))
    return day(at) + ("" if hour in ("23:59", "00:00") else ", " + time.strftime("%I:%M %p", time.localtime(at)).lstrip("0"))


# ---------- loose ends ----------

BOX = re.compile(r"\s*(?:[-*+]|\d+[.)])\s+\[ \]\s+(.+)")
TODO = re.compile(r"(?:^\s*(?:[-*+>%]\s*|//\s*|<!--\s*|#+\s*)?(?:TODO|FIXME)\b(?! ?lists?\b)(?:\([^)]*\))?[:\s-]*|\b(?:TODO|FIXME)(?:\([^)]*\))?:\s*)(.+)")
TEX_TODO = re.compile(r"\\todo(?:\[[^\]]*\])?\{([^{}]+)\}")
PROMISE = re.compile(
    r"\bI(?:['\u2019]ll| will|['\u2019]m going to| am going to) (?:also |then |just |definitely |try to |make sure to )*"
    r"((?:send|share|forward|finish|write|update|submit|review|fix|prepare|upload|check|complete|draft|book|call|follow up|get back|reply|add|make|put together|push|merge)\b[^.!?\n\u2026;]{3,110})")


def plain(text):
    """A line from a note as a person would say it, or "" when there's nothing in it to do."""
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)  # a link becomes its words
    text = re.sub(r"(\*\*|__|`|~~|-->|\*/)", "", text).strip(" \t*_-\u2013\u2014")
    if len(text) < 6 or len(text.split()) < 2 or text.endswith(":") or not text[0].isalnum() or not re.search(r"[^\W\d_]{3}", text):
        return ""
    text = text if len(text) <= 140 else text[:139].rsplit(" ", 1)[0] + "\u2026"
    return text[0].upper() + text[1:]


def loose_ends(text):
    """What a note says is still to do: boxes nobody ticked, and TODOs."""
    found, fenced = [], False
    for line in text.splitlines():
        if re.match(r"\s*(```|~~~)", line):
            fenced = not fenced
        if not fenced:
            hit = BOX.match(line) or TODO.search(line) or TEX_TODO.search(line)
            found.append(plain(hit[1]) if hit else "")
    return list(dict.fromkeys(filter(None, found)))


def first_name(address):
    """Who an email went to, the way the user would call them."""
    people = [p for p in email.utils.getaddresses([address]) if p[1]]
    if len(people) != 1:
        return ""
    return (people[0][0].split() or [people[0][1].split("@")[0]])[0].strip("'\",")


def promises(events):
    """What the user said they'd do in email they sent, unless a later one to the same people looks like they did."""
    found, now = [], time.time()
    for e in events:
        to = re.match(r'Sent an email to (.+?), subject "', e["text"])
        if not to or e["at"] < now - KEPT:
            continue
        for said in PROMISE.findall(e["more"]):
            who, about = first_name(to[1]), files.words(said) - {"you", "send", "share", "today", "tomorrow", "tonight", "back"}
            if any(later["at"] > e["at"] and to[1] in later["text"] and (not about or about & files.words(later["text"] + " " + later["more"])) for later in events):
                continue
            text = plain(re.sub(r"\byou\b", who or "them", re.sub(r"\byour\b", f"{who}'s" if who else "their", said)))
            if text:
                found.append({"key": f"{e['id']}:{said}", "text": text, "where": t("You told {who} {day}", who=who or t("them"), day=day(e["at"])), "path": "@gmail", "due": deadline(said, e["at"]), "at": e["at"]})
    return found


def worked_on(found, now):
    """The notes somebody wrote in lately, newest first. Many files from the same minute came from somewhere else."""
    minutes = Counter(mtime // 60_000_000_000 for mtime, _ in found.values())
    notes = [(info[0], path, info) for path, info in found.items()
             if Path(path).suffix.lower() in NOTES and now - info[0] / 1e9 < RECENT and minutes[info[0] // 60_000_000_000] < AT_ONCE and not NOT_NOTES.match(os.path.basename(path))]
    return [(path, info) for _, path, info in sorted(notes, reverse=True)[:MOST_FILES]]


def counted(number, one, many):
    """The sentence for one thing, or for several."""
    return t(one if number == 1 else many, n=number)


def named(names, most=2):
    """"Update my resume" and "Submit lab 3", and 2 more."""
    shown = f" {t('and')} ".join(f'"{n}"' for n in names[:most])
    return shown + (t(", and {n} more", n=len(names) - most) if len(names) > most else "")


class Ahead:
    """Speaks first, when there's a reason to."""

    def __init__(self, karma):
        self.karma, self.noticed, self.read = karma, [], {}  # read: path -> ((mtime, size), what was open in it)
        self.next_scan = self.next_look = 0.0

    # ---------- loose ends ----------

    def scan(self):
        """Look for loose ends in the notes the user worked on lately, and in email they sent."""
        karma, began = self.karma, time.monotonic()
        notes, read = [], {}
        for root in karma.roots():
            for path, info in worked_on(files.walk(root).files, time.time()):
                known = self.read.get(path)
                read[path] = known if known and known[0] == info else (info, loose_ends(files.read_text(path) or ""))
                notes += [{"key": f"{path}:{text}", "text": text, "where": karma.label(path), "path": path, "due": deadline(text, info[0] / 1e9), "at": info[0] / 1e9} for text in read[path][1]]
        with karma.lock:
            said = promises(karma.state["apps"]["gmail"]["events"]) if "gmail" in karma.apps.on() else []
        self.read, before = read, [n["id"] for n in self.noticed]
        self.noticed = [{**n, "id": hashlib.sha256(n.pop("key").encode()).hexdigest()[:16]} for n in sorted(said + notes, key=lambda n: -n["at"])]
        self.next_scan = time.monotonic() + max(SCAN_EVERY, (time.monotonic() - began) / MAX_LOAD)
        if before != [n["id"] for n in self.noticed]:
            karma.touch()

    def loose(self):
        """The loose ends worth showing: not on the list, not waved away, and not in a folder that's switched off."""
        state = self.karma.state
        settled = {*state["hushed"], *(m.get("noticed") for m in state["messages"] if m.get("kind") == "draft")}
        tasks = [self.karma.about(t) for t in state["tasks"]]

        def fits(n):
            words = files.words(n["text"])
            seen = "gmail" in self.karma.apps.on() if n["path"] == "@gmail" else self.karma.root_of(n["path"])
            return seen and n["id"] not in settled and not any(words and len(words & t) >= 0.7 * len(words) for t in tasks)

        shown, each = [], Counter()
        for n in filter(fits, self.noticed):
            each[n["path"]] += 1
            if each[n["path"]] <= MOST_IN_FILE and len(shown) < MOST:
                shown.append(n)
        return shown

    def hush(self, noticed):
        """Never bring this one up again."""
        with self.karma.lock:
            if noticed and noticed not in self.karma.state["hushed"]:
                self.karma.state["hushed"] = [*self.karma.state["hushed"], noticed][-500:]

    # ---------- what needs the user, and what to do first ----------

    def needs(self):
        """What waits for an answer from the user: plans first, as nothing is watched until they're agreed to, then questions, then drafts."""
        karma, state = self.karma, self.karma.state
        open_checks = {c["id"] for t in state["tasks"] for c in t["checks"] if not c["met"]}
        asked = [m for m in state["messages"] if m.get("kind") == "ask" and not m.get("answer") and m["check"] in open_checks]
        drafted = [m for m in state["messages"] if m.get("kind") == "suggestion" and state["suggestions"].get(m["suggestion"], {}).get("status") == "open"
                   and not karma.settled(state["suggestions"][m["suggestion"]])]
        return [m for m in state["messages"] if m.get("kind") == "draft"] + asked + drafted

    def first(self):
        """The one thing to start with, and why. None when nothing is open."""
        karma, now, today = self.karma, time.time(), str(date.today())
        tasks = [t for t in karma.unfinished() if t.get("later") != today]
        if not tasks:
            return None

        def met(t):
            return sum(c["met"] for c in t["checks"])

        def rank(t):
            due = t.get("due") or 0
            return (0, due) if due and due < now + 2 * DAY else (1, len(t["checks"]) - met(t)) if met(t) else (2, due) if due else (3, t["created"])

        task = min(tasks, key=rank)
        due, done, days = task.get("due") or 0, met(task), int((now - task["created"]) // DAY)
        why = (t("It was due {when}." if due < now else "It's due {when}.", when=due_label(due)) if due
               else t("You're {done} of {all} there, so it's close.", done=done, all=len(task["checks"])) if done
               else t("You added it {days} days ago and haven't started.", days=days) if days >= 2
               else t("It's been waiting the longest.") if len(tasks) > 1 else t("It's the only thing open."))
        check = next(c["id"] for c in task["checks"] if not c["met"])
        drafted = any(s["check"] == check and s["status"] == "open" for s in karma.state["suggestions"].values())
        return {"task": task["id"], "why": why, "check": check, "draft": bool(done) and not drafted and not task["target"].startswith("@")}

    def later(self, task_id):
        """Not today: suggest something else until tomorrow."""
        with self.karma.lock:
            self.karma.task(task_id)["later"] = str(date.today())

    # ---------- speaking up ----------

    def brief(self, asked=False):
        """Where things stand, in a few sentences, with the one thing to start with."""
        karma, state = self.karma, self.karma.state
        karma.apps.look_now()
        self.scan()
        with karma.lock:
            now, hour, midnight = time.time(), datetime.now().hour, end_of(date.today(), moment(0, 0))
            since = max(state["briefed_at"], midnight - 7 * DAY) if state["briefed_at"] < midnight else midnight
            open_tasks, needs, loose = karma.unfinished(), self.needs(), self.loose()
            waits = [d for d in karma.apps.due() if not any(c.get("item") == d["item"] for t in state["tasks"] for c in t["checks"])]
            finished = [e for e in state["log"] if e["kind"] == "finished" and e["at"] >= since]
            said = []
            if finished:
                done = named(list(dict.fromkeys(e["text"] for e in finished)))
                sentence = ("You finished {tasks} today." if all(e["at"] >= midnight for e in finished)
                            else "You finished {tasks} since the last brief." if state["briefed_at"] else "You finished {tasks} lately.")
                said.append(t(sentence, tasks=done))
            pressing = sorted((task for task in open_tasks if task.get("due") and task["due"] <= end_of(date.today() + timedelta(1))), key=lambda task: task["due"])
            for task in pressing[:2]:
                sentence = '"{name}" was due {when}.' if task["due"] < now else '"{name}" is due {when}.'
                said.append(t(sentence, name=task["name"], when=due_label(task["due"])))
            for task in pressing:
                task["reminded"] = max(task.get("reminded", 0), self.stage(task, now))
            if needs:
                said.append(counted(len(needs), "One thing needs your answer.", "{n} things need your answer."))
            if waits:
                said.append(counted(len(waits), "One thing waits for you in your apps.", "{n} things wait for you in your apps."))
            if loose:
                said.append(counted(len(loose), "I came across one loose end that isn't on your list.", "I came across {n} loose ends that aren't on your list."))
            if open_tasks and not pressing and not needs:
                said.append(counted(len(open_tasks), "I'm watching one task.", "I'm watching {n} tasks."))
            if not said and not asked:
                return
            state["briefed_at"] = now
            hello = t("Good morning" if 4 <= hour < 12 else "Good afternoon" if 12 <= hour < 17 else "Good evening")
            words = " ".join(said) or t("Nothing is waiting for you. Tell me what you want to get done.")
            state["messages"] = [m for m in state["messages"] if m.get("kind") != "brief"]
            karma.say(f"{hello}. {words}", kind="brief")
        if not asked:
            karma.tell(hello, words)

    def brief_due(self, now):
        """Once a day, from the hour the user picked. A laptop that was asleep then gets it when it wakes up."""
        state, today = self.karma.state, str(date.fromtimestamp(now))
        if not state["brief"] or state["briefed"] == today or time.strftime("%H:%M", time.localtime(now)) < state["brief"]:
            return False
        state["briefed"] = today
        return True

    @staticmethod
    def stage(task, now):
        """How close it is: 1 within a day, 2 within hours."""
        left = task["due"] - now
        return 0 if left > SOON else 1 if left > LAST else 2

    def remind(self, now):
        """Say when something on the list is due soon, twice at most."""
        karma = self.karma
        with karma.lock:
            close = [task for task in karma.unfinished() if task.get("due", 0) > now and self.stage(task, now) > task.get("reminded", 0)]
            for task in close:
                task["reminded"] = self.stage(task, now)
            if not close:
                return
            soonest = min(close, key=lambda task: task["due"])
            if len(close) == 1:
                left = [c["text"] for c in soonest["checks"] if not c["met"]]
                title = t('"{name}" is due {when}', name=soonest["name"], when=due_label(soonest["due"]))
                text = t("Still open: {checks}.", checks=", ".join(left))
                karma.say(f"{title}. {text}", kind="task", task=soonest["id"], open=True)
            else:
                title = t("{n} things are due soon", n=len(close))
                text = t("{names}. The first is due {when}.", names=named([task["name"] for task in close]), when=due_label(soonest["due"]))
                karma.say(f"{title}: {text}", kind="list")
        karma.touch()
        karma.tell(title, text)

    def arrivals(self):
        """Say when something new waits in an app. What was there when the app was connected is no news."""
        karma, state, new = self.karma, self.karma.state, []
        with karma.lock:
            for name in karma.apps.on():
                if not karma.apps.all[name].news:
                    continue
                here = {d["item"]: d for d in state["apps"][name]["due"]}
                known = state["known_due"].get(name)
                if known is not None:
                    new += [d for item, d in here.items() if item not in known]
                state["known_due"][name] = list(dict.fromkeys([*here, *(known or [])]))[:300]
            for gone in set(state["known_due"]) - set(karma.apps.on()):
                del state["known_due"][gone]
            new = [d for d in new if not any(c.get("item") == d["item"] for t in state["tasks"] for c in t["checks"])]
            if not new:
                return
            where = f" {t('and')} ".join(dict.fromkeys(karma.apps.all[d["app"]].name for d in new))
            title, text = t("New on {apps}", apps=where), named([d["name"] for d in new])
            state["messages"] = [m for m in state["messages"] if m.get("kind") != "due"]
            karma.say(f"{title}: {text}. " + t("Tap Add and I'll tick it off once it's done."), kind="due")
        karma.touch()
        karma.tell(title, text + ".")

    def introduce(self):
        """The first time there are loose ends, show them in the conversation too."""
        karma = self.karma
        with karma.lock:
            if karma.state["introduced"] or not self.loose():
                return
            karma.state["introduced"] = True
            karma.say(t("I had a look around. These are still open in your notes. Want me to watch any of them?"), kind="noticed")
        karma.touch()

    def step(self):
        """One turn of the loop. Each part does nothing most of the time."""
        state = self.karma.state
        if not state["started"] or state["paused"]:
            return
        if time.monotonic() >= self.next_scan:
            self.scan()
            self.introduce()
        if time.monotonic() < self.next_look:
            return
        self.next_look, now = time.monotonic() + 20, time.time()
        if self.brief_due(now):
            threading.Thread(target=self.morning, daemon=True).start()  # an app may take its time to answer
        elif time.localtime(now).tm_hour in AWAKE:
            self.remind(now)
            self.arrivals()

    def morning(self):
        with self.karma.at_work(t("Getting your day together")):
            self.brief()
