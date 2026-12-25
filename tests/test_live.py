import http.client
import json
import socket
import struct
import threading
import time
import unittest

from karma import live, sarvam, server, ws
from tests.fake_sarvam import Fake
from tests.test_karma import Base


class Words(unittest.TestCase):
    def test_a_sentence_that_stops_halfway_is_noticed(self):
        for text in ("I need to finish my", "I need to finish my.", "Add the report and", "First,", "मुझे अपनी रिपोर्ट और", "So..."):
            self.assertTrue(live.unfinished(text), text)
        for text in ("Finish my report.", "What is this for?", "Yes", "हाँ, जोड़ दो।", ""):
            self.assertFalse(live.unfinished(text), text)
        self.assertEqual(live.join("I need to finish my.", "project report."), "I need to finish my project report.")
        self.assertEqual(live.join("Stop.", "What's left?"), "Stop. What's left?")

    def test_a_hum_is_not_an_answer(self):
        self.assertTrue(all(map(live.murmur, ["Mm-hmm.", "Okay", "yeah, right", "अच्छा", "हाँ", "..."])))
        self.assertFalse(any(map(live.murmur, ["okay stop", "no", "yes add it", "what"])))

    def test_its_own_voice_is_not_the_user(self):
        said = "I wrote a line for the Docling work. Shall I add it to your resume?"
        self.assertTrue(all(live.echo(heard, said) for heard in ["Shall I add it", "a line for the Docling work", "resume", "to your resume?"]))
        self.assertFalse(any(live.echo(heard, said) for heard in ["Add it to my resume", "yes", "Yes add it", "What line is that", ""]))
        self.assertFalse(live.echo("no", "Say yes or no."))

    def test_sentences_are_ready_as_soon_as_they_end(self):
        cut = live.Sentences()
        done = [cut.add(piece) for piece in ("Sure. I'll look in res", "ume.md for it. Is th", "at right? ठीक है। अब ब", "ताओ")]
        self.assertEqual(done, [[], ["Sure. I'll look in resume.md for it."], ["Is that right?"], []])
        self.assertEqual(cut.rest(), ["ठीक है। अब बताओ"])

    def test_only_words_are_spoken(self):
        self.assertEqual(live.speakable("**Done!** \U0001f389\n- `resume.md` is ready"), "Done! resume.md is ready")
        self.assertEqual(live.speakable("..."), "")

    def test_every_voice_speaks_every_language(self):
        examples = {"en": "hello there", "hi": "नमस्ते", "bn": "নমস্কার", "gu": "નમસ્તે", "kn": "ನಮಸ್ಕಾರ", "ml": "നമസ്കാരം", "od": "ନମସ୍କାର", "pa": "ਸਤਿ ਸ੍ਰੀ", "ta": "வணக்கம்", "te": "నమస్కారం"}
        self.assertEqual({live.language_of(text): text for text in examples.values()}, examples)
        self.assertEqual(live.language_of("नमस्कार", "mr-IN"), "mr")
        for voice in live.VOICES.values():
            self.assertTrue(all(language in voice or language in live.OTHERS for language in [*examples, "mr"]))


class Sockets(unittest.TestCase):
    def pair(self):
        a, b = socket.socketpair()
        ends = ws.Socket(a, a.makefile("rb"), client=True), ws.Socket(b, b.makefile("rb"), client=False)
        for end in ends:
            self.addCleanup(end.drop)
        return ends

    def test_messages_of_any_size_arrive_whole(self):
        client, host = self.pair()
        for message in ("", "नमस्ते", b"\0\xff" * 30, b"x" * 300, "y" * 70_000):
            for one, other in ((client, host), (host, client)):
                threading.Thread(target=one.send, args=(message,), daemon=True).start()
                self.assertEqual(other.receive(), message)

    def test_pieces_are_joined_and_pings_answered(self):
        client, host = self.pair()
        host.sock.sendall(b"\x01\x03one" + b"\x89\x02hi" + b"\x80\x03two")
        self.assertEqual(client.receive(), "onetwo")
        client.send("next")
        self.assertEqual(host.receive(), "next")  # after skipping the pong

    def test_bad_messages_end_the_connection(self):
        for raw in (b"\x81\x02hi", b"\x82\xff" + struct.pack(">Q", 2**40) + b"abcd", b"\xc1\x80abcd"):  # unmasked, enormous, unknown flags
            client, host = self.pair()
            client.sock.sendall(raw)
            with self.assertRaises(ws.Closed) as caught:
                host.receive()
            self.assertEqual(caught.exception.code, 1002)

    def test_closing_wakes_whoever_waits_and_says_why(self):
        client, host = self.pair()
        host.close(1008, "too quiet")
        with self.assertRaises(ws.Closed) as caught:
            client.receive()
        self.assertEqual((caught.exception.code, caught.exception.reason), (1008, "too quiet"))
        with self.assertRaises(ws.Closed):
            client.send("anyone there?")


