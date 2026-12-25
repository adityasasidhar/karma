"""Ask Sarvam Prism whether a change proves that a task's checks are met."""

import difflib
import re

from . import sarvam

MODEL = "sarvam-prism"

TICK_AT = 0.90  # at or above: Karma ticks the check by itself
ASK_AT = 0.50  # from here up to TICK_AT: Karma asks the user
YES_AT = 0.90  # how sure Prism must be that something said aloud was a yes

SECRETS = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S),
    re.compile(r"\b(?:sk|hf|ghp|gho|github_pat|xox[bap])[-_][A-Za-z0-9_\-]{12,}"),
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


def build_request(task, diff, checks):
    questions = {
        f"check_{i}": {
            "type": "noul",
            "instructions": f"Does the change fully satisfy this check: {check}",
            "criteria": {
                "true": "Lines added or edited in the diff are direct evidence that the check is met",
                "false": "The diff is unrelated, only partly done, cosmetic, a placeholder, or a stated intention",
            },
        }
        for i, check in enumerate(checks)
    }
    state = {"task": redact(task), "diff": redact(diff)}
    return {"model": MODEL, "state": state, "questions": questions}


def action_for(probability):
    if probability >= TICK_AT:
        return "tick"
    return "ask" if probability >= ASK_AT else "watch"


def judge(task, diff, checks, send=None):
    """Return one {check, probability, action} per check, in order."""
    if not checks:
        return []
    if not diff.strip():
        return [{"check": c, "probability": 0.0, "action": "watch"} for c in checks]
    send = send or sarvam.decide
    answers = send(build_request(task, diff, checks))["answers"]
    results = []
    for i, check in enumerate(checks):
        probability = answers[f"check_{i}"]["noul"]
        results.append({"check": check, "probability": probability, "action": action_for(probability)})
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
