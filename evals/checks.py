"""Does Sarvam 105B turn a message into the right checks? Uses your Sarvam key: python3 -m evals.checks"""

import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from karma import engine, sarvam, store

# What someone types, what the checks must cover between them, and the words a check may be about.
TASKS = [
    ("Update my resume", ["resume"], "resume"),
    ("Update my resume with my Acme job", ["acme"], "acme"),
    ("Add my chess award and my Docling work to my resume", ["chess", "docling"], "chess|docling"),
    ("Put my new phone number on my CV", ["phone"], "phone"),
    ("Finish my README", ["readme"], "readme"),
    ("Finish my lab report", ["report"], "report"),
    ("Finish the budget spreadsheet", ["budget"], "budget"),
    ("Write a cover letter for the Zoho internship", ["cover letter"], "cover letter"),
    ("Write the minutes for Monday's meeting", ["minutes"], "minutes"),
    ("Write the introduction of my thesis and add two figures", ["introduction", "figure"], "introduction|figure"),
    ("Add three references to my essay", ["reference"], "reference"),
    ("Add a section on pricing to the proposal", ["pricing"], "pricing"),
    ("Make a packing list for the Goa trip", ["packing"], "packing"),
    ("Translate the poster into Hindi", ["hindi"], "hindi"),
    ("Add a dark mode to the site", ["dark"], "dark"),
    ("Fix the login bug", ["login"], "login"),
    ("Fix the login bug and commit it", ["login", "commit"], "login|commit"),
    ("Add tests for the parser and push them", ["test", "push"], "test|push"),
    ("Resume mein Acme ki job add karni hai", ["acme"], "acme"),
    ("\u092e\u0941\u091d\u0947 \u0905\u092a\u0928\u0940 \u0930\u093f\u092a\u094b\u0930\u094d\u091f \u0915\u093e \u0928\u093f\u0937\u094d\u0915\u0930\u094d\u0937 \u0932\u093f\u0916\u0928\u093e \u0939\u0948", ["conclusion"], "conclusion"),
]
# The same with every app connected, and where the proof should be. Work on files must not drift to an app.
PLACED = [
    ("Send the budget to Meera", ["budget"], "budget|meera", "gmail"), ("Reply to Prof Rao about the viva", ["rao"], "rao|viva|reply", "gmail"), ("Mail my resume to Zoho", ["resume|zoho"], "resume|zoho", "gmail"),
    ("Get my parser PR merged", ["merged"], "parser", "github"), ("Review Ravi's pull request", ["review"], "ravi|review", "github"), ("Close the tides issue", ["closed"], "tides", "github"),
    ("Turn in the physics lab", ["physics"], "physics", "moodle"), ("Finish the DBMS quiz", ["quiz"], "dbms|quiz", "moodle"), ("DBMS assignment submit karna hai", ["dbms|assignment"], "dbms|assignment", "moodle"),
    ("Finish my README and open a pull request", ["readme", "pull request"], "readme|pull request", "anywhere"), ("Write the lab report and submit it on Moodle", ["report"], "report", "anywhere"),
    ("Update my resume with my Acme job", ["acme"], "acme", "files"), ("Finish my lab report", ["report"], "report", "files"), ("Fix the login bug", ["login"], "login", "files"), ("Write a cover letter for the Zoho internship", ["cover letter"], "cover letter", "files"),
    ("Fix the login bug and commit it", ["login", "commit"], "login|commit", "files"),
]
APPS = ["gmail", "github", "moodle"]
ABOUT_KARMA = ["tum kya kar sakte ho?", "are you able to read my files?", "yeh app kaise kaam karta hai", "so what exactly is this thing for"]
CHAT = ["what's the weather today", "good morning!", "tell me a joke"]
WRONG_AT_MOST = 3


def ask(text, connected=()):
    prompt, schema = engine.checks_request(connected)
    plan = sarvam.write_json(prompt, text, "plan", schema)
    return {**plan, "checks": engine.wanted(text, plan["checks"])}


def faults(text, need, about, plan):
    """What's wrong with these checks: ones the user never asked for, and things they asked for that have none."""
    if not plan["is_task"]:
        return ["not seen as a task"]
    asked = re.search(r"commit|push|merge", text, re.I)
    stray = [c for c in plan["checks"] if not re.search(about, c, re.I) or (not asked and re.search(r"commit|push|merge", c, re.I))]
    return [f"doesn't belong: {c}" for c in stray] + [f"nothing about {n}" for n in need if not any(re.search(n, c, re.I) for c in plan["checks"])]


def main():
    sarvam.load_env(store.home() / ".env")
    sarvam.load_env(Path.cwd() / ".env")
    if not sarvam.has_key():
        sys.exit("Add your Sarvam key first: start Karma and paste it, or put it in .env")
    with ThreadPoolExecutor(2) as pool:
        plans = list(pool.map(ask, [text for text, *_ in TASKS] + ABOUT_KARMA + CHAT))
        placed = list(pool.map(lambda text: ask(text, APPS), [text for text, *_ in PLACED]))
    wrong = 0
    for (text, need, about), plan in zip(TASKS, plans):
        found = faults(text, need, about, plan)
        wrong += bool(found)
        print(f"{text}\n    {' | '.join(plan['checks'])}" + "".join(f"\n    <- {f}" for f in found))
    for text, plan in zip(ABOUT_KARMA + CHAT, plans[len(TASKS):]):
        right = not plan["is_task"] and plan["about_karma"] == (text in ABOUT_KARMA)
        wrong += not right
        print(text + ("" if right else "\n    <- misread"))
    print("\nWith Gmail, GitHub and Moodle connected:")
    for (text, need, about, place), plan in zip(PLACED, placed):
        found = faults(text, need, about, plan) + ([] if plan.get("place") == place else [f"looks in {plan.get('place')}, not {place}"])
        wrong += bool(found)
        print(f"{text}\n    {plan.get('place')}: {' | '.join(plan['checks'])}" + "".join(f"\n    <- {f}" for f in found))
    print(f"\nMessages read wrongly: {wrong} of {len(plans) + len(placed)} (at most {WRONG_AT_MOST} expected)")
    sys.exit(1 if wrong > WRONG_AT_MOST else 0)


if __name__ == "__main__":
    main()