class Page:
    """The live screen in a browser: it plays every reply in no time, unless told to keep playing."""

    def __init__(self, port, secret, **headers):
        self.sock = ws.connect(f"ws://127.0.0.1:{port}/api/live", {"Origin": f"http://127.0.0.1:{port}", "Cookie": f"karma={secret}", **headers})
        self.got, self.sound, self.closed, self.playing = [], {}, False, False
        self.at = 0.0
        threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        try:
            while True:
                message = self.sock.receive()
                if isinstance(message, bytes):
                    turn = struct.unpack(">I", message[:4])[0]
                    self.sound[turn] = self.sound.get(turn, 0) + (len(message) - 4) / 2 / live.SPEAK_RATE
                    continue
                message = json.loads(message)
                self.got.append(message)
                if message["type"] == "end" and not self.playing:
                    self.tell(type="spoken", turn=message["turn"])
                elif message["type"] == "cut":
                    self.tell(type="stopped", turn=message["turn"], at=self.at)
        except ws.Closed:
            self.closed = True
        finally:
            self.sock.drop()

    def tell(self, **message):
        self.sock.send(json.dumps(message))

    def hear(self, *events):
        """What Saaras makes of the sound: (event, text) pairs."""
        self.sock.send(json.dumps(events).encode())

    def says(self, text):
        self.hear(("vad.speech_start", ""), ("transcript.partial", text), ("vad.speech_end", ""), ("transcript.final", text))

    def all(self, kind):
        return [m for m in self.got if m["type"] == kind]


class Talk(Base):
    def setUp(self):
        super().setUp()
        Fake.replies, Fake.chats, Fake.hold, Fake.busy, Fake.voices, Fake.sockets = ["Hi, what needs doing?"], [], None, 0, [], []
        for name, value in (("SETTLE", 0.0), ("UNFINISHED", 0.3), ("KEEP_ALIVE", 15.0), ("MIC_REST", 180.0)):
            self.addCleanup(setattr, live, name, getattr(live, name))
            setattr(live, name, value)
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]
        self.access = server.Access()
        self.server = server.make_server(self.karma, self.access, port=self.port)
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.hang_up)

    def hang_up(self):
        if self.karma.live:
            self.karma.live.stop()
        self.until(lambda: not self.karma.live)

    def until(self, ready, what="that", seconds=4):
        end = time.time() + seconds
        while not ready():
            if time.time() > end:
                self.fail(f"waited for {what}. {getattr(self, 'page', None) and self.page.got[-5:]}")
            time.sleep(0.005)

    def open(self, greeted=True):
        self.page = Page(self.port, self.access.secret)
        self.until(lambda: self.karma.live and [kind for kind, _ in Fake.sockets].count("mouth"), "a connection")
        if greeted:
            self.quiet(1)
        return self.page

    def quiet(self, replies):
        """Until this many replies are over."""
        self.until(lambda: len(Fake.chats) >= replies and not self.karma.live.turn and not self.karma.live.words, f"{replies} replies")

    def ask(self, text, *replies):
        """Say something, and wait until it's answered."""
        Fake.replies += replies
        before = len(self.thread("user"))
        self.page.says(text)
        self.until(lambda: len(self.thread("user")) > before and not Fake.replies and self.karma.live and not self.karma.live.turn, f"an answer to {text!r}")

    def thread(self, role="karma"):
        return [m["text"] for m in self.karma.state["messages"] if m["role"] == role]

    def results(self):
        """What the tools told the model, in the last request."""
        return [m["content"] for m in Fake.chats[-1]["messages"] if m["role"] == "tool"]


