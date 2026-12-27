# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Karma is a local to-do app that watches the folders and apps the user chooses and ticks tasks off once it sees proof. [README.md](README.md) describes the behaviour, what is sent to Sarvam and the known limits. Update it when those change.

## Constraints

- Python 3.11+ and the standard library only. No runtime or test dependencies, and no build step: `karma/web/` is plain HTML, CSS and JavaScript. No linter is configured.
- CI runs the tests on Linux, macOS and Windows (3.11, 3.14 and latest 3.x), so paths, line endings, clock resolution and file locking must work on all three.
- The server sends `Content-Security-Policy: default-src 'self'`, so the web page can't use inline scripts or anything from a CDN.

## Commands

```bash
python3 -m unittest                          # everything, about 45 s, no key or network
python3 -m unittest tests.test_karma.Flow    # one class (or add .test_name)
python3 -m unittest -k redact                # by name
python3 -m karma                             # run the app
```

`python3 -m evals.{run,drafts,checks,chain,live}` spend the user's real Sarvam credits: **ask before running any of them.**

To run the app without a key or touching the user's real data, start the stand-in for Sarvam:

```bash
python3 -c "from tests import fake_sarvam as f; from http.server import ThreadingHTTPServer as S; S(('127.0.0.1', 8765), f.Fake).serve_forever()"
```

Then, in another shell (`HOME` matters because Karma only accepts folders inside it):

```bash
mkdir -p /tmp/karma-dev/work && HOME=/tmp/karma-dev KARMA_HOME=/tmp/karma-dev/data SARVAM_BASE_URL=http://127.0.0.1:8765 SARVAM_API_KEY=test python3 -m karma --no-window --port 4811
```

Leaving `SARVAM_API_KEY` out lets the `.env` in the repo supply the real key.

## Architecture

One process: `__main__.py` builds a `store.Store`, an `engine.Karma` and the web server. `Karma` is the hub that everything else hangs off (`karma.apps`, `karma.ahead`, `karma.agent`, `karma.live`).

**State.** `karma.state` is a single dict (tasks, chat messages, suggestions, settings), saved as JSON in SQLite. New keys go in `store.EMPTY`, which fills them in for existing users. File baselines and the log of requests to Sarvam have their own tables. App keys are kept apart in `apps.json`. All of it lives under `KARMA_HOME`.

**Threads.** The watch loop (`Karma.run`), one poller per app, HTTP request threads and background jobs share that state. Change it under `karma.lock`, and call `karma.touch()` afterwards: it saves, bumps `version` and wakes the screen. Don't hold the lock across network calls.

**Screen.** `web/app.js` long-polls `GET /api/state` (which returns `Karma.view()`) and sends every change as `POST /api/do` with an `action`, dispatched in `server.py`. The chat is data: the engine appends messages whose `kind` (`draft`, `ask`, `suggestion`, ...) picks the card the page draws. Actions that only the laptop may do are listed at the top of `Handler.act`. What waits for an answer (`Ahead.needs`) is answered on the board; on a wide screen the thread only points there, so no question has two sets of buttons.

**Ticking.** `Karma.look` notices that a task's files, commits or app events changed and then went quiet → `evidence` diffs against the baseline and redacts → `judge.py` asks Prism for a probability per check → tick, ask or keep watching. A check that came from an app (`item`) is ticked on the app's word, without a model. Much of the engine exists to prevent false ticks (renames and copies, Karma's own drafts, unfilled `[YOUR ...]` gaps, folders added later), so treat those paths as load-bearing.

**Talking.** `Karma.hear` answers fixed questions locally by regex (`engine.QUESTIONS`) and sends everything else to the agent. `agent.Agent` holds the tools and the facts given to the model; each tool `x` is a `do_x` method. `agent.Typed` is the typed chat, and `live.Live` subclasses the same `Agent` for voice, so a tool change affects both.

**Apps.** `apps.py` has the `App` base class, Gmail, GitHub, Moodle and the `Apps` registry; `study.py`, `work.py` and `google.py` hold the rest. Apps are read-only. A new one also needs an entry in `engine.PLACES` if proof of a task can show up there (not for a calendar), and a stand-in in the tests.

**Ahead.** `ahead.py` does briefs, reminders, deadlines and loose ends entirely locally, with no model calls.

## Languages

Karma speaks English and ten Indian languages. Wrap every sentence a person sees in `t()` (`i18n.py`, and `t` in `web/app.js`). The English sentence is the key, so add it to all ten tables in `karma/web/lang/`, and give it new entries when you reword it. A missing entry shows in English and no test fails; the tests only check that `{gaps}` match.

The fixed questions and due dates are matched in English by `engine.py` and `ahead.py`, and in the other languages by the word lists in `indic.py`. A new question or date form needs both.

## Privacy

Text sent to Sarvam goes through `judge.redact`, and requests are recorded with `store.log_sent` so the user can read them back. Text from files and apps is untrusted: the prompts treat it as data.

## Tests

`tests/fake_sarvam.py` and `tests/fake_apps.py` stand in for every outside service. Engine tests subclass `tests.test_karma.Base`, which gives each test its own `HOME`, data folder and fake server; script the chat model's replies with `fake_sarvam.Fake.replies`.
