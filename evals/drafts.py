"""Does Sarvam 105B draft the piece that's missing? Uses your Sarvam key: python3 -m evals.drafts"""

import os
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from karma import engine, sarvam, store

RUNS = 3
# name, file, task, check, before, after, words of which one must appear. The people and companies are made up.
CASES = [
    ("resume, second item", "resume.md", "Update resume with new job and open source work", "Shows Docling open source work",
     "# Asha Rao\n\n## Experience\nIntern, Beta Labs (2024)\n\n## Open source\n\n## Education\nB.Tech, ABC College\n",
     "# Asha Rao\n\n## Experience\nSoftware Engineer, Acme (2026)\n- Built the search service\n\nIntern, Beta Labs (2024)\n\n## Open source\n\n## Education\nB.Tech, ABC College\n",
     ["docling"]),
    ("resume, nothing done yet", "resume.md", "Update my resume", "Shows the Acme engineer role", "# Asha Rao\n\n## Experience\n\n## Education\n", None, ["acme"]),
    ("README demo link", "README.md", "Finish the README", "Demo video is linked", "# Orbit\n\nA small tool for tracking tides.\n\n## Demo\n",
     "# Orbit\n\nA small tool for tracking tides.\n\n## Demo\n\n## Setup\n\n1. `uv sync`\n2. `uv run orbit`\n", ["demo", "video"]),
    ("report conclusion", "report.md", "Write the project report", "Report has a conclusion", "# Report\n\n## Results\n\n## Conclusion\n",
     "# Report\n\n## Results\nTides were predicted within 4 cm.\n\n## Conclusion\n", ["predict", "tide", "conclusion", "4 cm"]),
    ("LaTeX limitations", "paper.tex", "Finish the paper", "Limitations are discussed", "\\section{Method}\n\n\\section{Limitations}\n\\end{document}\n",
     "\\section{Method}\nWe train on 40 tide gauges from one coast.\n\n\\section{Limitations}\n\\end{document}\n", ["limit", "only", "one coast", "generali"]),
    ("plain notes", "goa.txt", "Plan the Goa trip", "Hotel booking is noted", "Goa trip\n", "Goa trip\nFlight: 12 Jan, 7 am\n", ["hotel"]),
]


def run(folder, case):
    """Draft RUNS times through the app's own code. Returns (text, heading) pairs."""
    _, name, task, check, before, after, _ = case
    file = folder / "work" / name
    file.parent.mkdir(parents=True)
    file.write_text(before)
    karma = engine.Karma(store.Store(folder / "data"))
    karma.set_folders([str(file.parent)])
    karma.begin()
    message = karma.say(kind="draft", name=task, checks=[check], options=[])
    karma.confirm(message["id"], task, [check], str(file))
    file.write_text(after or before)
    made, tracked = [], karma.state["tasks"][0]
    for _ in range(RUNS):
        try:
            karma.draft(tracked["id"], tracked["checks"][0]["id"])
            item = karma.suggestion(karma.state["messages"][-1]["suggestion"])
            made.append((item["text"], item["after"]))
        except engine.Problem as error:
            made.append((str(error), None))
    return made


def main():
    sarvam.load_env(store.home() / ".env")
    sarvam.load_env(Path.cwd() / ".env")
    if not sarvam.has_key():
        sys.exit("Add your Sarvam key first: start Karma and paste it, or put it in .env")
    good = 0
    with tempfile.TemporaryDirectory() as temp, ThreadPoolExecutor(2) as pool:
        root = Path(os.path.realpath(temp))
        jobs = [pool.submit(run, root / str(i), case) for i, case in enumerate(CASES)]
        for case, job in zip(CASES, jobs):
            print(f"\n{case[0]}: {case[3]}")
            for text, heading in job.result():
                fits = heading is not None and any(word in text.lower() for word in case[6])
                good += fits
                print(f"  {'ok  ' if fits else 'MISS'} {text!r}, under {heading or 'the end'}")
    total = len(CASES) * RUNS
    print(f"\nDrafts about the missing piece: {good} of {total} (at least {total - 2} expected)")
    sys.exit(0 if good >= total - 2 else 1)


if __name__ == "__main__":
    main()
