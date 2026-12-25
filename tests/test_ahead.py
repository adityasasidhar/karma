import os
import time
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

from karma import ahead, engine, files, server
from tests import fake_sarvam
from tests.test_karma import Base

FRIDAY = datetime(2026, 12, 25, 21, 0).timestamp()


def on(text, now=FRIDAY):
    at = ahead.deadline(text, now)
    return at and time.strftime("%Y-%m-%d %H:%M", time.localtime(at))


class Dates(unittest.TestCase):
    def test_how_people_say_when_something_is_due(self):
        said = {
            "Submit the lab by Friday": "2026-12-25 23:59", "Submit the lab by next Friday": "2027-01-01 23:59", "Slides for thurs": "2026-12-31 23:59", "Finish it tomorrow": "2026-12-26 23:59",
            "Send it on Monday": "2026-12-28 23:59", "Finish the essay before Tuesday": "2026-12-28 23:59", "Call Ravi the day after tomorrow": "2026-12-27 23:59",
            "Pay rent by 1 Jan": "2027-01-01 23:59", "Give the talk on Jan 5th": "2027-01-05 23:59", "Report due 2026-12-31": "2026-12-31 23:59", "Submit by the 3rd of January": "2027-01-03 23:59",
            "Ship it in two weeks": "2027-01-08 23:59", "Finish the draft by the end of the week": "2026-12-27 23:59", "Do it by the end of the month": "2026-12-31 23:59",
            "Finish by 11 pm": "2026-12-25 23:00", "Finish by 5pm": "2026-12-26 17:00", "Submit the lab by 10:30 am on Monday": "2026-12-28 10:30",
        }
        self.assertEqual({text: on(text) for text in said}, said)

    def test_words_that_only_look_like_a_date(self):
        for text in ("Update my resume", "Write the Sunday newsletter", "Write about the sun", "Fix May 5 bugs", "Buy pens for 2 markers", "Tidy today's notes", "Submit by 30 February", "March through the notes", ""):
            self.assertEqual(on(text), 0, text)

    def test_a_day_as_people_say_it(self):
        self.assertEqual(ahead.due_label(ahead.end_of(date.today())), "today")
        self.assertEqual(ahead.due_label(ahead.end_of(date.today() + timedelta(1), ahead.moment(17, 0))), "tomorrow, 5:00 PM")
        self.assertEqual(ahead.from_day(""), 0)
        self.assertEqual(ahead.day(ahead.from_day(str(date.today()))), "today")


class LooseEnds(unittest.TestCase):
    def test_what_a_note_leaves_open(self):
        note = ("# Plan\n- [ ] Write the abstract\n- [x] Pick a title\nTODO: add figures\n1. [ ] **Email** [Ravi](http://x.y)\n\\todo{cite Knuth here}\n<!-- TODO(me): fix the table -->\n"
                "- [ ] \n- [ ] Later:\nTODO list for Monday\nmy todo is long\n```\n- [ ] Not in code\n```\n- [ ] Write the abstract\n")
        self.assertEqual(ahead.loose_ends(note), ["Write the abstract", "Add figures", "Email Ravi", "Cite Knuth here", "Fix the table"])

    def email(self, to, more, days=1.0, subject="Hi"):
        at = time.time() - days * 86400
        return {"id": f"gmail:{at}", "app": "gmail", "at": at, "text": f'Sent an email to {to}, subject "{subject}"', "more": more, "item": ""}

    def test_promises_in_email(self):
        found = ahead.promises([self.email('"Meera Rao" <meera@x.com>', "Thanks! I'll send you the budget tomorrow. Bye"), self.email("a@x.com, b@x.com", "I will review your draft", 0.5)])
        self.assertEqual([(p["text"], p["where"].split()[2]) for p in found], [("Send Meera the budget tomorrow", "Meera"), ("Review their draft", "them")])
        self.assertEqual(ahead.day(found[0]["due"]), "today")  # tomorrow, as it was yesterday

    def test_a_promise_that_was_kept_or_never_made(self):
        kept = [self.email("meera@x.com", "I'll send the budget tomorrow", 2), self.email("meera@x.com", "Here it is", 1, "Budget")]
        self.assertEqual(ahead.promises(kept), [])
        self.assertEqual(ahead.promises([self.email("meera@x.com", "I'll be there. Will you send the budget?"), self.email("meera@x.com", "I'll send the budget", 9)]), [])

    def test_copied_files_are_not_loose_ends(self):
        now = time.time()
        same = {f"/x/{i}.md": (int((now - 500) * 1e9), 5) for i in range(30)}
        mine = {"/x/plan.md": (int((now - 9000) * 1e9), 5), "/x/old.md": (int((now - 40 * 86400) * 1e9), 5), "/x/code.py": (int((now - 9500) * 1e9), 5), "/x/LICENSE.md": (int((now - 9900) * 1e9), 5)}
        self.assertEqual([path for path, _ in ahead.worked_on(same | mine, now)], ["/x/plan.md"])