class Conversation(Talk):
    def test_it_greets_listens_and_answers(self):
        page = self.open()
        self.assertEqual(self.thread()[-1], "Hi, what needs doing?")
        self.ask("What's the plan for today?", "Two things. Start with the resume.")
        self.assertEqual(self.thread("user")[-1], "What's the plan for today?")
        self.assertEqual(self.thread()[-1], "Two things. Start with the resume.")
        self.assertEqual([m["text"] for m in page.all("line")], ["Hi, what needs doing?", "Two things.", "Start with the resume."])
        self.assertAlmostEqual(list(page.sound.values())[-1], 0.6, 2)
        self.assertEqual([m["content"] for m in Fake.chats[-1]["messages"][-2:]], ["Hi, what needs doing?", "What's the plan for today?"])

    def test_cutting_in_stops_it_and_it_knows_what_was_heard(self):
        page = self.open()
        page.playing, page.at = True, 0.5
        Fake.replies.append("One two three four five six seven eight nine ten.")
        page.says("Count to ten")
        self.until(lambda: len(page.all("end")) == 2, "the whole count")
        page.playing = False
        self.ask("Stop, what's left?", "Nothing.")
        self.assertEqual(len(page.all("cut")), 1)
        self.assertIn("One two three four five \u2014", self.thread())
        self.assertIn("One two three four five \u2014", [m["content"] for m in Fake.chats[-1]["messages"]])

    def test_hums_and_its_own_voice_do_not_stop_it(self):
        page = self.open()
        page.playing = True
        Fake.replies.append("I look at your files and tick what is done.")
        page.says("How do you work?")
        self.until(lambda: len(page.all("end")) == 2, "the reply")
        page.says("Mm-hmm")
        page.says("tick what is done")
        time.sleep(0.15)
        self.assertEqual((page.all("cut"), len(self.thread("user"))), ([], 1))
        self.assertEqual([m["on"] for m in page.all("duck")], [True, False, True, False])  # only quieter for a moment

    def test_going_on_after_a_pause_is_one_sentence(self):
        page = self.open()
        Fake.hold = threading.Event()
        page.says("I want to fix the login page")
        self.until(lambda: len(Fake.chats) == 2, "it to start thinking")
        page.says("and commit it tonight")
        self.until(lambda: len(Fake.chats) == 3, "it to think again")
        Fake.hold.set()
        self.until(lambda: self.thread("user") == ["I want to fix the login page and commit it tonight"], "one message")
        self.quiet(3)
        self.assertEqual(page.all("cut"), [])
        self.assertEqual(page.all("you")[-1]["text"], "I want to fix the login page and commit it tonight")
        self.assertEqual([m["content"] for m in Fake.chats[-1]["messages"] if m["role"] == "user"][1:], self.thread("user"))

    def test_it_waits_when_the_sentence_is_not_over(self):
        page = self.open()
        page.says("I need to finish my.")
        time.sleep(0.1)
        self.assertEqual(self.thread("user"), [])
        page.says("report")
        self.until(lambda: self.thread("user") == ["I need to finish my report"], "one message")

    def test_tapping_stop_is_not_a_question(self):
        page = self.open()
        Fake.hold = threading.Event()
        page.says("Tell me something")
        self.until(lambda: len(Fake.chats) == 2, "it to start thinking")
        page.tell(type="cut")
        self.until(lambda: not self.karma.live.turn, "the tap")
        Fake.hold.set()
        time.sleep(0.2)
        self.assertEqual((len(Fake.chats), self.karma.live.words, self.thread("user")), (2, "", ["Tell me something"]))

    def test_the_mic_can_be_turned_off(self):
        page = self.open()
        page.tell(type="mic", on=False)
        self.until(lambda: not self.karma.live.mic, "the mic to go off")
        page.says("a private phone call")
        time.sleep(0.1)
        self.assertEqual((page.all("you"), self.thread("user")), ([], []))
        page.tell(type="mic", on=True)
        self.until(lambda: self.karma.live.mic, "the mic to come on")
        self.ask("Back again", "Good.")

    def test_the_mic_goes_off_by_itself(self):
        live.MIC_REST = 0.05
        page = self.open()
        self.until(lambda: page.all("mic"), "the mic to go off")
        self.assertFalse(page.all("mic")[0]["on"])

    def test_silence_and_goodbye(self):
        page = self.open()
        self.ask("Let me work", [("mic_off", {})], "Sure, tap the mic when you need me.")
        self.until(lambda: page.all("mic"), "the mic to go off")
        self.assertFalse(page.all("mic")[0]["on"])
        page.tell(type="mic", on=True)
        Fake.replies += [[("end", {})], "Bye!"]
        self.until(lambda: self.karma.live.mic, "the mic to come on")
        page.says("Goodbye")
        self.until(lambda: page.closed and not self.karma.live, "it to hang up")
        self.assertEqual(self.thread()[-1], "Bye!")

    def test_the_voice_can_change(self):
        page = self.open()
        page.tell(type="voice", name="dev", speed="faster")
        self.until(lambda: "This is how I sound now." in Fake.voices, "a sample")
        self.assertIn("dev_en_conversational", Fake.voices)
        self.assertEqual((self.karma.state["voice"]["name"], self.karma.state["voice"]["speed"]), ("dev", "faster"))
        self.until(lambda: not self.karma.live.turn, "quiet")
        self.assertNotIn("This is how I sound now.", self.thread())

    def test_only_one_conversation_at_a_time(self):
        first = self.open()
        Fake.replies.append("Hello again.")
        second = self.open(greeted=False)
        self.until(lambda: first.closed and second.all("line"), "the switch")
        self.assertIn("another window", first.all("bye")[0]["text"])
        self.assertFalse(second.closed)


