# Karma

**The to-do list you never have to update.** Tell Karma what you need to do, then just do it. It watches the folders you choose, notices when the work is finished, ticks it off and shows the proof. If something is missing, it drafts the missing piece and adds it when you say so.

Built for the Sarvam Year-End Hackathon, in the Stop Procrastinating track.

## Run it

You need Python 3.11 or newer and a [Sarvam API key](https://indus.sarvam.ai/). There is nothing else to install. It's written for Linux, macOS and Windows; on Windows, type `py` instead of `python3`.

```bash
git clone https://github.com/adityasasidhar/karma && cd karma
python3 -m karma
```

Karma opens in its own small window, or in your browser if you don't have Chrome, Edge or Brave. It asks for your key and lets you pick folders.

To use it from your phone as well, run `python3 -m karma --phone` and open the link it prints. Both devices must be on the same Wi-Fi, and it should be a network you trust, because that connection isn't encrypted. Phone browsers only allow the microphone on encrypted pages, so on the phone you type.

## How it works

1. **You add a task.** Sarvam 105B turns it into a few checks, such as "Shows the new job title". You can correct them.
2. **Karma remembers how your files look now,** so only later work counts.
3. **You work.** A few seconds after you stop saving, Karma collects what changed, including new commits in any git repository inside those folders.
4. **Prism judges each check** and returns a probability. At 90% or more Karma ticks it, from 50% it asks you, and below that it keeps watching. A desktop notification tells you, even when Karma's window is closed.
5. **Something missing?** Sarvam 105B drafts it, leaving gaps like [YOUR DATES] for facts it doesn't have. Nothing is written to your file until you tap Add, and Undo puts it back. Karma won't count a line until its gaps are filled. Suggestions come one at a time.

Got one wrong? Tap "That's wrong", and Karma will ask before it ticks that check again.

To add a folder, switch one off, or turn off notifications, tap "Watching" at the top. Files that were already in a new folder don't count as work, and neither does renaming or copying a file.

| Sarvam model | What it does here |
|---|---|
| Prism | Decides whether a change proves a check is met |
| Sarvam 105B | Writes the checks and drafts what's missing |
| Saaras v4 | Turns speech in Indian languages into a task |

## What leaves your laptop

- Your messages, voice notes, and what changed in the folders you picked, with a few lines around each change. A new file counts as all changes, unless it's a renamed or copied one. For a draft, the file's headings and the lines you added go.
- Hidden files, links and files named like secrets are never read. Keys and passwords that Karma recognises are blanked out, but no filter catches everything, so don't pick folders full of secrets.
- Ask "what have you sent?" to read every request, word for word.
- Tasks and file snapshots stay in `~/.local/share/karma`.

## Test it

```bash
python3 -m unittest        # no key needed; uses a stand-in for Sarvam
python3 -m evals.run       # uses your key: real work against fake-outs
python3 -m evals.drafts    # uses your key: does it draft the piece that's missing?
```

The second one is the important one. It checks that typo fixes, placeholders, plans and files that try to talk Karma into a tick are never ticked.

## Limits

- Karma follows up to 20,000 files in each folder you pick, starting from the top, and tells you when there are more. On a big folder or a slow computer it looks less often, to stay light.
- If you pull other people's new commits, Karma can't tell their work from yours.
- Karma reads text files and git commits. For other files, such as PDFs, it only sees that they changed.
- It can write in `.md`, `.txt`, `.tex` and `.rst` files.
- It sees local commits, not pull requests or test results on GitHub.
- Notifications use what your system already has. On Linux that's `notify-send`, which a few distributions leave out.
- The laptop must be awake for Karma to notice anything. Tasks sent from a phone meanwhile wait on the phone.

Fonts: Halant and Hind by Indian Type Foundry, under the SIL Open Font License.
