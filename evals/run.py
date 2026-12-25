"""Can Prism tell real work from a fake-out? Uses your Sarvam key: python3 -m evals.run"""

import sys
from pathlib import Path

from evals.cases import CASES
from karma import judge, sarvam, store


def main():
    sarvam.load_env(store.home() / ".env")
    sarvam.load_env(Path.cwd() / ".env")
    if not sarvam.has_key():
        sys.exit("Add your Sarvam key first: start Karma and paste it, or put it in .env")
    ticked = {True: 0, False: 0}
    asked = {True: 0, False: 0}
    total = {True: 0, False: 0}
    print(f"{'case':36}{'should':10}{'prism':>7}  karma")
    for name, task, check, before, after, real in CASES:
        result = judge.judge(task, judge.make_diff(before, after, "file"), [check])[0]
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