class Trouble(Talk):
    def drop(self, kind):
        next(sock for name, sock in reversed(Fake.sockets) if name == kind).abort()

    def test_it_connects_again_when_the_line_drops(self):
        self.open()
        self.ask("Hello", "Hi.")
        for kind in ("ears", "mouth"):
            before = len(Fake.sockets)
            self.drop(kind)
            self.until(lambda: len(Fake.sockets) > before, f"new {kind}")
            self.until(lambda: self.karma.live.ears.sock and self.karma.live.mouth.sock, "both to be ready")
            self.ask(f"Still there after the {kind}?", "Yes, I'm here.")
        self.assertEqual(self.thread()[-1], "Yes, I'm here.")

    def test_a_refused_key_ends_it_with_the_reason(self):
        Fake.refuse = True
        page = Page(self.port, self.access.secret)
        self.until(lambda: page.closed, "it to end")
        self.assertIn("didn't accept the API key", page.all("bye")[0]["text"])
        self.assertTrue(sarvam.rejected)

    def test_a_busy_moment_is_not_an_error(self):
        page = self.open()
        Fake.busy = 1
        self.ask("Hello", "Hi.")
        self.assertEqual((self.thread()[-1], page.all("notice")), ("Hi.", []))
        Fake.busy = 2
        page.says("Hello again")
        self.until(lambda: page.all("notice"), "a notice")

    def test_a_failed_answer_is_admitted(self):
        page = self.open()
        self.karma.live.chat.stream = lambda *_: (_ for _ in ()).throw(sarvam.SarvamError("I couldn't reach Sarvam."))
        page.says("Hello?")
        self.until(lambda: page.all("notice"), "a notice")
        self.assertFalse(page.closed)

    def test_nonsense_from_the_model_does_no_harm(self):
        self.open()
        self.ask("Do something odd", [("format_disk", {}), ("__init__", {}), ("mark", {"check": "999", "done": True}), ("plan_task", {"what": 1})], "Sorry, I can't.")
        self.assertEqual(self.results()[:2], ["There is no such tool."] * 2)
        self.assertTrue(all("didn't work" in result for result in self.results()[2:]))


