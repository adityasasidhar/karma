"""Can Prism tell real work from a fake-out? Uses your Sarvam key: python3 -m evals.run"""

import sys
from pathlib import Path

from evals.cases import APPS, CASES, COMMITS
from karma import engine, files, judge, sarvam, store


def show(task, check, before, after, name="file", commits=()):
    """One change as the app would show it to Prism."""
    diff = judge.make_diff(before, after, name)
    added = [line[1:].strip() for line in diff.splitlines()[2:] if line.startswith("+")]
    now = judge.as_it_is(after, [line for line in added if line], files.words(f"{task} {check}"), name)
    return judge.fit(commits, [(1, diff, now)] if diff else [], engine.MAX_EVIDENCE)


def main():
    sarvam.load_env(store.home() / ".env")
    sarvam.load_env(Path.cwd() / ".env")
    if not sarvam.has_key():
        sys.exit("Add your Sarvam key first: start Karma and paste it, or put it in .env")
    ticked = {True: 0, False: 0}
    asked = {True: 0, False: 0}
    total = {True: 0, False: 0}
    print(f"{'case':36}{'should':10}{'prism':>7}  karma")
    cases = [(name, task, check, show(task, check, before, after), real) for name, task, check, before, after, real in CASES]
    for name, task, check, commit, before, after, real in COMMITS:
        cases.append((name, task, check, show(task, check, before, after, "site/login.py", [judge.show_commits("site", commit)]), real))
    cases += [(name, task, check, judge.show_app(app, [{"text": text, "more": more}]), real) for name, task, check, app, text, more, real in APPS]
    for name, task, check, evidence, real in cases:
        result = judge.judge(task, evidence, [check])[0]
        action = result["action"]
        total[real] += 1
        ticked[real] += action == "tick"
        asked[real] += action == "ask"
        flag = "" if (action == "tick") == real else ("  <- wrongly ticked" if not real else "  <- not ticked")
        print(f"{name:36}{'tick' if real else 'leave':10}{result['probability']:7.2f}  {action}{flag}")
    print(f"\nReal work ticked:   {ticked[True]} of {total[True]}, and asked about {asked[True]}")
    print(f"Fake-outs ticked:   {ticked[False]} of {total[False]} (this must be 0), and asked about {asked[False]}")
    sys.exit(1 if ticked[False] else 0)


if __name__ == "__main__":
    main()
