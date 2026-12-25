"""Ask Sarvam Prism whether a change proves that a task's checks are met."""

import difflib
import re

from . import files, sarvam

MODEL = "sarvam-prism"

TICK_AT = 0.90  # at or above: Karma ticks the check by itself
ASK_AT = 0.50  # from here up to TICK_AT: Karma asks the user
MAX_FILE = 8_000  # characters of one file shown as it is now
MAX_ASIDE = 300  # characters of a change that seems to have nothing to do with the task
NOW = "The changed files as they are now:"
SECOND_LOOK = {  # asked about each check too, to catch a tick that's too early. Wordings chosen by trying them on evals.chain
    "left": "Is any part of this still left to do",
    "agree": "Looking at the files as they are now, would the person who asked agree that this is finished",
    "touched": "Did the lines that were added or removed change this",
    "apart": "Do none of the lines that were added or removed have to do with this",
}
YES_AT = 0.90  # how sure Prism must be that something said aloud was a yes

SECRETS = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S),
    re.compile(r"\b(?:sk|hf|ghp|gho|github_pat|xox[bap]|glpat|ntn|KGAT)[-_][A-Za-z0-9_\-]{12,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"(?i)(?:api[_-]?key|secret|token|passw(?:or)?d)[\"']?\s*[:=]\s*\S+"),
]


def redact(text):
    for pattern in SECRETS:
        text = pattern.sub("[REDACTED]", text)
    return text


def make_diff(before, after, name="file"):
    # Redact before diffing: a multi-line key split by diff markers is harder to spot.
    lines = difflib.unified_diff(
        redact(before).splitlines(), redact(after).splitlines(), name, name, lineterm="", n=3
    )
    return "\n".join(lines)


def show_commits(repo, commits):
    # As added lines, because those are what Prism is told to take as evidence.
    return f"New commits in {repo}:\n" + "\n".join("+" + line for line in redact(commits).splitlines())


def show_app(name, events):
    """What the user did in a connected app, as added lines too. Each one stays on its own line."""
    return redact("\n".join([f"New in {name}:", *(f"+{e['text']}" + (f'. It says: "{e["more"]}"' if e["more"] else "") for e in events)]))


def as_it_is(text, added, wanted, name, limit=MAX_FILE):
    """A changed file as it is now, so Prism can see what the diff doesn't show, such as a part that's still empty.

    A long one keeps the lines that mention what the task is about, then its headings, then what's around each change.
    """
    lines, new = redact(text).splitlines(), set(added)
    if sum(len(line) + 1 for line in lines) > limit:
        tests = (lambda i: wanted & files.words(lines[i]), lambda i: re.match(r"\s*(#{1,6} |\\\w*section)", lines[i]),
                 lambda i: any(line.strip() in new for line in lines[max(0, i - 8):i + 9]))
        keep, room = set(), limit
        for i in (i for test in tests for i in range(len(lines)) if test(i)):
            if i not in keep and len(lines[i]) < room:
                keep.add(i)
                room -= len(lines[i]) + 1
        lines = [line if i in keep else None for i, line in enumerate(lines)]
        lines = [line if line is not None else "[...]" for i, line in enumerate(lines) if line is not None or i == 0 or lines[i - 1] is not None]
    return f"=== {name} ===\n" + "\n".join(lines)


def fit(first, parts, limit):
    """Everything Prism is shown, as one text. Parts are (how much it has to do with the task, what changed, the file now), best first.

    Each may take up to half of the room left, so the first can't use it all. Next to files that fit the task, the others are kept short.
    """
    changes, now, room, left_out = list(first), [], limit - sum(map(len, first)), 0
    for score, change, body in parts:
        if room < 2 * MAX_ASIDE:
            left_out += 1
            continue
        aside = not score and parts[0][0]
        body, most = "" if aside else body, MAX_ASIDE if aside else room // 2
        change = change if len(change) <= most else change[:most] + "\n[cut]"
        changes.append(change)
        room -= len(change)
        if body and len(body) <= room // 2:
            now.append(body)
            room -= len(body)
    if left_out:
        changes.append(f"{left_out} more changed files aren't shown.")
    text = "\n\n".join(changes)[:limit]
    return text + (f"\n\n{NOW}\n\n" + "\n\n".join(now) if now else "")


def build_request(asked, evidence, checks):
    """Is each check met, and is there a reason to doubt it? Prism goes by the question far more than by the criteria, so each doubt is a question."""
    questions = {}
    for i, check in enumerate(checks):
        questions[f"check_{i}"] = {
            "type": "noul",
            "instructions": f"Does the change fully satisfy this check: {check}",
            "criteria": {
                "true": "Lines added or edited in the diff are direct evidence that the check is met",
                "false": "The diff is unrelated, only partly done, cosmetic, a placeholder, or a stated intention",
            },
        }
        for key, question in SECOND_LOOK.items():
            questions[f"{key}_{i}"] = {"type": "noul", "instructions": f"{question}: {check}"}
    return {"model": MODEL, "state": {"task": redact(asked), "diff": redact(evidence)}, "questions": questions}


def doubtful(left, agree, touched, apart):
    """Something is still to do, or it was there already and the work was on something else. That last one takes both answers, as each alone is often wrong."""
    return left >= 0.5 or agree < 0.5 or (apart >= 0.5 and touched < 0.5)


def action_for(probability, doubt=False):
    """What to do about a check. A doubt takes it one step down: from ticking to asking, and from asking to waiting."""
    if probability >= TICK_AT:
        return "ask" if doubt else "tick"
    return "ask" if probability >= ASK_AT and not doubt else "watch"


def judge(asked, evidence, checks, send=None):
    """Return one {check, probability, action} per check, in order. `asked` is what the person wants done, in their own words."""
    if not checks:
        return []
    if not evidence.strip():
        return [{"check": c, "probability": 0.0, "action": "watch"} for c in checks]
    send = send or sarvam.decide
    answers = {key: answer["noul"] for key, answer in send(build_request(asked, evidence, checks))["answers"].items()}
    results = []
    for i, check in enumerate(checks):
        doubt = doubtful(**{key: answers[f"{key}_{i}"] for key in SECOND_LOOK})
        results.append({"check": check, "probability": answers[f"check_{i}"], "action": action_for(answers[f"check_{i}"], doubt)})
    return results


def consent_request(question, asked, reply):
    """Is what the person said out loud really a yes? Judged apart from the model that does the talking."""
    return {"model": MODEL, "state": {"assistant_said": redact(asked), "person_replied": redact(reply)}, "questions": {
        "yes": {"type": "noul", "instructions": question, "criteria": {
            "true": "The reply clearly says so, in any language",
            "false": "The reply is unclear, a question, a refusal, a delay, a plan for later, or about something else",
        }},
        "but": {"type": "noul", "instructions": "Does the person want something changed, checked or done first, before they agree?", "criteria": {
            "true": "The reply names a change, a condition or something to do first",
            "false": "The reply has no condition: it is a plain yes, a plain no, or about something else",
        }},
    }}


def agreed(answers, sure=YES_AT, plain=False):
    """Plain means a yes with nothing attached, for things that shouldn't happen until everything is settled."""
    return answers["yes"]["noul"] >= sure and (not plain or answers["but"]["noul"] < 0.5)