class Doing(Talk):
    def begin(self):
        """A task with one check done and one left."""
        task = self.add()
        self.settle()
        self.edit("Intern, Beta", "Intern, Beta\nEngineer, Acme")
        self.assertEqual([c["met"] for c in task["checks"]], [True, False])
        self.karma.state["suggestions"].clear()
        task["checks"][1]["offered"] = True  # so it's drafted only when asked for
        self.open()
        return task

    def test_a_task_starts_only_after_the_plan_was_heard(self):
        page = self.open()
        self.ask("I need to update my resume", [("plan_task", {"request": "Update my resume"})], [("start_task", {})], "I'll look for the Acme role. Right?")
        self.assertEqual(self.karma.state["tasks"], [])
        self.assertIn("Not started yet", self.results()[-1])
        card = next(m for m in self.karma.state["messages"] if m.get("kind") == "draft")
        self.assertEqual((page.all("card")[-1]["id"], card["text"]), (card["id"], ""))
        self.ask("Only the Acme part", [("change_plan", {"checks": ["Shows the Acme role"], "place": "anywhere"})], "Just that, anywhere?")
        self.ask("Yes", [("start_task", {})], "I'm on it.")
        task = self.karma.state["tasks"][0]
        self.assertEqual(([c["text"] for c in task["checks"]], task["target"]), (["Shows the Acme role"], "*"))
        self.assertNotIn("I'm watching for it. You don't need to tell me when you're done.", self.thread())  # said aloud, so not written as well

    def test_a_draft_is_added_only_after_a_clear_yes(self):
        task = self.begin()
        before = self.resume.read_text()
        self.ask("Write the missing part and add it, yes", [("draft", {"check": task["checks"][1]["id"]})], [("add_draft", {})], "Maintainer at Docling. Add it?")
        self.assertIn("Not added yet", self.results()[-1])
        for said in ("Hmm, maybe", "Yes, but make it longer"):  # the model is wrong here, and Prism stops it
            self.ask(said, [("add_draft", {})], "Shall I?")
            self.assertIn("wasn't a clear yes", self.results()[-1])
        self.ask("Say since 2024", [("change_draft", {"text": "- Maintainer, Docling, since 2024"}), ("add_draft", {})], "Like this?")
        self.assertEqual(self.resume.read_text(), before)
        self.ask("Yes, add it", [("add_draft", {})], "Added.")
        self.assertIn("- Maintainer, Docling, since 2024", self.resume.read_text())
        self.ask("Undo that", [("undo", {})], "It's out again.")
        self.assertEqual(self.resume.read_text(), before)

    def test_saying_it_is_done_ticks_it_and_planning_to_does_not(self):
        task = self.begin()
        check = task["checks"][1]
        self.ask("I'll do the Docling part tomorrow", [("mark", {"check": check["id"], "done": True})], "Okay, tomorrow then.")
        self.assertFalse(check["met"])
        self.ask("I already did the Docling part", [("mark", {"check": check["id"], "done": True})], "That's everything!")
        self.assertEqual((check["met"], check["by"]), (True, "you"))
        self.assertEqual([m["kind"] for m in self.karma.state["messages"] if "kind" in m][-1], "finished")
        self.ask("That's wrong", [("mark", {"check": check["id"], "done": False})], "Unticked.")
        self.assertFalse(check["met"])

    def test_deleting_needs_a_yes_and_can_be_undone(self):
        task = self.begin()
        self.ask("How is it going?", [("delete_task", {"task": task["id"]})], "Do you want it gone?")
        self.assertEqual(len(self.karma.state["tasks"]), 1)
        self.ask("Delete the resume one", [("delete_task", {"task": task["id"]})], "Gone.")
        self.assertEqual(self.karma.state["tasks"], [])
        self.ask("Bring it back", [("undo", {})], "It's back.")
        self.assertEqual(self.karma.state["tasks"], [task])

    def test_answering_its_question_settles_the_card(self):
        task = self.begin()
        check = task["checks"][1]
        self.karma.say("Is it done?", kind="ask", task=task["id"], check=check["id"])
        self.ask("Yes it is", [("mark", {"check": check["id"], "done": True})], "Great.")
        self.assertEqual(next(m for m in self.karma.state["messages"] if m.get("kind") == "ask")["answer"], "Yes, it's done")
        self.assertTrue(check["met"])

    def test_it_stays_in_the_users_language_after_doing_something(self):
        self.begin()
        self.karma.live.settings["last"] = "ta-IN"
        self.karma.live.settings["language"] = "ta-IN"
        self.page.sock.send(json.dumps([("vad.speech_end", "")]).encode())
        Fake.replies += [[("show", {"what": "list"})], "இதோ."]
        self.karma.live.events.put(("heard", {"event": "transcript.final", "text": "என் பட்டியல்", "language": "ta-IN"}))
        self.until(lambda: self.thread()[-1] == "இதோ.", "the answer")
        self.assertTrue(self.results()[-1].endswith("(Say this in Tamil.)"))
        self.assertIn("nila_ta_customer", Fake.voices)

    def test_the_model_knows_who_did_what(self):
        task = self.begin()
        self.karma.mark(task["checks"][1]["id"], True)
        facts = self.karma.live.facts()
        self.assertIn(f"[{task['checks'][1]['id']}]: done. They marked this done", facts)
        self.assertNotIn("You marked", facts)

    def test_cards_come_up_when_asked(self):
        self.begin()
        for what, kind in (("list", "list"), ("proof", "task"), ("sent", "sent"), ("folders", "places"), ("help", "help")):
            self.ask(f"Show me the {what}", [("show", {"what": what})], "There.")
            card = self.page.all("card")[-1]["id"]
            self.assertEqual(next(m for m in self.karma.state["messages"] if m["id"] == card)["kind"], kind)


