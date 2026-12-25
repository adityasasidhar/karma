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
ABOUT_KARMA = ["tum kya kar sakte ho?", "are you able to read my files?", "yeh app kaise kaam karta hai", "so what exactly is this thing for"]
CHAT = ["what's the weather today", "good morning!", "tell me a joke"]
WRONG_AT_MOST = 2


def ask(text):
    plan = sarvam.write_json(engine.CHECKS_PROMPT, text, "plan", engine.CHECKS_SCHEMA)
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
    wrong = 0
    for (text, need, about), plan in zip(TASKS, plans):
        found = faults(text, need, about, plan)
        wrong += bool(found)
        print(f"{text}\n    {' | '.join(plan['checks'])}" + "".join(f"\n    <- {f}" for f in found))
    for text, plan in zip(ABOUT_KARMA + CHAT, plans[len(TASKS):]):
        right = not plan["is_task"] and plan["about_karma"] == (text in ABOUT_KARMA)
        wrong += not right
        print(text + ("" if right else "\n    <- misread"))
    print(f"\nMessages read wrongly: {wrong} of {len(plans)} (at most {WRONG_AT_MOST} expected)")
    sys.exit(1 if wrong > WRONG_AT_MOST else 0)


if __name__ == "__main__":
    main()
