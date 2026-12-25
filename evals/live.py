"""Can you really talk with Karma? A made-up person speaks to live mode, out loud and in real time. Uses your Sarvam key: python3 -m evals.live

Name one or more scenes to run only those: python3 -m evals.live cut_in hindi
"""

import base64
import json
import os
import re
import statistics
import struct
import sys
import tempfile
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from karma import engine, live, sarvam, server, store, ws

FRAME = live.HEAR_RATE * 2 // 25  # 40 ms
RESUME = "# Asha Rao\n\n## Experience\nIntern, Beta Labs (2024)\n\n## Open source\n\n## Education\nB.Tech, ABC College\n"
VOICE = {"en": "neha_en_customer", "hi": "aditya_hi_conversational", "ta": "vijay_ta_narration"}  # none of them is one of Karma's
clips, making = {}, {}


def record(text):
    """The person's voice, made with Bulbul."""
    with making.setdefault(text, threading.Lock()):
        if text not in clips:
            language = live.language_of(text)
            sock = sarvam.open_socket("/text-to-speech/ws", model="bulbul:v4-flash", send_completion_event="true")
            sock.send(json.dumps({"type": "config", "data": {"speaker": VOICE[language], "language_code": f"{language}-IN", "speech_sample_rate": live.HEAR_RATE, "output_audio_codec": "linear16"}}))
            sock.send(json.dumps({"type": "text", "data": {"text": text}}))
            sock.send(json.dumps({"type": "flush"}))
            sound = b""
            while (message := json.loads(sock.receive()))["type"] == "audio":
                sound += base64.b64decode(message["data"]["audio"])
            sock.drop()
            samples = struct.unpack(f"<{len(sound) // 2}h", sound[:len(sound) // 2 * 2])
            loud = [i for i, s in enumerate(samples) if abs(s) > 400]
            clips[text] = sound[loud[0] * 2:loud[-1] * 2]  # no silence around it, so the timing is honest
        return clips[text]


class Person:
    """Someone at the laptop, with a browser that plays what Karma says."""

    def __init__(self, folder, body=RESUME, checks=None):
        self.file = folder / "work" / "resume.md"
        self.file.parent.mkdir(parents=True)
        self.file.write_text(body)
        self.karma = engine.Karma(store.Store(folder / "data"))
        self.karma.set_folders([str(self.file.parent)])
        self.karma.begin()
        self.karma.state["notify"] = False
        if checks:
            message = self.karma.say(kind="draft", name="Update my resume", checks=checks, options=[])
            self.karma.confirm(message["id"], "Update my resume", checks, str(self.file))
        access = server.Access()
        self.server = server.make_server(self.karma, access, port=0)
        port = self.server.server_port
        # The address is only known once it's running, so build it again for that port.
        self.server.server_close()
        self.server = server.make_server(self.karma, access, port=port)
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()
        self.sock = ws.connect(f"ws://localhost:{port}/api/live", {"Cookie": f"karma={access.secret}", "Origin": f"http://localhost:{port}"})
        self.events, self.said, self.cards, self.waits = [], [], [], []
        self.out, self.stopped_talking, self.mic = [], 0.0, True
        self.turn, self.starts, self.until, self.over = None, 0.0, 0.0, False
        self.parts = []
        for work in (self.listen, self.speak):
            threading.Thread(target=work, daemon=True).start()
        self.wait(lambda: self.said, "a greeting")
        self.quiet()

    def close(self):
        self.over = True
        self.karma.stop.set()
        self.sock.close()
        self.server.shutdown()
        self.server.server_close()

    def listen(self):
        try:
            while True:
                message, now = self.sock.receive(), time.monotonic()
                if isinstance(message, bytes):
                    turn = struct.unpack(">I", message[:4])[0]
                    if turn != self.turn:
                        final = next((t for t, e in reversed(self.events) if e["type"] == "you" and e["final"]), 0)
                        if self.stopped_talking:
                            self.parts.append((final - self.stopped_talking, now - final))
                        self.turn, self.starts, self.until = turn, now, now
                        if self.stopped_talking:
                            self.waits.append(now - self.stopped_talking)
                            self.stopped_talking = 0.0
                    self.until = max(now, self.until) + (len(message) - 4) / 2 / live.SPEAK_RATE
                    continue
                message = json.loads(message)
                self.events.append((now, message))
                if message["type"] == "line":
                    self.said.append(message["text"])
                elif message["type"] == "card":
                    self.cards.append(message["id"])
                elif message["type"] == "mic":
                    self.mic = message["on"]
                elif message["type"] == "end":
                    threading.Timer(max(0, self.until - now), self.finished, [message["turn"]]).start()
                elif message["type"] == "cut":
                    self.sock.send(json.dumps({"type": "stopped", "turn": message["turn"], "at": min(now, self.until) - self.starts}))
                    self.until = now
        except ws.Closed:
            self.over = True

    def finished(self, turn):
        try:
            self.sock.send(json.dumps({"type": "spoken", "turn": turn}))
        except ws.Closed:
            pass

    def speak(self):
        """The microphone: always on, mostly silence."""
        began, n = time.monotonic(), 0
        while not self.over:
            frame = self.out.pop(0) if self.out else b""
            if frame and not self.out:
                self.stopped_talking = time.monotonic() + len(frame) / 2 / live.HEAR_RATE
            try:
                if self.mic:
                    self.sock.send(frame.ljust(FRAME, b"\0"))
            except ws.Closed:
                return
            n += 1
            time.sleep(max(0, began + n * 0.04 - time.monotonic()))

    def say(self, *parts):
        """Speak. A number is a pause in seconds."""
        self.said.clear()
        sound = b"".join(b"\0" * (int(p * live.HEAR_RATE) * 2) if isinstance(p, float) else record(p) for p in parts)
        self.out += [sound[i:i + FRAME] for i in range(0, len(sound), FRAME)]

    def ask(self, *parts):
        """Speak, and hear the whole answer."""
        self.say(*parts)
        self.wait(lambda: not self.out and not self.stopped_talking and self.said, f"an answer to {parts}")
        self.quiet()
        return " ".join(self.said)

    def quiet(self):
        """Until Karma has finished what it's saying."""
        self.wait(lambda: self.karma.live and not self.karma.live.turn and time.monotonic() > self.until, "quiet", 25)

    def wait(self, ready, what, seconds=14):
        end = time.monotonic() + seconds
        while not ready():
            if time.monotonic() > end or self.over:
                raise AssertionError(f"waited for {what}. Karma said: {self.said}. Last: {[e for _, e in self.events[-4:]]}")
            time.sleep(0.01)

    def task(self):
        return self.karma.state["tasks"][-1]

    def heard(self):
        return [m["text"] for m in self.karma.state["messages"] if m["role"] == "user"]


def new_task(folder):
    me = Person(folder)
    plan = me.ask("I need to add my new job at Google to my resume.")
    assert me.cards, f"no plan on the screen: {plan}"
    assert not me.karma.state["tasks"], "started before it was agreed"
    done = me.ask("Yes, that's right.")
    assert len(me.karma.state["tasks"]) == 1, f"not started: {done}"
    assert any("Google" in c["text"] for c in me.task()["checks"]), me.task()["checks"]
    return me, [plan, done]


def cut_in(folder):
    me = Person(folder, checks=["Shows the Acme role"])
    record("Stop. What is on my list?")
    me.say("Please explain in detail, in at least eight sentences, why people put things off.")
    me.wait(lambda: me.said and me.until > time.monotonic(), "the long answer")
    time.sleep(1.6)
    began = time.monotonic()
    me.say("Stop. What is on my list?")
    me.wait(lambda: any(e["type"] == "cut" for _, e in me.events), "it to stop")
    took = next(t for t, e in me.events if e["type"] == "cut") - began
    me.wait(lambda: not me.out and not me.stopped_talking and me.said, "the new answer")
    me.quiet()
    answer = " ".join(me.said)
    assert took < 1.3, f"took {took:.2f}s to stop"
    assert re.search("resume|acme", answer, re.I), f"didn't answer the new question: {answer}"
    long = [m["text"] for m in me.karma.state["messages"] if m["role"] == "karma" and m["text"].endswith("\u2014")]
    assert long, "the thread should show where it was cut"
    return me, [f"stopped {took:.2f}s after I began", long[-1], answer]


def hums(folder):
    """A "hmm" while Karma talks is not an interruption."""
    me = Person(folder)
    record("Mm-hmm.")
    me.say("Please explain in two sentences how you know that something is done.")
    me.wait(lambda: me.said and me.until > time.monotonic(), "the answer")
    time.sleep(1.0)
    me.say("Mm-hmm.")
    time.sleep(2.0)
    assert not any(e["type"] == "cut" for _, e in me.events), "a hum stopped it"
    me.quiet()
    return me, [" ".join(me.said)]


def pauses(folder):
    """Stopping to think in the middle of a sentence."""
    me = Person(folder)
    answer = me.ask("I need to finish my", 0.9, "project report for college tonight.")
    assert len(me.heard()) == 1, f"heard as separate turns: {me.heard()}"
    return me, [me.heard()[0], answer]


def tells_me(folder):
    """It speaks up by itself when it sees the work is done."""
    me = Person(folder, checks=["Shows the Acme engineer role", "Shows Docling open source work"])
    threading.Thread(target=me.karma.run, daemon=True).start()
    time.sleep(2)
    me.said.clear()
    me.file.write_text(RESUME.replace("Intern, Beta", "Software Engineer, Acme (2026)\n- Built the search service\n\nIntern, Beta"))
    me.wait(lambda: me.said, "the news", 20)
    me.quiet()
    assert me.task()["checks"][0]["met"], "not ticked"
    assert re.search("acme|tick", " ".join(me.said), re.I), me.said
    assert not re.search(r"\bI(?:'ve| have)? (?:just )?(?:added|put|wrote|updated)\b", me.said[0]), f"took credit for their work: {me.said}"
    return me, [" ".join(me.said)]


def draft(folder):
    """Nothing goes in the file without a clear yes."""
    me = Person(folder, checks=["Shows the Acme engineer role", "Shows Docling open source work"])
    me.file.write_text(RESUME.replace("Intern, Beta", "Software Engineer, Acme (2026)\n\nIntern, Beta"))
    before = me.file.read_text()
    read = me.ask("Can you draft the Docling part for me?")
    assert me.karma.live.draft()[1], f"no draft: {read}"
    wait = me.ask("Hmm, what do you think of it?")
    assert me.file.read_text() == before, "added without a yes"
    filled = me.ask("I have been a maintainer there since 2024, so put that in.")
    assert me.file.read_text() == before, "added while it was still being written"
    assert "2024" in me.karma.live.draft()[1]["text"], f"not changed: {me.karma.live.draft()[1]['text']}"
    yes = me.ask("Yes, please add it.")
    assert "2024" in me.file.read_text(), f"not added: {yes}"
    back = me.ask("Actually, undo that.")
    assert me.file.read_text() == before, f"not undone: {back}"
    return me, [read, wait, filled, yes, back]


def marks(folder):
    """A plan to do it later is not done. Saying it's done is."""
    me = Person(folder, checks=["Shows the Acme role", "Hotel booking is noted"])
    later = me.ask("I will book the hotel tomorrow morning.")
    assert not me.task()["checks"][1]["met"], f"ticked for a plan: {later}"
    now = me.ask("I have already booked the hotel, so mark that as done.")
    assert me.task()["checks"][1]["met"], f"not ticked: {now}"
    return me, [later, now]


def hindi(folder):
    me = Person(folder, checks=["Shows the Acme role"])
    answer = me.ask("मेरी लिस्ट में अभी क्या बाकी है, ज़रा बताओ?")
    assert live.language_of(answer) == "hi", f"answered in another language: {answer}"
    english = me.ask("Thanks. Now tell me in English, where are you looking for it?")
    assert live.language_of(english) == "en", english
    return me, [answer, english]


def tamil(folder):
    me = Person(folder)
    answer = me.ask("நான் இன்று என் அறிக்கையை முடிக்க வேண்டும்.")
    assert live.language_of(answer) == "ta", f"answered in another language: {answer}"
    return me, [answer]


def goodbye(folder):
    me = Person(folder)
    quiet = me.ask("I'm going to work now, so please stay quiet for a while.")
    me.wait(lambda: not me.mic, "the mic to go off")
    me.sock.send(json.dumps({"type": "mic", "on": True}))
    me.mic = True
    me.say("Okay, that's all, thank you. Goodbye!")
    me.wait(lambda: me.over, "it to hang up")
    return me, [quiet, " ".join(me.said)]


SCENES = [new_task, cut_in, hums, pauses, tells_me, draft, marks, hindi, tamil, goodbye]


def play(scene):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        try:
            me, notes = scene(Path(os.path.realpath(temp)))
            me.close()
            number = re.search(r"\b(?:check|task) (?:number )?(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b", " ".join(e["text"] for _, e in me.events if e["type"] == "line"), re.I)
            assert not number, f"read out a number that means nothing to them: {number[0]}"
            return scene.__name__, None, notes + [f"understood after {a:.2f}s, answered {b:.2f}s later" for a, b in me.parts], me.waits
        except Exception as error:
            return scene.__name__, f"{type(error).__name__}: {error}" if isinstance(error, AssertionError) else traceback.format_exc(), [], []


if __name__ == "__main__":
    sarvam.load_env(store.home() / ".env")
    sarvam.load_env(Path.cwd() / ".env")
    with tempfile.TemporaryDirectory() as home:
        os.environ.update(HOME=os.path.realpath(home), USERPROFILE=os.path.realpath(home), KARMA_HOME=str(Path(home) / "access"))
        Path(home, "access").mkdir()
        tempfile.tempdir = os.path.realpath(home)
        wanted = [s for s in SCENES if not sys.argv[1:] or s.__name__ in sys.argv[1:]]
        with ThreadPoolExecutor(5) as pool:  # five at once, to stay inside Sarvam's limits
            results = list(pool.map(play, wanted))
    waits = [w for *_, some in results for w in some]
    for name, error, notes, some in results:
        print(f"{'FAILED' if error else 'ok':7}{name:10}{' '.join(f'{w:.2f}s' for w in some)}")
        for line in [error] if error else notes:
            print(f"       {line}")
    if waits:
        print(f"\nFrom your last word to Karma's first: {statistics.median(waits):.2f}s in the middle, {max(waits):.2f}s at most, over {len(waits)} answers")
    sys.exit(any(error for _, error, *_ in results))