class Proactive(Base):
    def setUp(self):
        super().setUp()
        self.ahead = self.karma.ahead
        self.notes_file = self.work / "plan.md"
        self.notes_file.write_text("- [ ] Write the abstract by tomorrow\n- [ ] Ask Ravi about figures\n- [ ] Book the train\n")

    def kinds(self):
        return [m.get("kind") for m in self.karma.state["messages"]]

    def shown(self):
        return [n["text"] for n in self.karma.view()["noticed"]]

    def at(self, hour):
        """Pretend it's this hour today."""
        now = datetime.now().replace(hour=hour, minute=30).timestamp()
        return mock.patch.object(ahead.time, "time", return_value=now)

    def test_loose_ends_are_found_without_sending_anything(self):
        before = len(fake_sarvam.Fake.seen)
        self.ahead.step()
        self.assertEqual(self.shown(), ["Write the abstract by tomorrow", "Ask Ravi about figures"])  # two from each note at most
        self.assertEqual(self.kinds()[-1], "noticed")
        self.assertEqual(len(fake_sarvam.Fake.seen), before)
        self.ahead.next_scan = 0
        self.ahead.step()
        self.assertEqual(self.kinds().count("noticed"), 1)  # introduced once

    def test_waving_one_away_makes_room_for_the_next(self):
        self.ahead.scan()
        self.ahead.hush(self.karma.view()["noticed"][0]["id"])
        self.assertEqual(self.shown(), ["Ask Ravi about figures", "Book the train"])
        self.ahead.scan()
        self.assertEqual(self.shown(), ["Ask Ravi about figures", "Book the train"])

    def test_one_that_was_done_or_is_out_of_sight_goes(self):
        self.ahead.scan()
        self.notes_file.write_text("- [x] Write the abstract by tomorrow\n- [ ] Ask Ravi about figures\n")
        self.ahead.scan()
        self.assertEqual(self.shown(), ["Ask Ravi about figures"])
        self.karma.toggle_folder(str(self.work))
        self.assertEqual(self.shown(), [])

    def test_adding_one_makes_a_plan_that_looks_in_that_note(self):
        self.ahead.scan()
        found = self.karma.view()["noticed"][0]
        self.karma.take(found["id"])
        draft = self.karma.state["messages"][-1]
        self.assertEqual((draft["kind"], draft["options"][0]["path"], ahead.day(draft["due"])), ("draft", str(self.notes_file), "tomorrow"))
        self.assertNotIn(found["text"], self.shown())
        self.karma.confirm(draft["id"], draft["name"], draft["checks"], str(self.notes_file))
        self.assertEqual(self.karma.view()["tasks"][0]["status"], "Due tomorrow")
        self.assertNotIn(found["text"], self.shown())
        with self.assertRaises(engine.Problem):
            self.karma.take("gone")

    def test_a_deadline_from_what_was_typed_can_be_changed(self):
        self.karma.plan("update my resume by tomorrow")
        draft = self.karma.state["messages"][-1]
        self.karma.confirm(draft["id"], draft["name"], draft["checks"], "*")
        task = self.karma.state["tasks"][-1]
        self.assertIn("It's due tomorrow", self.karma.state["messages"][-1]["text"])
        self.karma.edit_checks(task["id"], task["checks"], ahead.from_day(str(date.today() - timedelta(1))))
        view = self.karma.view()["tasks"][0]
        self.assertEqual((view["status"], view["late"]), ("Was due yesterday", True))
        self.karma.edit_checks(task["id"], task["checks"])  # leaving the date out leaves it alone
        self.assertTrue(task["due"])
        self.karma.edit_checks(task["id"], task["checks"], 0)
        self.assertEqual(self.karma.view()["tasks"][0]["status"], "Watching")

    def test_the_brief(self):
        done, late, other = self.add(["One"]), self.add(["Two"]), self.add(["Three"])
        done["name"], late["name"], other["name"] = "Old thing", "Late thing", "Other thing"
        self.karma.mark(done["checks"][0]["id"], True)
        self.karma.set_due(late, ahead.from_day(str(date.today() - timedelta(1))))
        self.karma.hear("Good morning!")
        self.wait_until_idle()
        said = self.karma.state["messages"][-1]
        self.assertEqual(said["kind"], "brief")
        for part in ('You finished "Old thing" today.', '"Late thing" was due yesterday.', "2 loose ends that aren't on your list"):
            self.assertIn(part, said["text"])
        first = self.karma.view()["first"]
        self.assertEqual((first["task"], first["why"]), (late["id"], "It was due yesterday."))
        self.notes.assert_not_called()  # they asked, so they're looking
        self.ahead.later(late["id"])
        self.assertEqual(self.karma.view()["first"]["task"], other["id"])

    def test_the_brief_comes_once_a_day_at_the_hour_that_was_picked(self):
        self.karma.state["briefed"] = ""
        eight = datetime.now().replace(hour=8, minute=0).timestamp()
        self.assertFalse(self.ahead.brief_due(eight - 60))
        self.assertTrue(self.ahead.brief_due(eight + 60))
        self.assertFalse(self.ahead.brief_due(eight + 120))
        self.assertTrue(self.ahead.brief_due(eight + 86400 * 2))
        self.karma.set_brief("")
        self.assertFalse(self.ahead.brief_due(eight + 86400 * 4))
        with self.assertRaises(engine.Problem):
            self.karma.set_brief("25:00")

    def test_a_brief_with_nothing_in_it_is_kept_back(self):
        self.notes_file.unlink()
        before = len(self.karma.state["messages"])
        self.ahead.brief()
        self.assertEqual(len(self.karma.state["messages"]), before)
        self.notes.assert_not_called()

    def test_the_time_can_be_said(self):
        for text, at in {"brief me at 9": "09:00", "Brief me every day at 7:30 am": "07:30", "hey karma, send me my morning brief at 6 pm": "18:00", "stop the morning brief": "", "No more briefs": ""}.items():
            self.karma.hear(text)
            self.assertEqual(self.karma.state["brief"], at, text)
        for text in ("Write a brief at work", "Finish the design brief", "Send Ravi the brief at 9"):
            self.assertEqual((engine.brief_time(text), engine.question(text)), (None, None), text)

    def test_reminders_come_twice_and_not_at_night(self):
        self.karma.set_due(task := self.add(["Shows the Acme role"]), time.time() + 3 * 86400)
        due = task["due"]
        for before, times in ((2 * 86400, 0), (20 * 3600, 1), (19 * 3600, 1), (3 * 3600, 2), (3600, 2), (-3600, 2)):
            self.ahead.remind(due - before)
            self.assertEqual(self.notes.call_count, times, before)
        self.assertIn("Still open: Shows the Acme role.", self.notes.call_args.args)
        self.karma.state["briefed"], self.ahead.next_scan = "9999", time.monotonic() + 99
        self.karma.state["brief"] = ""
        with mock.patch.object(self.ahead, "remind") as remind:
            for hour, times in ((3, 0), (23, 0), (12, 1)):
                self.ahead.next_look = 0
                with self.at(hour):
                    self.ahead.step()
                self.assertEqual(remind.call_count, times, hour)

    def test_something_already_close_needs_no_reminder(self):
        self.karma.set_due(self.add(), time.time() + 3600)
        self.ahead.remind(time.time())
        self.notes.assert_not_called()

    def test_trouble_here_never_stops_the_watching(self):
        looks, waits = [], iter([False, False, True])
        with mock.patch.object(self.ahead, "step", side_effect=RuntimeError("odd note")), mock.patch.object(self.karma, "look", lambda: looks.append(1)), \
                mock.patch.object(self.karma.stop, "wait", lambda seconds: next(waits)), mock.patch.object(self.karma.apps, "start"), mock.patch("builtins.print"):
            self.karma.run()
        self.assertEqual(len(looks), 2)

    def test_asking_for_loose_ends(self):
        self.karma.hear("any loose ends?")
        self.wait_until_idle()
        self.assertEqual(self.kinds()[-1], "noticed")

    def test_paused_means_quiet(self):
        self.karma.state.update(paused=True, briefed="")
        self.ahead.step()
        self.assertEqual((self.ahead.noticed, self.notes.call_count), ([], 0))

    def test_a_question_comes_with_what_was_seen_and_a_recommendation(self):
        self.add(["Shows Acme but is unsure"])
        self.settle()
        self.edit("Intern, Beta", "Engineer, Acme")
        needs = self.karma.view()["needs"]
        self.assertEqual([m["kind"] for m in needs], ["ask"])
        self.assertIn("Engineer, Acme", needs[0]["seen"])
        self.assertEqual((needs[0]["lean"], needs[0]["advice"]), ("", "I can't tell either way."))
        self.assertEqual(self.karma.advice({}, {"probability": 0.8})["lean"], "yes")
        self.assertIn("missing", self.karma.advice({}, {"probability": 0.95})["advice"])
        self.karma.answer(needs[0]["id"], True)
        self.assertEqual(self.karma.view()["needs"], [])

    def test_what_happened_can_be_looked_back_on(self):
        self.add(["Shows the Acme role", "Mentions the Docling work"])
        self.settle()
        self.edit("Intern, Beta", "Intern, Beta\nEngineer, Acme")
        self.settle()
        self.assertEqual([e["kind"] for e in self.karma.view()["log"]], ["watch", "tick", "draft"])
        self.assertEqual(self.karma.view()["doing"], "")
        self.assertFalse(self.karma.view()["first"]["draft"])  # one is waiting already
        self.karma.hear("What did you do today?")
        self.assertEqual(self.kinds()[-1], "log")

    def test_what_it_is_doing_shows_while_it_does_it(self):
        seen = []
        with mock.patch.object(engine.sarvam, "write_json", side_effect=lambda *a: seen.append(self.karma.view()["doing"]) or {"is_task": False}):
            self.karma.plan("hm")
        self.assertEqual((seen, self.karma.doing), (["Working out how to tell it's done"], []))

    def test_news_from_an_app_is_told_once(self):
        thing = {"item": "github:https://github.com/a/b/pull/1", "app": "github", "name": "Review the parser", "check": "Reviewed", "where": "a/b", "at": 0}
        self.karma.state["apps"]["github"] = {"who": "a", "on": True, "trouble": "", "refused": False, "events": [], "due": []}
        self.karma.apps.keys["github"] = {"token": "x"}
        self.ahead.arrivals()
        self.karma.state["apps"]["github"]["due"] = [thing]
        self.ahead.arrivals()
        self.ahead.arrivals()
        self.notes.assert_called_once_with("New on GitHub", '"Review the parser".')
        self.karma.track(thing["item"])
        self.assertEqual(self.karma.view()["tasks"][0]["link"], "https://github.com/a/b/pull/1")

    def test_questions(self):
        asked = {"what's new?": "brief", "Good evening": "brief", "catch me up": "brief", "what did I miss?": "brief", "where do I start?": "brief", "what should I do next?": "brief", "what needs my attention": "brief",
                 "what have you done lately?": "log", "what did I finish this week": "log", "any loose ends?": "loose", "what did I promise?": "loose"}
        self.assertEqual({q: engine.question(q) for q in asked}, asked)
        tasks = ["Write what I did this week", "Tie up the loose ends in chapter 3", "Start with the intro", "Write the good morning post", "Log my activity in the diary"]
        self.assertEqual({t: engine.question(t) for t in tasks}, dict.fromkeys(tasks))


class Opening(Base):
    def test_only_documents_in_view_are_opened(self):
        task = self.add(target=str(self.resume))
        with mock.patch.object(files, "show", return_value=True) as show:
            self.karma.open_file(task["id"])
            show.assert_called_once_with(str(self.resume))
            self.assertEqual(self.karma.view()["tasks"][0]["file"], "resume.md")
            script = self.work / "run.sh"
            script.write_text("rm -rf nothing")
            for target in (str(script), str(self.work / "gone.md"), os.path.dirname(str(self.work)) + "/elsewhere.md", "*", "@github"):
                task["target"] = target
                with self.assertRaises(engine.Problem):
                    self.karma.open_file(task["id"])
            show.assert_called_once()

    def test_a_phone_cannot_open_files_or_change_the_login(self):
        access = server.Access()
        web = server.make_server(self.karma, access, port=0)
        self.addCleanup(web.server_close)
        phone = mock.Mock(client_address=("192.168.1.9", 5))
        phone.is_local = lambda: False
        for action in ("open", "login", "icon", "quit"):
            with self.assertRaisesRegex(engine.Problem, "on your laptop"):
                web.RequestHandlerClass.act(phone, {"action": action, "task": "1"})


if __name__ == "__main__":
    unittest.main()