class News(Talk):
    def test_it_says_what_it_ticked(self):
        self.add()
        page = self.open()
        Fake.replies += ["Your Acme role is in. Nice!", "I wrote the next one. Shall I add it?"]
        self.settle()
        self.edit("Intern, Beta", "Intern, Beta\nEngineer, Acme")
        self.until(lambda: "Your Acme role is in. Nice!" in self.thread(), "the news")
        self.notes.assert_not_called()  # it was said out loud, so no notification as well
        told = Fake.chats[1]
        self.assertIn("Ticked: Shows the Acme role", told["messages"][-1]["content"])
        self.assertNotIn("tools", told)  # nothing in a file can make it act
        cards = {m["id"]: m.get("kind") for m in self.karma.state["messages"]}
        self.assertEqual(cards[page.all("card")[0]["id"]], "task")

    def test_several_things_are_said_in_one_go(self):
        page = self.open()
        page.hear(("vad.speech_start", ""), ("transcript.partial", "Let me think"))
        self.until(lambda: page.all("you"), "the first words")
        for text in ("One is ticked.", "Two is ticked."):
            self.karma.live.news(text)
        page.tell(type="mic", on=False)  # they never finish the sentence
        Fake.replies.append("Both are ticked.")
        self.until(lambda: self.thread()[-1] == "Both are ticked.", "the news")
        self.assertIn("One is ticked. Two is ticked.", Fake.chats[-1]["messages"][-1]["content"])

    def test_news_waits_until_nobody_is_talking(self):
        self.add()
        page = self.open()
        page.hear(("vad.speech_start", ""), ("transcript.partial", "So I was"))
        self.until(lambda: page.all("you"), "the first words")
        self.settle()
        self.edit("Intern, Beta", "Intern, Beta\nEngineer, Acme")
        time.sleep(0.15)
        self.assertEqual(len(Fake.chats), 1)
        Fake.replies += ["I see.", "Also, one is ticked."]
        page.hear(("vad.speech_end", ""), ("transcript.final", "So I was thinking."))
        self.until(lambda: self.thread()[-1] == "Also, one is ticked.", "both answers")

    def test_without_live_mode_it_is_a_notification_again(self):
        self.add()
        page = self.open()
        page.sock.close()
        self.until(lambda: not self.karma.live, "it to end")
        self.settle()
        self.edit("Intern, Beta", "Intern, Beta\nEngineer, Acme")
        self.notes.assert_called_once()


class Private(Talk):
    def test_everything_sent_is_listed_once_and_keys_are_blanked(self):
        self.add()
        self.open()
        self.ask("My password: hunter22 is in the notes", "Don't tell me that.")
        self.ask("Second question", "Second answer.")
        sent = {x["what"]: x["body"] for x in self.karma.store.sent()}
        talk = sent["Your conversation in live mode"]
        self.assertNotIn("hunter22", talk + json.dumps(Fake.chats))
        for text in ("My [REDACTED] is in the notes", "Second question", "Don't tell me that.", "You are Karma", "Update my resume"):
            self.assertEqual(talk.count(text), 1, text)
        for message in Fake.chats[-1]["messages"][1:]:
            self.assertIn(message["content"], talk)
        self.assertEqual(sent["Your voice, live"], "")
        self.assertIn("Second answer.", sent["Karma's own words in live mode"])

    def test_only_karmas_own_page_can_open_it(self):
        good = f"karma={self.access.secret}"
        for headers in ({"Origin": "https://evil.example"}, {"Cookie": "karma=wrong"}, {"Origin": "null"}):
            with self.assertRaises(ws.Refused) as caught:
                Page(self.port, self.access.secret, **headers)
            self.assertIn(caught.exception.status, (401, 403))
        link = http.client.HTTPConnection("127.0.0.1", self.port)
        self.addCleanup(link.close)
        here = {"Cookie": good, "Origin": f"http://127.0.0.1:{self.port}"}
        for headers, status in (({"Cookie": good}, 403), ({**here, "Host": "evil.example"}, 403), (here, 400)):  # no origin, a name that isn't ours, and no WebSocket
            link.request("GET", "/api/live", headers=headers)
            reply = link.getresponse()
            reply.read()
            self.assertEqual(reply.status, status)
        self.karma.state["started"] = False
        with self.assertRaises(ws.Refused) as caught:
            Page(self.port, self.access.secret)
        self.assertEqual(caught.exception.status, 409)
        self.assertIsNone(self.karma.live)


if __name__ == "__main__":
    unittest.main()
