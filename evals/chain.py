"""From what someone types to the tick: 105B writes the checks, they work, Prism judges. Uses your Sarvam key: python3 -m evals.chain

The checks come out a little different each time. For a steadier answer, say how many passes to make: python3 -m evals.chain 3
"""

import os
import subprocess
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from evals.chain_cases import CHAIN, FRESH
from karma import engine, sarvam, store

MINUTE = 61  # one pass asks 105B once for each case, and the smallest Sarvam plan allows 60 requests a minute
MISSED_AT_MOST = 0.15  # of the work that was really done
ASKED_AT_MOST = 0.25  # of the work that wasn't


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else data.encode())


def git(folder, *args):
    subprocess.run(["git", "-C", str(folder), "-c", "user.name=a", "-c", "user.email=a@b.c", "-c", "commit.gpgsign=false", *args], check=True, capture_output=True)


def patiently(work, *args):
    """Do it again a little later when Sarvam says that's too many requests."""
    for _ in range(5):
        try:
            return work(*args)
        except sarvam.SarvamError as error:
            if "429" not in str(error):
                raise
            time.sleep(12)
    return work(*args)


def run(folder, case, plan=None):
    """One task through the app's own code. Returns what came of it and the checks with their scores."""
    _, message, name, before, after, _, commit, noise = (*case, None, None)[:8]
    work = folder / "work"
    save(work / name, before) if before is not None else save(work / "about.txt", "hello\n")
    git(work, "init", "-q")
    git(work, "add", ".")
    git(work, "commit", "-qm", "start")
    karma = engine.Karma(store.Store(folder / "data"))
    karma.state["notify"] = False
    karma.set_folders([str(work)])
    karma.begin()
    if plan:
        karma.say(kind="draft", name=plan[0], checks=plan[1], options=[])
    else:
        patiently(karma.plan, message)
    draft = karma.state["messages"][-1]
    if draft.get("kind") != "draft":
        return "not a task", []
    karma.confirm(draft["id"], draft["name"], draft["checks"], "*")  # looking anywhere is the hardest
    save(work / name, after)
    for path, text in (noise or {}).items():
        save(work / path, text)
    if commit:
        git(work, "add", ".")
        git(work, "commit", "-qm", commit)
    task = karma.state["tasks"][0]
    patiently(karma.judge_task, task, "now")
    asked = any(m.get("kind") == "ask" for m in karma.state["messages"])
    result = "finished" if all(c["met"] for c in task["checks"]) else "asked" if asked else "quiet"
    karma.store.db.close()
    return result, [f"{c['text']} {c.get('probability', 0):.2f}" for c in task["checks"]]


def report(cases, results):
    """Print each case, the wrong ones with their checks. Returns how often each thing happened, as (really done?, result)."""
    seen = Counter()
    for case, got in zip(cases, results):
        real = case[5]
        seen.update((real, result) for result, _ in got)
        fine = all((result == "finished") == real for result, _ in got)
        print(f"{'ok  ' if fine else 'MISS' if real else 'BAD '} {case[0]:34}{'should finish' if real else 'should not':15}{', '.join(result for result, _ in got)}")
        for line in dict.fromkeys(" | ".join(checks) for result, checks in got if result != ("finished" if real else "quiet")):
            print(f"       {line}")
    return seen


def main():
    sarvam.load_env(store.home() / ".env")
    sarvam.load_env(Path.cwd() / ".env")
    if not sarvam.has_key():
        sys.exit("Add your Sarvam key first: start Karma and paste it, or put it in .env")
    cases, passes, results = CHAIN + FRESH, int(sys.argv[1]) if len(sys.argv) > 1 else 1, []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp, ThreadPoolExecutor(3) as pool:
        root = Path(os.path.realpath(temp))
        for n in range(passes):
            began = time.time()
            results.append(list(pool.map(lambda i: run(root / f"{i}-{n}", cases[i]), range(len(cases)))))
            if n < passes - 1:
                time.sleep(max(0, MINUTE - (time.time() - began)))
    seen = report(cases, list(zip(*results)))
    done, open_ = (sum(n for (real, _), n in seen.items() if real == which) for which in (True, False))
    wrong, missed, asked = seen[False, "finished"], done - seen[True, "finished"], seen[False, "asked"]
    print(f"\nFinished when it wasn't done: {wrong} of {open_} (this must be 0)")
    print(f"Not finished when it was:     {missed} of {done}, though it asked about {seen[True, 'asked']} (at most {MISSED_AT_MOST:.0%} expected)")
    print(f"Asked when it wasn't done:    {asked} of {open_} (at most {ASKED_AT_MOST:.0%} expected)")
    sys.exit(1 if wrong or missed > done * MISSED_AT_MOST or asked > open_ * ASKED_AT_MOST else 0)


if __name__ == "__main__":
    main()
