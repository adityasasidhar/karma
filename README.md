<div align="center">

<img src="karma/web/icon.svg" width="96" alt="">

# Karma

**The to-do list you never have to update.**

Tell Karma what you need to do, then just do it.<br>
It watches the folders and apps you choose, notices when the work is finished, ticks it off and shows you the proof.

[![Tests](https://github.com/adityasasidhar/karma/actions/workflows/tests.yml/badge.svg)](https://github.com/adityasasidhar/karma/actions/workflows/tests.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)
![No dependencies](https://img.shields.io/badge/dependencies-none-17734a)
![Linux, macOS, Windows](https://img.shields.io/badge/runs%20on-Linux%20%C2%B7%20macOS%20%C2%B7%20Windows-1f1b4d)
![Powered by Sarvam](https://img.shields.io/badge/powered%20by-Sarvam-F47A1F)

*Built for the Sarvam Year-End Hackathon, in the Stop Procrastinating track.*

[Quick start](#quick-start) · [How it works](#how-it-works) · [Live mode](#live-mode) · [Connect your apps](#connect-your-apps) · [Privacy](#what-leaves-your-laptop) · [Testing](#testing) · [Limits](#limits)

</div>

<p align="center">
  <img src="docs/demo.webp" width="100%" alt="A 30-second demo of Karma on a computer: typing a task, which becomes two checks; editing the resume, which ticks the first check with its proof; adding the line Karma drafted for the second; and the finished task">
</p>

<p align="center"><sub>Recorded in Karma's desktop window with made-up data. The editor is drawn in for the demo, and a local stand-in answers in place of Sarvam.</sub></p>

## Why

Keeping a to-do list is a chore of its own. You finish something, forget to tick it, and the list slowly turns into fiction. Karma looks at the work itself, so the list stays true without you touching it.

- **It ticks only on evidence.** A typo fix, a `TODO`, a plan to do it later or a heading with nothing under it shouldn't count.
- **It shows its proof.** Every tick names the file, commit, email or assignment, the time and, where it can, the line that did it.
- **It helps with the last bit.** When some of a task is done, it drafts the next missing piece, and writes it only when you tap Add or clearly say yes.
- **It speaks first.** A short brief each day, a reminder before something is due, and loose ends it found in your own notes.
- **You can ask it anything.** Questions, writing, code or plans. It searches the web when it needs to, and shows where the facts came from.
- **It remembers you.** It notes lasting things you tell it, says so each time, and lets you forget any of them.
- **You can just talk.** Tap the wave for a spoken conversation, and cut in whenever you like.
- **You stay in charge.** Overrule any tick, and Karma asks before it ticks that check again.

## Quick start

You need **Python 3.11 or newer** and a **[Sarvam API key](https://indus.sarvam.ai/)**. There is nothing else to install.

```bash
git clone https://github.com/adityasasidhar/karma && cd karma
python3 -m karma
```

On Windows, type `py` instead of `python3`.

Karma opens in its own window if you have Chrome, Chromium, Edge or Brave, and in your default browser otherwise. It first asks your main language: English, Hindi, Bengali, Gujarati, Kannada, Malayalam, Marathi, Odia, Punjabi, Tamil or Telugu. The screen and Karma's own messages are in that language, and you can change it in Settings. Then it walks you through six short steps, one for each petal of its flower:

<img src="docs/start.png" alt="Setting up Karma: a flower with three of its six petals lit, and the plugins to connect beside it">

1. **Hello.** What Karma does, in one small example.
2. **Key.** Paste your Sarvam key. Karma checks it right away.
3. **Folders.** Pick the ones it may look in.
4. **Plugins.** Connect Gmail, GitHub or Moodle, or skip this for now.
5. **Your day.** When you want your brief, whether Karma may send notifications, and an icon among your apps.
6. **First task.** Type one real thing, or start with one Karma found open in your notes.

If you close the window halfway, you carry on where you left off. After that, Karma shows you what to do next until it has ticked something off for you, and then it gets out of the way.

A computer-size window shows the places Karma looks, your list and the conversation side by side. What needs your answer is always at the top of the list: a plan to agree to, a question or a draft. Below it is the task to start with, in full, and the others open with a click. Just start typing to add a task, or press **Add a task** to skip the chat. In a narrow window or on a phone, you switch between **Chat** and **Tasks**.

### Make it a desktop app

```bash
python3 -m karma --install
```

This adds Karma to your apps on Linux, macOS or Windows, with its own icon. **Add** beside **Karma's icon in your apps** does the same, during setup or in **Settings**. Open it like any other app. You don't need a terminal again.

- **Closing the window doesn't stop Karma.** It keeps watching, and opening it again brings the window back. There's never more than one copy at work.
- **To stop it,** click the three dots at the top, then **Quit Karma**.
- **To remove the icon,** run `python3 -m karma --uninstall`. Your tasks stay.

The icon points to the folder Karma is in. If you move that folder, run `--install` again.

### Options

| Option | What it does |
|---|---|
| `--install`, `--uninstall` | Adds Karma's icon to your apps, or takes it away |
| `--phone` | Also lets a phone on the same Wi-Fi connect |
| `--port 4800` | Uses that port. Without it, Karma takes 4747 or the next one that's free |
| `--no-window` | Prints the link without opening a window |

| Environment variable | What it does |
|---|---|
| `SARVAM_API_KEY` | Your key. A `.env` file works too: see [`.env.example`](.env.example) |
| `KARMA_HOME` | Where Karma keeps its data (default `~/.local/share/karma`) |

### Use it from your phone

```bash
python3 -m karma --phone
```

If Karma is already running, quit it first. Open the link it prints for your phone. Each link works once, for 10 minutes. Both devices must be on the same Wi-Fi, **and it should be a network you trust, because that connection isn't encrypted.** Phone browsers only allow the microphone on encrypted pages, so on the phone you type.

## How it works

```mermaid
flowchart TD
    A([You say what you need]) --> B["Sarvam 105B writes the checks"]
    B --> C["Karma remembers how your files look now"]
    C --> D([You work, then pause])
    D --> E["Prism scores each check against what changed"]
    E -->|90% or more| F["✅ Ticked, with proof"]
    E -->|50% to 90%| G["❓ Asks you"]
    E -->|below 50%| D
    F -->|checks still left| H["✍️ Offers a draft of the missing piece"]
    H --> D
```

1. **You add a task.** Sarvam 105B turns it into one to four checks, such as *"Shows the new job title"*. Correct them if you like, and pick a file or let Karma look anywhere you allowed. Karma starts watching when you press **Looks right**, and until then the plan waits at the top of your list.
2. **Karma takes a baseline,** so only work done from now on counts.
3. **You work.** A few seconds after you stop saving, Karma collects what changed, including new commits in any git repository inside those folders. Files that have to do with the task go first, so a busy folder doesn't bury them.
4. **Prism judges each check** against the change and the file as it is now, and returns a probability. At 90% or more Karma ticks it, from 50% it asks you, and below that it keeps watching. Prism is also asked what could be wrong with a tick, such as something still left to do. A doubt turns a tick into a question, and a question into waiting. A desktop notification tells you, even when Karma's window is closed.
5. **Something missing?** Sarvam 105B drafts it, leaving gaps like `[YOUR DATES]` for facts it doesn't have. Nothing is written to your file until you tap **Add**, or clearly say yes in live mode, and **Undo** puts it back. A line doesn't count until its gaps are filled, and Karma never ticks a check because of words it wrote itself: it asks you, unless you changed them. Suggestions come one at a time.

**Edit** changes a task's name, its checks, where Karma looks or when it's due. If you send it to look somewhere else, what's already there doesn't count. **Delete** leaves an **Undo** where the task was.

Got one wrong? Tap **That's wrong**. If you answer a question with **Not yet**, Karma leaves it alone for at least an hour, and then asks again only with a better reason. To add a folder, switch one off or turn off notifications, open **Settings** behind the three dots. Files that were already in a new folder don't count as work, and neither does renaming or copying a file.

### Karma speaks first

- **A brief each day.** What you finished, what's due, what needs your answer, and the one thing to start with. It comes at 8:00, or when your laptop wakes up after that. Pick another time in **Settings**, or say *"brief me at 9"* or *"no more briefs"*.
- **Loose ends.** Karma looks for unticked boxes and `TODO`s in notes you changed in the last two weeks, and for promises such as "I'll send the budget tomorrow" in email you sent in the last three days. Tap **Add** to have one watched, or the cross to never see it again.
- **Deadlines.** Say "by Friday", "before 5 January" or "in two weeks", and the task gets a due date you can change. Karma reminds you a day before and again in the last hours.
- **News.** A new review request, issue or assignment is mentioned once, when it appears.
- **Quiet at night.** Between 10 at night and 8 in the morning there are no reminders and no news from apps.
- **What it's doing.** The line under the title says what Karma is busy with, and **Lately** what it did.

All of this is worked out on your laptop, without a model. Nothing is sent to Sarvam for it until you tap **Add**, except in live mode, where Karma says its news out loud.

### Things you can ask

| Say | Karma shows |
|---|---|
| "What can you do?" | What it does and can't do, with examples to tap |
| "What's on my list?" | Every task and how far along it is |
| "Why did you tick the resume one?" | The proof |
| "What's new?" or "Good morning" | A brief, right now |
| "What have you done today?" | What Karma ticked, asked and drafted |
| "Any loose ends?" | What's still open in your notes and email |
| "What have you sent?" | The latest requests to Sarvam and the web |
| "Add a folder" | The folders it may look in |
| "Connect Gmail" or "Plugins" | How to connect an app |
| "What's due?" | Assignments, quizzes, issues and reviews that wait for you |

You can also tap the mic and say a task in an Indian language.

**Anything else** goes to the chat agent, which answers in full, with lists and code where they help. For things that change or that it isn't sure of, it searches DuckDuckGo, with no key, reads the pages it needs and puts the links under its answer. It can't change your list in a reply where it read the web, except to plan or draft something that waits for your OK.

**Memory.** When you say something that will still matter later, such as what you study or how you like answers, the chat keeps a one-line note and tells you, with a cross to forget it. You can also ask it to remember or forget something, and see every note under **Memory** in the menu. It holds up to 50.

### Live mode

<img src="docs/live.png" width="250" align="right" alt="Live mode: Karma showing the list it was asked for, with a task open below">

Tap the wave beside the message box and talk. There's nothing to press between turns.

- **Cut in any time.** Karma stops, and remembers how much of its answer you heard. A "mm-hmm" doesn't stop it.
- **Take your time.** It waits when you stop halfway through a sentence.
- **Get things done.** Add a task, correct the plan, ask what's left, have a missing piece drafted, tick or delete something, or take it back.
- **See it too.** Your words appear as you say them, and plans, tasks and drafts show up as cards you can tap. The conversation stays in the chat afterwards.
- **Hear the news.** When Karma ticks something off while you're in live mode, it tells you.
- **Speak your language.** It understands and speaks English, Hindi, Bengali, Gujarati, Kannada, Malayalam, Marathi, Odia, Punjabi, Tamil and Telugu, and follows you when you switch.

The button at the top left has four voices, three speeds and a hold-to-talk switch for noisy places. **Space** turns the mic off and on, or talks while you hold it in hold-to-talk. **Esc** ends the conversation.

Saying yes is taken seriously. Before Karma writes in a file, deletes a task or ticks a check because you said so, Prism separately judges whether you really did. A "maybe" or a "yes, but" isn't enough to write in a file.

### Connect your apps

<img src="docs/connect.png" width="250" align="right" alt="The Plugins page: Gmail ready to connect, GitHub and Moodle connected and switched on">

Not all work ends up in a file. Open **Plugins** on the left or behind the three dots, or say *"connect an app"*. Karma only ever reads from them.

| App | What Karma sees | What you need |
|---|---|---|
| **Gmail** | Email you send, and what you promised in it. It opens only your Sent folder | An [app password](https://myaccount.google.com/apppasswords), which needs 2-Step Verification |
| **GitHub** | Your pull requests and their test results, issues, reviews and pushes | GitHub's `gh` command, already signed in, or a read-only token that Karma's link fills in for you |
| **Moodle** | Assignments and quizzes, and when you hand them in | Your college's Moodle address, username and password |
| **Calendar** | What's coming in the next two weeks. An event passing never ticks anything | The calendar's secret iCal address |
| **Codeforces** | Problems you solve | Your handle |
| **LeetCode** | Your last 20 accepted solutions | Your username |
| **Canvas** | Assignments, and when you hand them in | An access token, which some colleges switch off |
| **Classroom** | Coursework, and when you turn it in | Your own Google OAuth client, see below |
| **Google Drive** | Files you edited, and the start and end of your Docs and Slides | The same, with the Drive API |
| **Notion** | Pages you edited and tasks you ticked off | A personal access token, or an integration you share pages with |
| **Todoist** | Tasks you complete, and what's due | Your API token |
| **GitLab** | Merge requests, issues, reviews and pushes | A token with `read_api` |
| **Kaggle** | Your submissions to competitions you entered | An API token |

- **Just say it.** "Send the budget to Meera", "get my parser PR merged" or "turn in the physics lab", and Karma looks in the right app.
- **See what's due.** Ask *"what's due?"* and tap **Add**. Those are ticked the moment the app says they're done, without asking a model. A calendar can't say that, so for those Karma looks for proof in your work.
- **A promise doesn't count.** "I'll send it tomorrow" isn't the budget, and a draft on Moodle isn't handed in.

**Google Classroom and Drive** need your own Google app, once. In [Google Cloud](https://console.cloud.google.com), make a project, switch on the Google Classroom API or the Google Drive API, set up the consent screen with yourself as a test user, then make an OAuth client of the kind **Desktop app**. Paste its client ID and secret into Karma, which opens your browser to sign in. While the Google app is in testing, you'll have to connect again every week.

To try Moodle without a college account, use its [public demo](https://school.moodledemo.net).

### The models

| Sarvam model | What it does here |
|---|---|
| **Prism** | Decides whether a change proves a check is met, and whether a spoken yes was really a yes |
| **Sarvam 105B** | Writes the checks, drafts what's missing, and holds the typed chat |
| **Sarvam 105B Conversations** | Holds the spoken conversation in live mode, and picks what to do |
| **Saaras v4** | Turns speech into a task in English, and into words as you speak in live mode |
| **Bulbul v4 Flash** | Is Karma's voice in live mode |

## What leaves your laptop

**Sent to Sarvam:**

- Your messages and voice notes.
- When you type something that isn't a fixed command, it goes to the chat agent with the last 40 messages of the chat, your list with its proof, what's due in your apps and the names of your folders, so it can answer and act on your tasks.
- The text files that change in the folders you picked, while a task is watching them: what changed, and the file as it is now, so Prism can tell whether anything is missing. A long file is cut to about 8,000 characters: lines that mention the task, headings and what's around each change. Files that seem to have nothing to do with the task are cut to 300 characters when others do. Files that don't change are never sent.
- New commit messages.
- For a draft, the task, the check, the file's headings and the lines you added.
- What you did in a connected app, such as *Merged pull request #12*, when a task may need it. For Gmail that's who you wrote to, the subject, the names of attachments and your first 300 characters. For a Google or Notion document it's the title and part of its text. If a task looks anywhere, emails, documents and Todoist tasks are only sent when they share a word with it.
- In live mode, everything the microphone picks up while it's on, the conversation, your list with its proof, what's due in your apps, the names of your folders, and the words Karma says out loud. With the mic off, no sound leaves the page.

What Karma remembers about you goes along with each chat message and live conversation.

**Sent to the web,** when the chat looks something up:

- The search words go to DuckDuckGo. The chat model writes them, and is told not to put anything private in them unless you asked.
- Reading a page sends that site a request for its address. Karma only opens addresses that a search turned up or that you typed, and never ones on your laptop or local network.

**Looked at only on your laptop:** your notes and sent email, when Karma searches them for loose ends. One goes to Sarvam only when you tap **Add**, as if you had typed it.

**Never read:** hidden files, links, files named like secrets, email you receive, and what's inside attachments.

**Blanked out:** keys and passwords that Karma recognises. No filter catches everything, so **don't pick folders full of secrets**.

**Stays with you:** tasks, what it remembers about you, file snapshots, your API key and the keys to connected apps live in `~/.local/share/karma`. Your Moodle password is swapped for a key and not kept. Ask *"what have you sent?"* to read the latest 30 requests: what went to Prism, Sarvam 105B, Karma's voice, DuckDuckGo and the pages it read is there word for word, with each live conversation as one entry. Voice notes and live mode's sound are listed, but Karma doesn't keep recordings.

**Good to know:** a Gmail app password and `gh`'s sign-in could do more than read, though Karma doesn't. Disconnecting deletes Karma's copy of a key. To cancel the key itself, remove it in that app's settings. A calendar's secret address lets anyone who has it read the calendar.

Karma's own screen is served only to devices you paired, and only to your laptop unless you start it with `--phone`.

## Testing

```bash
python3 -m unittest        # no key needed; uses stand-ins for Sarvam and the apps
python3 -m evals.run       # uses your key: real work against fake-outs
python3 -m evals.drafts    # uses your key: does it draft the piece that's missing?
python3 -m evals.checks    # uses your key: do the checks match what was asked?
python3 -m evals.chain     # uses your key: all of it, from what you type to the tick
python3 -m evals.live      # uses your key: ten spoken conversations, in real time
```

`evals.run` is the important one. It puts real work next to fake-outs: typo fixes, placeholders, plans, emails that only promise, commits that say the fix is still broken, and a file that tries to talk Karma into a tick. It fails if any fake-out gets ticked.

`evals.chain` runs about 50 whole tasks through the app, in folders that are watched all over: work that's really done next to work that's half done, about something else, or hidden among newer files. It fails if Karma finishes one that isn't done, misses too much, or asks too often. The checks come out a little different each time, so `python3 -m evals.chain 3` makes three passes.

`evals.live` plays someone talking to Karma: cutting in, humming along, pausing mid-sentence, saying "I'll do it tomorrow", and switching to Hindi or Tamil. Add names, such as `python3 -m evals.live draft`, to run only those and save credits.

The unit tests run on Linux, macOS and Windows on every push.

## Project layout

```text
karma/
  __main__.py   starts the server and opens the window
  engine.py     tasks, watching, ticking and drafting
  ahead.py      what Karma says first: briefs, reminders, deadlines and loose ends
  files.py      what Karma may read, and git
  apps.py       Gmail, GitHub, Moodle and what all apps share, only ever read
  study.py      calendar, Codeforces, LeetCode and Canvas
  work.py       GitLab, Todoist, Notion and Kaggle
  google.py     Google Classroom and Drive, and signing in to them
  judge.py      redaction, diffs and the Prism request
  sarvam.py     the calls to Sarvam
  search.py     web search and reading pages
  agent.py      the chat agent: what Karma knows, and the tools it can use
  live.py       live mode: who speaks when
  ws.py         WebSockets, for live mode's sound
  server.py     the local web server and device pairing
  store.py      one SQLite file that remembers everything
  notify.py     desktop notifications
  desktop.py    the icon, and only one copy at a time
  web/          the screen, in plain HTML, CSS and JavaScript
tests/          unit tests and the stand-ins
evals/          checks against the real models
```

## Limits

- Karma follows up to 20,000 files in each folder you pick, starting from the top, and tells you when there are more. On a big folder or a slow computer it looks less often, to stay light.
- If you pull other people's new commits, Karma can't tell their work from yours.
- Karma reads text files up to 200 KB and git commits. For other files, such as PDFs, it only sees that they changed.
- It can write in `.md`, `.markdown`, `.txt`, `.tex` and `.rst` files.
- Without GitHub connected it sees local commits, not pull requests or test results.
- Karma looks at Gmail and GitHub about once a minute and at Moodle every five, so a tick can take that long. While no task needs an app, it looks there every half hour.
- Web search reads DuckDuckGo's lightweight results page, which isn't an official API. It could change, or turn searches away, and then Karma says so.
- Pages that need JavaScript or a sign-in mostly can't be read, and only the first 8,000 characters of a page are used.
- Replies in the typed chat use more Sarvam credits than short ones did: they are longer, and the model thinks before answering.
- The translations were written by an AI and have not been checked by native speakers.
- In the ten Indian languages, the questions under [Things you can ask](#things-you-can-ask) and due dates are recognised from a fixed list of wordings. A question put another way goes to Sarvam, and a date put another way is missed. "कल" and its like are read as tomorrow.
- Promises in your email and notes are only recognised in English.
- Canvas, Classroom, Drive, GitLab, Todoist, Notion and Kaggle have been tested against stand-ins, not yet with real accounts.
- LeetCode has no official API, so it could stop working.
- With a Google or Notion document, any edit puts the whole document up for judging, so a small fix to a finished essay can tick "write the essay".
- A repeating calendar event that uses an unusual rule may not show up.
- Moodle works if you sign in with a username and password. If your college sends you to Google or a page of its own, it doesn't yet.
- Moodle's keys run out after a while, usually twelve weeks. Karma then asks you to connect again.
- Changing your Google password cancels app passwords, so you'd need a new one.
- Notifications use what your system already has. On Linux that's `notify-send`, which a few distributions leave out.
- Live mode works on the laptop only, because phone browsers keep the microphone for encrypted pages. It uses Sarvam credits the whole time the mic is on, so the mic turns itself off after three minutes without a word.
- Live mode has been tried in Chrome on Linux. If Karma hears itself through your speakers, use headphones or hold-to-talk.
- Karma starts by itself only if you switch on **Start when I log in** in **Settings**. Otherwise open it once, and it watches until you quit it or shut down.
- The laptop must be awake for Karma to notice anything. Tasks sent from a phone meanwhile wait on the phone.

## Credits

Fonts: [Eczar](karma/web/fonts/ECZAR-LICENSE.txt) by Rosetta and [Hind](karma/web/fonts/HIND-LICENSE.txt) by Indian Type Foundry, both under the SIL Open Font License.
