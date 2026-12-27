import http.client
import json
import os
import shutil
import sqlite3
import stat
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from karma import __main__ as main
from karma import engine, files, judge, notify, sarvam, server, store
from tests import fake_sarvam

RESUME = "# Asha\n\n## Experience\nIntern, Beta\n\n## Open source\n\n## Education\nABC College\n"


def planning(request):
    """Have the talking model plan this, then say something about it."""
    fake_sarvam.Fake.replies += [[("plan_task", {"request": request})], "Does that look right?"]


class Base(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(os.path.realpath(self.temp.name))
        self.work = root / "work"
        self.work.mkdir()
        self.resume = self.work / "resume.md"
        self.resume.write_text(RESUME)
        # A home of their own, so tests behave the same whoever runs them and wherever temporary files live.
        settings = mock.patch.dict(os.environ, HOME=str(root), USERPROFILE=str(root), KARMA_HOME=str(root / "data"), SARVAM_API_KEY="test-key-123")
        settings.start()
        self.addCleanup(settings.stop)
        quiet = mock.patch.object(notify, "send")  # tests never pop anything up on a real desktop
        self.notes = quiet.start()
        self.addCleanup(quiet.stop)
        self.fake, sarvam.BASE = fake_sarvam.start()
        self.addCleanup(self.fake.server_close)
        self.addCleanup(self.fake.shutdown)
        fake_sarvam.Fake.seen.clear()
        fake_sarvam.Fake.replies.clear()
        fake_sarvam.Fake.chats.clear()
        fake_sarvam.Fake.lines, fake_sarvam.Fake.doubts, fake_sarvam.Fake.refuse, sarvam.rejected = [], (), False, False
        engine.QUIET, engine.SUGGEST_AFTER = 0.0, 0.05
        self.karma = engine.Karma(store.Store())
        self.addCleanup(self.karma.store.db.close)
        self.karma.set_folders([str(self.work)])
        self.karma.begin()

    def settle(self):
        for _ in range(4):
            self.karma.look()
            time.sleep(0.02)

    def wait_until_idle(self):
        deadline = time.time() + 5
        while (self.karma.busy or time.time() < deadline - 4.95) and time.time() < deadline:
            time.sleep(0.01)

    def add(self, checks=("Shows the Acme role", "Mentions the Docling work"), target=None):
        self.karma.plan("update my resume")
        draft = self.karma.state["messages"][-1]
        self.karma.confirm(draft["id"], draft["name"], list(checks), target or draft["options"][0]["path"])
        return self.karma.state["tasks"][-1]

    def shown_to_prism(self):
        """The evidence in each request to Prism, oldest first."""
        return [json.loads(body)["state"]["diff"] for path, body in fake_sarvam.Fake.seen if path == "/v2/systemone"]

    def edit(self, old, new):
        self.resume.write_text(self.resume.read_text().replace(old, new))
        self.settle()


class FirstRun(Base):
    def test_the_guide_goes_from_the_first_task_to_the_first_tick(self):
        self.assertEqual(self.karma.view()["guide"], "task")
        self.karma.plan("update my resume")
        self.assertEqual(self.karma.view()["guide"], "plan")
        draft = self.karma.state["messages"][-1]
        self.karma.confirm(draft["id"], draft["name"], draft["checks"], str(self.resume))
        self.assertEqual(self.karma.view()["guide"], "work")
        task = self.karma.state["tasks"][0]
        self.karma.flip(task["id"], task["checks"][1]["id"])
        self.assertEqual(self.karma.view()["guide"], "work")  # they ticked that one themselves
        self.edit("Intern, Beta", "Engineer, Acme role\nIntern, Beta")
        self.assertEqual(self.karma.view()["guide"], "tick")

    def test_a_dropped_plan_goes_back_to_the_first_task(self):
        self.karma.plan("update my resume")
        self.karma.drop(self.karma.state["messages"][-1]["id"])
        self.assertEqual(self.karma.view()["guide"], "task")

    def test_it_never_comes_back_or_shows_up_for_someone_who_knows_karma(self):
        self.karma.state["guide"] = False
        self.karma.begin()
        self.assertEqual(self.karma.view()["guide"], "")
        self.assertFalse(store.EMPTY["guide"])


class Flow(Base):
    def test_finds_the_right_file(self):
        self.karma.plan("update my resume")
        self.assertEqual(self.karma.state["messages"][-1]["options"][0]["label"], "work/resume.md")

    def test_a_file_that_only_looks_alike_is_not_picked(self):
        for name in ("test_app.c", "apply_window.c", "test_five.py"):
            (self.work / name).write_text("x\n")
        self.karma.plan("um, I think the number one should be to apply for five job applications.")
        self.assertEqual([o["label"] for o in self.karma.state["messages"][-1]["options"]], ["Anywhere I can look"])

    def test_file_names_match_by_whole_words(self):
        for task, right, wrong in (
            ("Apply for five job applications", ["Job application tracker.xlsx"], ["app.h", "test_app.c", "apply.py", "five.txt"]),
            ("Update my resume with my new job", ["ResumeFinal.docx", "Aditya_Resume2025.pdf"], ["sum.py", "me.png"]),
            ("Finish my lab report", ["labreport.docx", "lab-reports.md", "LabReport2.docx"], ["slab.txt", "reporter.py"]),
            ("Finish hw3", ["hw3.pdf"], ["hw2.pdf", "3.txt"]),
            ("Submit the art essay today", ["art_essays.docx"], ["cart.py", "start.sh", "submit.py", "today.md"]),
        ):
            self.assertEqual(sorted(files.best_matches(task, right + wrong)), sorted(right), task)
        for task, best, other in (("Do assignment 2", "assignment2.pdf", "assignment1.pdf"), ("Write chapter three", "chapter_three.md", "chapter_two.md"), ("Finish my lab report", "labreport.docx", "report.md")):
            self.assertEqual(files.best_matches(task, [other, best]), [best, other])

    def test_real_work_ticks_and_a_typo_does_not(self):
        task = self.add()
        self.settle()
        self.edit("ABC College", "ABC  College")
        self.assertEqual([c["met"] for c in task["checks"]], [False, False])
        self.edit("Intern, Beta", "Intern, Beta\nEngineer, Acme")
        self.assertEqual([c["met"] for c in task["checks"]], [True, False])
        self.assertIn("work/resume.md", task["checks"][0]["proof"])
        self.assertIn("Engineer, Acme", task["checks"][0]["proof"])

    def test_suggest_add_confirm_and_undo(self):
        task = self.add()
        self.settle()
        self.edit("Intern, Beta", "Intern, Beta\nEngineer, Acme")
        self.settle()
        message = next(m for m in self.karma.state["messages"] if m.get("kind") == "suggestion")
        before = self.resume.read_text()
        self.karma.apply(message["suggestion"], "- Maintainer, Docling")
        self.assertIn("## Open source\n\n- Maintainer, Docling\n\n## Education", self.resume.read_text())
        self.settle()
        self.assertFalse(task["checks"][1]["met"])  # Karma wrote it, so it's not for Karma to say
        question = self.karma.state["messages"][-1]
        self.assertEqual((question["kind"], question["check"]), ("ask", task["checks"][1]["id"]))
        self.karma.answer(question["id"], True)
        self.assertTrue(all(c["met"] for c in task["checks"]))
        self.assertEqual(self.karma.state["messages"][-1]["kind"], "finished")
        self.karma.undo(message["suggestion"])
        self.assertEqual(self.resume.read_text(), before)
        self.assertFalse(task["checks"][1]["met"])
        self.assertNotIn(question, self.karma.state["messages"])

    def test_a_file_that_cannot_be_saved_says_so(self):
        task = self.add()
        self.karma.draft(task["id"], task["checks"][1]["id"])
        with mock.patch.object(engine.os, "replace", side_effect=PermissionError), self.assertRaisesRegex(engine.Problem, "couldn't save resume.md"):
            self.karma.apply(self.karma.state["messages"][-1]["suggestion"], "- Maintainer, Docling")
        self.assertEqual([p.name for p in self.work.iterdir()], ["resume.md"])

    def test_undo_leaves_later_edits_alone(self):
        self.add()
        task = self.karma.state["tasks"][0]
        self.karma.draft(task["id"], task["checks"][1]["id"])
        sid = self.karma.state["messages"][-1]["suggestion"]
        self.karma.apply(sid, "- Maintainer, Docling")
        self.resume.write_text(self.resume.read_text() + "More\n")
        with self.assertRaises(engine.Problem):
            self.karma.undo(sid)
        self.assertIn("More", self.resume.read_text())

    def test_a_doubted_check_is_asked_about_not_ticked(self):
        task = self.add(["Shows the Acme role"])
        self.settle()
        self.edit("Intern, Beta", "Engineer, Acme")
        check = task["checks"][0]
        self.assertTrue(check["met"])
        self.karma.flip(task["id"], check["id"])
        self.edit("Engineer, Acme", "Senior Engineer, Acme")
        self.assertFalse(check["met"])
        question = self.karma.state["messages"][-1]
        self.assertEqual(question["kind"], "ask")
        self.karma.answer(question["id"], True)
        self.assertTrue(check["met"])

    def test_commits_count(self):
        def git(*args):
            subprocess.run(["git", "-C", str(self.work), "-c", "user.name=a", "-c", "user.email=a@b.c", *args], check=True, capture_output=True)

        git("init")
        git("add", ".")
        git("commit", "-m", "start")
        task = self.add(["Login is committed"], target="*")
        self.settle()
        git("commit", "--allow-empty", "-m", "Fix login")
        self.settle()
        self.assertTrue(task["checks"][0]["met"])
        self.assertIn("Fix login", task["checks"][0]["proof"])

    def test_pause_and_switched_off_folders_send_nothing(self):
        self.add()
        self.settle()
        fake_sarvam.Fake.seen.clear()
        self.karma.state["paused"] = True
        self.edit("Intern, Beta", "Engineer, Acme")
        self.karma.state["paused"] = False
        self.karma.toggle_folder(str(self.work))
        self.settle()
        self.assertEqual(fake_sarvam.Fake.seen, [])

    def test_survives_a_restart(self):
        task = self.add()
        self.karma.store.save()
        again = engine.Karma(store.Store())
        self.addCleanup(again.store.db.close)
        self.resume.write_text(RESUME.replace("Intern, Beta", "Engineer, Acme"))
        for _ in range(4):
            again.look()
        self.assertTrue(again.task(task["id"])["checks"][0]["met"])

    def test_chat_is_not_a_task(self):
        self.karma.plan("how is the weather")
        self.assertFalse(self.karma.state["tasks"])
        self.assertNotEqual(self.karma.state["messages"][-1].get("kind"), "draft")

    def test_delete_and_restore_keep_working(self):
        task = self.add()
        self.settle()
        self.karma.delete(task["id"])
        self.karma.restore()
        self.edit("Intern, Beta", "Engineer, Acme")
        self.assertTrue(self.karma.task(task["id"])["checks"][0]["met"])


    def test_a_second_task_keeps_the_first_card(self):
        for text in ("update my resume", "finish my readme"):
            planning(text)
            self.karma.hear(text)
            self.wait_until_idle()
        drafts = [m for m in self.karma.state["messages"] if m.get("kind") == "draft"]
        self.assertEqual(len(drafts), 2)
        for draft in drafts:
            self.karma.confirm(draft["id"], draft["name"], draft["checks"], "*")
        self.assertEqual(len(self.karma.state["tasks"]), 2)

    def test_tasks_that_sound_like_questions_are_still_tasks(self):
        tasks = ["Write the proof for theorem 2", "Add a privacy policy to the site", "Finish the list of references", "Update the tasks page",
                 "Write what I see in the lab report", "Send my list of papers to Ravi", "Show the proof of lemma 3 in the notes",
                 "List the tasks for the sprint", "Write down what is left to pack", "Create a folder for the photos",
                 "Help Ravi with his essay", "Help me finish my README", "Write the help page", "Write up what this app can do", "Add an about page"]
        questions = {"what's on my list?": "list", "What\u2019s on my list": "list", "my tasks": "list", "show me my to-do list": "list", "what's left?": "list",
                     "what is next": "list", "what have you sent?": "sent", "What do you see?": "sent", "privacy": "sent", "why did you tick that?": "proof",
                     "Why?": "proof", "show me the proof": "proof", "add a folder": "places", "where do you look?": "places",
                     **dict.fromkeys(["what can you do ?", "What can you do?", "Hey Karma, what can you do for me?", "what do you do", "help", "can you help me?", "how does this work?",
                                      "who are you", "What is Karma?", "what\u2019s this", "how do I use this?", "tell me what you can do", "what can I ask you?"], "help")}
        self.assertEqual({t: engine.question(t) for t in tasks}, dict.fromkeys(tasks))
        self.assertEqual({q: engine.question(q) for q in questions}, questions)
        planning(tasks[0])
        self.karma.hear(tasks[0])
        self.wait_until_idle()
        self.assertEqual(self.karma.state["messages"][-2]["kind"], "draft")  # the card, then what it says about it


class Adding(Base):
    """What's typed where only tasks go."""

    def draft(self):
        return next((m for m in self.karma.state["messages"] if m.get("kind") == "draft"), None)

    def test_it_makes_a_plan_without_the_chat_model(self):
        fake_sarvam.Fake.chats.clear()
        self.karma.add("  Update my resume by tomorrow ")
        self.wait_until_idle()
        self.assertEqual(self.draft()["checks"], ["Shows the Acme role", "Mentions the Docling work"])
        self.assertTrue(self.draft()["due"])
        self.assertEqual(fake_sarvam.Fake.chats, [])
        self.assertEqual([m["text"] for m in self.karma.state["messages"] if m["role"] == "user"], ["Update my resume by tomorrow"])

    def test_it_never_turns_a_task_away(self):
        self.karma.add("Fix the weather station")  # the model says this is no task
        self.wait_until_idle()
        self.assertEqual((self.draft()["name"], self.draft()["checks"]), ("Fix the weather station", [""]))

    def test_nothing_typed_is_no_task(self):
        with self.assertRaises(engine.Problem):
            self.karma.add("   ")


class WaitingPlans(Base):
    def test_a_plan_needs_an_answer_until_it_has_one(self):
        self.karma.plan("update my resume")
        plan = self.karma.state["messages"][-1]
        self.karma.say("Anything else?")
        self.assertEqual([m["id"] for m in self.karma.view()["needs"]], [plan["id"]])
        self.karma.ahead.brief(asked=True)
        self.assertIn("One thing needs your answer.", self.karma.state["messages"][-1]["text"])
        self.karma.confirm(plan["id"], plan["name"], plan["checks"], "*")
        self.assertEqual(self.karma.view()["needs"], [])

    def closing(self, text, *replies):
        fake_sarvam.Fake.replies[:] = [[("plan_task", {"request": text})], *replies]
        self.karma.hear(text)
        self.wait_until_idle()
        return next(m for m in self.karma.state["messages"] if m.get("kind") == "draft")

    def texts(self):
        return [m["text"] for m in self.karma.state["messages"]]

    def test_the_question_about_a_plan_goes_once_it_is_settled(self):
        for settle in ("confirm", "drop", "replan"):
            with self.subTest(settle):
                asked = f"I'll look for the Acme role. Is that right, {settle}?"
                plan = self.closing("update my resume", asked)
                self.assertIn(asked, self.texts())
                {"confirm": lambda: self.karma.confirm(plan["id"], plan["name"], plan["checks"], "*"), "drop": lambda: self.karma.drop(plan["id"]), "replan": lambda: self.karma.replan(plan["id"], "Another name")}[settle]()
                self.assertNotIn(asked, self.texts())
                self.karma.state["messages"] = [m for m in self.karma.state["messages"] if m.get("kind") != "draft"]

    def test_an_answer_that_says_more_stays(self):
        for said in ("It's on the screen. Paris is the capital of France.", "Here is a lot more about it. " * 12 + "Is that right?"):
            with self.subTest(said[:20]):
                plan = self.closing("update my resume", said)
                self.karma.confirm(plan["id"], plan["name"], plan["checks"], "*")
                self.assertIn(said, self.texts())


class ChangingATask(Base):
    def test_a_new_name_replaces_what_was_typed(self):
        task = self.add()
        self.assertEqual(task["asked"], "update my resume")
        self.karma.edit_task(task["id"], task["checks"], name=" Polish my CV ")
        self.assertEqual((task["name"], "asked" in task), ("Polish my CV", False))
        self.karma.edit_task(task["id"], task["checks"])
        self.assertEqual(task["name"], "Polish my CV")

    def test_it_can_look_somewhere_else_but_only_from_now_on(self):
        other = self.work / "cv.md"
        other.write_text("Engineer, Acme role\n")
        task = self.add(["Shows the Acme role"])
        self.settle()
        self.karma.edit_task(task["id"], task["checks"], target=str(other))
        self.settle()
        self.assertFalse(task["checks"][0]["met"])  # it was there already
        self.edit("Intern, Beta", "Engineer, Acme role\nIntern, Beta")
        self.assertFalse(task["checks"][0]["met"])  # the old place no longer counts
        other.write_text("Engineer, Acme role\nLead, Acme role\n")
        self.settle()
        self.assertTrue(task["checks"][0]["met"])
        self.assertIn("work/cv.md", task["checks"][0]["proof"])

    def test_a_check_under_way_in_the_old_place_ticks_nothing(self):
        task, real = self.add(["Shows the Acme role"]), engine.judge.judge

        def slow(*args):
            self.karma.edit_task(task["id"], task["checks"], target="*")
            return real(*args)

        with mock.patch.object(engine.judge, "judge", side_effect=slow):
            self.edit("Intern, Beta", "Engineer, Acme role\nIntern, Beta")
        self.assertFalse(task["checks"][0]["met"])

    def test_the_places_start_with_the_one_it_has(self):
        task = self.add()
        self.assertEqual([p["label"] for p in self.karma.places_for(task["id"])], ["work/resume.md", "Anywhere I can look"])
        self.karma.edit_task(task["id"], task["checks"], target="*")
        self.assertEqual([p["label"] for p in self.karma.places_for(task["id"])], ["Anywhere I can look", "work/resume.md"])

    def test_it_cannot_look_outside_the_folders(self):
        task = self.add()
        for place in ("/etc/passwd", "@gmail", str(self.work.parent / "other.md")):
            with self.subTest(place), self.assertRaises(engine.Problem):
                self.karma.edit_task(task["id"], task["checks"], target=place)
        self.assertEqual(task["target"], str(self.resume))

    def test_what_an_app_gave_stays_with_that_app(self):
        task = self.add()
        task["checks"][0]["item"] = "moodle:1"
        self.assertEqual(len(self.karma.places_for(task["id"])), 1)
        with self.assertRaises(engine.Problem):
            self.karma.edit_task(task["id"], task["checks"], target="*")


class Help(Base):
    def kinds(self):
        return [m.get("kind") for m in self.karma.state["messages"] if m["role"] == "karma"]

    def test_it_says_what_it_can_do_without_asking_sarvam(self):
        before = len(fake_sarvam.Fake.seen)
        self.karma.hear("what can you do ?")
        self.wait_until_idle()
        self.assertEqual(self.kinds()[-1], "help")
        self.assertEqual(len(fake_sarvam.Fake.seen), before)

    def test_it_understands_the_question_in_other_words(self):
        fake_sarvam.Fake.replies[:] = [[("show", {"what": "help"})], "Upar dekho."]
        self.karma.hear("Tum kya kar sakte ho?")
        self.wait_until_idle()
        self.assertEqual(self.kinds()[-2:], ["help", None])
        self.assertEqual(self.karma.state["messages"][-1]["text"], "Upar dekho.")

    def test_it_can_be_asked_before_the_start(self):
        self.karma.state["started"] = False
        self.karma.hear("What can you do?")
        self.assertEqual(self.kinds()[-2], "help")
        self.assertIn("Pick where I may look", self.karma.state["messages"][-1]["text"])


class TypedChat(Base):
    def say(self, text, *replies):
        fake_sarvam.Fake.replies[:] = replies
        self.karma.hear(text)
        self.wait_until_idle()
        return self.karma.state["messages"][-1]["text"]

    def asked(self):
        return json.loads(json.dumps(fake_sarvam.Fake.chats[-1]))

    def test_it_answers_with_the_chat_and_the_list_in_front_of_it(self):
        self.add()
        self.assertEqual(self.say("well i dont wanna do it", "That's fine. Should I drop it?"), "That's fine. Should I drop it?")
        system, *talk = self.asked()["messages"]
        self.assertIn("Update my resume", system["content"])
        self.assertEqual(talk[-1], {"role": "user", "content": "well i dont wanna do it"})
        self.say("yes, drop it", "Okay.")
        talk = self.asked()["messages"][1:]
        self.assertIn("Should I drop it?", " ".join(m["content"] for m in talk if m["role"] == "assistant"))
        self.assertIn("yes, drop it", self.karma.store.sent()[0]["body"])

    def test_it_deletes_a_task_only_when_they_agree(self):
        task = self.add()
        self.say("maybe later", [("delete_task", {"task": task["id"]})], "Do you want it gone?")
        self.assertEqual(self.karma.state["tasks"], [task])
        self.say("delete it", [("delete_task", {"task": task["id"]})], "Gone.")
        self.assertEqual(self.karma.state["tasks"], [])
        self.assertIn("Deleted", self.asked()["messages"][-1]["content"])

    def test_the_voice_only_tools_stay_out(self):
        self.say("hello", "Hi.")
        names = {t["function"]["name"] for t in self.asked()["tools"]}
        self.assertIn("delete_task", names)
        self.assertFalse(names & {"change_voice", "mic_off", "end"})

    def test_a_refused_request_says_so(self):
        with mock.patch.object(self.karma.agent.model, "stream", side_effect=sarvam.SarvamError("Your Sarvam credits have run out.")):
            self.assertEqual(self.say("hello"), "Your Sarvam credits have run out.")
        self.assertTrue(self.karma.state["messages"][-1]["error"])


class Checks(Base):
    def test_a_commit_is_checked_only_when_it_was_asked_for(self):
        both = ["Cover letter is written", " Cover letter is committed "]
        self.assertEqual(engine.wanted("Write a cover letter", both), both[:1])
        self.assertEqual(engine.wanted("Write a cover letter and commit it", both), [c.strip() for c in both])
        self.assertEqual(engine.wanted("\u092c\u0917 \u0920\u0940\u0915 \u0915\u0930\u0915\u0947 \u0915\u092e\u093f\u091f \u0915\u0930\u0928\u093e \u0939\u0948", ["Fix is committed"]), ["Fix is committed"])
        self.assertEqual(engine.wanted("Fix the bug", ["Fix is committed", ""]), ["Fix is committed"])  # better than none
        self.assertEqual(engine.wanted("Write my push-up plan", ["Push-up plan is written"]), ["Push-up plan is written"])

    def test_the_card_leaves_the_stray_one_out(self):
        plan = {"is_task": True, "about_karma": False, "name": "Update my resume", "checks": ["Resume is updated", "Commits the resume update"]}
        planning("Update my resume")
        with mock.patch.object(sarvam, "write_json", return_value=plan):
            self.karma.hear("Update my resume")
            self.wait_until_idle()
        self.assertEqual(self.karma.state["messages"][-2]["checks"], ["Resume is updated"])


class NotNewWork(Base):
    """Things that change on disk without any work being done."""

    DONE = "# Asha\n\n## Experience\nEngineer, Acme\nBuilt search\n"

    def anywhere(self):
        task = self.add(["Shows the Acme role"], target="*")
        self.settle()
        return task

    def test_a_folder_switched_on_later(self):
        other = self.work.parent / "other"
        other.mkdir()
        (other / "old.md").write_text(self.DONE)
        subprocess.run(["git", "-C", str(other), "init", "-q"], check=True)
        subprocess.run(["git", "-C", str(other), "-c", "user.name=a", "-c", "user.email=a@b.c", "commit", "-q", "--allow-empty", "-m", "Add Acme role"], check=True)
        for switch_on in ("add", "toggle"):
            with self.subTest(switch_on):
                self.karma.set_folders([str(self.work)])
                if switch_on == "toggle":
                    self.karma.set_folders([str(self.work), str(other)])
                    self.karma.toggle_folder(str(other))
                task = self.anywhere()
                fake_sarvam.Fake.seen.clear()
                if switch_on == "add":
                    self.karma.set_folders([str(self.work), str(other)])
                else:
                    self.karma.toggle_folder(str(other))
                self.settle()
                self.assertFalse(task["checks"][0]["met"])
                self.assertEqual(fake_sarvam.Fake.seen, [])
                (other / "new.md").write_text("Senior role, Acme\n")
                self.settle()
                self.assertTrue(task["checks"][0]["met"])
                (other / "new.md").unlink()

    def test_work_waiting_in_a_folder_survives_adding_its_parent(self):
        inner = self.work / "inner"
        inner.mkdir()
        self.karma.set_folders([str(inner)])
        task = self.anywhere()
        (inner / "new.md").write_text(self.DONE)
        self.karma.set_folders([str(inner), str(self.work)])
        self.settle()
        self.assertTrue(task["checks"][0]["met"])

    def test_a_renamed_or_copied_file(self):
        old = self.work / "cv.md"
        old.write_text(self.DONE)
        task = self.anywhere()
        (self.work / "cv-copy.md").write_text(self.DONE)
        self.settle()
        old.rename(self.work / "cv-2026.md")
        self.settle()
        self.assertFalse(task["checks"][0]["met"])
        sent = "".join(body for path, body in fake_sarvam.Fake.seen if path == "/v2/systemone")
        self.assertIn("Renamed from work/cv.md", sent)
        self.assertNotIn("Engineer, Acme", sent)

    def test_new_work_in_a_copy_counts(self):
        task = self.anywhere()
        (self.work / "resume-new.md").write_text(self.resume.read_text().replace("Intern, Beta", "Intern, Beta\nEngineer, Acme"))
        self.settle()
        self.assertTrue(task["checks"][0]["met"])
        self.assertIn("1 new line in work/resume-new.md", task["checks"][0]["proof"])

    def test_a_gap_left_to_fill(self):
        task = self.add(["Shows the Acme role"])
        self.settle()
        fake_sarvam.Fake.lines = [{"text": "Engineer, Acme, [YOUR DATES]", "after": "## Experience"}]
        self.karma.draft(task["id"], task["checks"][0]["id"])
        self.karma.apply(self.karma.state["messages"][-1]["suggestion"], "Engineer, Acme, [YOUR DATES]")
        self.assertIn("Fill in [YOUR DATES]", self.karma.state["messages"][-1]["text"])
        self.settle()
        self.assertFalse(task["checks"][0]["met"])
        self.edit("[YOUR DATES]", "2026")
        self.assertTrue(task["checks"][0]["met"])


class Repositories(Base):
    def git(self, folder, *args, when=None):
        dates = {"GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when} if when else {}
        subprocess.run(["git", "-C", str(folder), "-c", "user.name=a", "-c", "user.email=a@b.c", *args], check=True, capture_output=True, env={**os.environ, **dates})

    def repo(self, folder, **when):
        folder.mkdir(parents=True)
        self.git(folder, "init", "-b", "main")
        self.git(folder, "commit", "--allow-empty", "-m", "Start", **when)
        return folder

    def login(self):
        task = self.add(["Login is committed"], target="*")
        self.settle()
        return task

    def test_commits_count_at_any_depth(self):
        repos = [self.repo(self.work / path) for path in ("app", "clients/north/site")]
        for repo in repos:
            with self.subTest(repo.name):
                task = self.login()
                self.git(repo, "commit", "--allow-empty", "-m", "Fix login")
                self.settle()
                self.assertTrue(task["checks"][0]["met"])
                self.assertIn("Fix login", task["checks"][0]["proof"])

    def test_commits_in_a_worktree_count(self):
        main_repo = self.repo(self.work.parent / "outside")
        self.git(main_repo, "worktree", "add", "-b", "side", str(self.work / "tree"))
        task = self.login()
        self.git(self.work / "tree", "commit", "--allow-empty", "-m", "Fix login")
        self.settle()
        self.assertTrue(task["checks"][0]["met"])

    def test_old_commits_that_arrive_later_do_not_count(self):
        past = {"when": "2020-01-01T00:00:00+0000"}
        upstream = self.repo(self.work.parent / "upstream", **past)
        self.git(upstream, "commit", "--allow-empty", "-m", "Fix login", **past)
        app = self.repo(self.work / "app", **past)
        self.git(app, "switch", "-c", "old-work")
        self.git(app, "commit", "--allow-empty", "-m", "Fix login", **past)
        self.git(app, "switch", "main")
        task = self.login()
        self.git(self.work, "clone", str(upstream), "cloned")
        self.git(app, "switch", "old-work")
        self.settle()
        self.assertFalse(task["checks"][0]["met"])
        self.git(self.work / "cloned", "commit", "--allow-empty", "-m", "Fix login")
        self.settle()
        self.assertTrue(task["checks"][0]["met"])

    def test_git_only_runs_when_something_moved(self):
        app = self.repo(self.work / "app")
        self.login()
        with mock.patch.object(files, "_git", wraps=files._git) as git:
            self.settle()
            self.assertEqual(git.call_count, 0)
            self.git(app, "commit", "--allow-empty", "-m", "Other")
            self.karma.look()
            self.assertEqual(git.call_count, 1)

    def test_works_without_git(self):
        self.repo(self.work / "app")
        with mock.patch.object(files.subprocess, "run", side_effect=FileNotFoundError):
            files._heads.clear()
            task = self.add(["Shows the Acme role"], target="*")
            self.settle()
            self.edit("Intern, Beta", "Engineer, Acme")
        self.assertTrue(task["checks"][0]["met"])


class BigFolders(Base):
    DONE = "# Asha\n\n## Experience\nEngineer, Acme\n"

    def setUp(self):
        super().setUp()
        limit = mock.patch.object(files, "MAX_FILES", 4)
        limit.start()
        self.addCleanup(limit.stop)
        self.deep = self.work / "a" / "b"
        self.deep.mkdir(parents=True)
        for name in ("1.txt", "2.txt", "3.txt"):
            (self.work / "a" / name).write_text(name)
        (self.deep / "old.md").write_text(self.DONE)
        os.utime(self.deep / "old.md", (1e9, 1e9))

    def test_the_nearest_files_are_followed_and_the_user_is_told_once(self):
        seen = files.walk(self.work)
        self.assertTrue(seen.full)
        self.assertEqual([Path(p).name for p in seen.files], ["resume.md", "1.txt", "2.txt", "3.txt"])
        self.add(["Shows the Acme role"], target="*")
        self.settle()
        told = [m["text"] for m in self.karma.state["messages"] if "more than 4 files" in m["text"]]
        self.assertEqual(len(told), 1)
        self.assertIn("~/work holds", told[0])
        self.assertTrue(self.karma.view()["folders"][0]["full"])

    def test_old_files_that_come_into_view_are_not_new_work(self):
        for how in ("room is made", "deeper folder added"):
            with self.subTest(how):
                task = self.add(["Shows the Acme role"], target="*")
                self.settle()
                if how == "room is made":
                    (self.work / "a" / "1.txt").unlink()
                else:
                    (self.work / "a" / "1.txt").write_text("back")
                    self.karma.set_folders([str(self.work), str(self.deep)])
                self.settle()
                self.assertFalse(task["checks"][0]["met"])
        (self.deep / "new.md").write_text("Senior role, Acme\n")
        self.settle()
        self.assertTrue(task["checks"][0]["met"])

    def test_a_slow_disk_is_looked_at_less_often(self):
        self.add(["Shows the Acme role"], target="*")
        self.karma.look()
        self.assertEqual(self.karma.rest, engine.TICK_EVERY)
        slow = files.walk
        with mock.patch.object(files, "walk", side_effect=lambda *a, **k: (time.sleep(0.2), slow(*a, **k))[1]):
            self.karma.look()
        self.assertGreater(self.karma.rest, (0.2 - 0.016) / engine.MAX_LOAD * 0.99)  # before Python 3.13, the clock on Windows moves in steps of 16 ms
        self.assertLessEqual(self.karma.rest, engine.MAX_REST)


class Memory(Base):
    def test_a_text_is_kept_once_and_dropped_with_its_last_task(self):
        def count():
            return self.karma.store.db.execute("select count(*) from texts").fetchone()[0]

        first, second = self.add(target="*"), self.add(target="*")
        self.assertEqual(count(), 1)
        with mock.patch.object(files, "read_text", side_effect=AssertionError("read again")):
            self.add(target="*")
        for task in (first, second, self.karma.state["tasks"][-1]):
            self.assertEqual(count(), 1)
            self.karma.store.forget(task["id"])
        self.assertEqual(count(), 0)

    def test_tasks_from_the_first_version_carry_on(self):
        folder = self.work.parent / "older"
        folder.mkdir()
        info = os.stat(self.resume)
        task = {"id": "7", "name": "Update my resume", "target": str(self.resume), "created": time.time(), "judged": "", "heads": {}, "changed_at": 0,
                "checks": [{"id": "8", "text": "Shows the Acme role", "met": False, "proof": "", "by": ""}]}
        state = {**store.EMPTY, "folders": [{"path": str(self.work), "on": True}], "started": True, "tasks": [task], "next": 9}
        db = sqlite3.connect(folder / "karma.db")
        db.execute("create table state (id integer primary key, body text)")
        db.execute("create table snapshots (task text, path text, mtime integer, size integer, body text, primary key (task, path))")
        db.execute("insert into state values (1, ?)", (json.dumps(state),))
        db.execute("insert into snapshots values ('7', ?, ?, ?, ?)", (str(self.resume), info.st_mtime_ns, info.st_size, RESUME))
        db.commit()
        db.close()
        self.karma = engine.Karma(store.Store(folder))
        self.addCleanup(self.karma.store.db.close)
        self.settle()
        self.assertFalse(self.karma.task("7")["checks"][0]["met"])
        self.edit("Intern, Beta", "Intern, Beta\nEngineer, Acme")
        self.assertIn("1 new line in work/resume.md", self.karma.task("7")["checks"][0]["proof"])


class OwnDrafts(Base):
    def add_draft(self, text="- Maintainer, Docling", checks=("Mentions the Docling work", "Mentions Kaggle")):
        task = self.add(checks)
        self.settle()
        self.karma.draft(task["id"], task["checks"][0]["id"])
        sid = self.karma.state["messages"][-1]["suggestion"]
        self.karma.apply(sid, text)
        self.settle()
        return task, sid

    def test_its_own_words_are_no_proof_until_someone_says_so(self):
        task, _ = self.add_draft()
        other = self.add(["Mentions the maintainer"])
        self.edit("Intern, Beta", "Intern, Beta Labs")
        self.assertFalse(task["checks"][0]["met"] or other["checks"][0]["met"])
        self.assertNotIn("Docling", "".join(self.shown_to_prism()))
        self.karma.answer(next(m for m in self.karma.state["messages"] if m.get("kind") == "ask")["id"], True)
        self.edit("Intern, Beta Labs", "Intern, Beta Labs, Goa")
        self.assertIn("Docling", self.shown_to_prism()[-1])

    def test_only_blank_lines_are_not_worth_asking_about(self):
        self.add_draft()
        self.edit("## Education", "\n\n## Education")
        self.assertEqual(self.shown_to_prism(), [])

    def test_windows_line_endings_are_its_own_words_too(self):
        self.resume.write_bytes(RESUME.replace("\n", "\r\n").encode())
        self.add_draft("- Maintainer, Docling")
        self.assertEqual(self.shown_to_prism(), [])

    def test_words_you_changed_before_adding_are_yours(self):
        task, _ = self.add_draft("- Maintainer of Docling since 2024")
        self.assertEqual((task["checks"][0]["met"], task["checks"][0]["by"]), (True, "karma"))

    def test_words_you_changed_in_the_file_are_yours(self):
        task, _ = self.add_draft()
        self.assertFalse(task["checks"][0]["met"])
        self.edit("- Maintainer, Docling\n", "- Maintainer, Docling, since 2025\n")
        self.assertEqual((task["checks"][0]["met"], task["checks"][0]["by"]), (True, "karma"))


class Questions(Base):
    def asked(self):
        return [m for m in self.karma.state["messages"] if m.get("kind") == "ask"]

    def unsure(self):
        task = self.add(["Unsure about Acme"])
        self.settle()
        self.edit("Intern, Beta", "Intern, Acme")
        self.assertEqual(len(self.asked()), 1)
        return task["checks"][0]

    def test_one_that_waits_is_not_asked_again(self):
        check = self.unsure()
        with mock.patch.object(engine, "ASK_AGAIN", 0.0):
            self.edit("Acme", "Acme Ltd")
        self.assertEqual(len(self.asked()), 1)
        self.assertFalse(check["met"])

    def test_after_not_yet_it_waits_for_a_better_reason(self):
        check = self.unsure()
        self.karma.answer(self.asked()[0]["id"], False)
        with mock.patch.object(engine, "ASK_AGAIN", 0.0):
            self.edit("Acme", "Acme Ltd")
            self.assertEqual(len(self.asked()), 1)  # no surer than before
            check["refused"]["probability"] = 0.5
            self.edit("Acme Ltd", "Acme Limited")
            self.assertEqual(len(self.asked()), 2)
        self.karma.answer(self.asked()[1]["id"], False)
        check["refused"]["probability"] = 0.5
        self.edit("Acme Limited", "Acme")
        self.assertEqual(len(self.asked()), 2)  # surer, but it was only just asked

    def test_no_about_a_check_that_has_gone_is_fine(self):
        self.unsure()
        task = self.karma.state["tasks"][0]
        self.karma.edit_task(task["id"], [{"text": "Something else"}])
        self.karma.answer(self.asked()[0]["id"], False)
        self.assertEqual(self.asked()[0]["answer"], "Not yet")

    def test_a_tick_answers_the_question(self):
        check = self.unsure()
        self.edit("Intern, Acme", "Unsure about Acme")
        self.assertTrue(check["met"])
        self.assertTrue(self.asked()[0]["answer"])

    def test_a_doubt_takes_it_one_step_down(self):
        for doubts, action in (((), "tick"), (("left",), "ask"), (("agree",), "ask"), (("touched",), "tick"), (("apart",), "tick"), (("touched", "apart"), "ask")):
            with self.subTest(doubts):
                fake_sarvam.Fake.doubts = doubts
                self.assertEqual(judge.judge("Add Acme", "+Engineer, Acme", ["Shows Acme"])[0]["action"], action)
        self.assertEqual(judge.action_for(0.6, doubt=True), "watch")


class Evidence(Base):
    def shown(self, task):
        return self.karma.evidence(task)[0]

    def test_work_is_not_lost_among_newer_files(self):
        task = self.add(["Mentions the Docling work"], target="*")
        self.resume.write_text(RESUME.replace("## Open source\n", "## Open source\n- Docling fixes\n"))
        for i in range(30):
            (self.work / f"day{i}.md").write_text(f"# Day {i}\n" + "- looked at the gauge again\n" * 200)
        shown = self.shown(task)
        self.assertIn("+- Docling fixes", shown)
        self.assertIn("day29.md", shown)
        self.assertLess(len(shown), engine.MAX_EVIDENCE + 1000)
        self.settle()
        self.assertTrue(task["checks"][0]["met"])

    def test_the_file_as_it_is_now_comes_along(self):
        task = self.add(["Mentions the Docling work"])
        self.resume.write_text(RESUME.replace("ABC College", "ABC College, 2024"))
        self.assertIn("Intern, Beta", self.shown(task).split(judge.NOW)[1])

    def test_a_long_file_keeps_what_matters(self):
        filler = "".join(f"line {i}\n" for i in range(3000))
        self.resume.write_text(f"{RESUME}{filler}Docling, from before\n{filler}## The end\nlast\n")
        task = self.add(["Mentions the Docling work"])
        self.resume.write_text(self.resume.read_text().replace("last", "changed at last"))
        now = self.shown(task).split(judge.NOW)[1]
        for kept in ("Docling, from before", "## Open source", "## The end", "changed at last", "[...]"):
            self.assertIn(kept, now)
        self.assertNotIn("line 1500\n", now)
        self.assertLess(len(now), judge.MAX_FILE + 200)

    def test_their_own_words_go_along_unless_they_renamed_the_task(self):
        self.assertEqual(self.add()["asked"], "update my resume")
        self.karma.plan("update my resume")
        draft = self.karma.state["messages"][-1]
        self.karma.confirm(draft["id"], "Something else", ["Shows Acme"], "*")
        self.assertNotIn("asked", self.karma.state["tasks"][-1])

    def test_the_proof_quotes_the_right_line(self):
        task = self.add(["Education is written", "Beta is removed"])
        self.resume.write_text(RESUME.replace("Intern, Beta\n", "Chief of tides\n").replace("ABC College", "Kochi, with honours"))
        _, changes = self.karma.evidence(task)
        self.assertIn("Kochi, with honours", self.karma.proof(task["checks"][0], changes))
        self.resume.write_text(RESUME.replace("Intern, Beta\n", ""))
        _, changes = self.karma.evidence(task)
        self.assertIn("1 line taken out of work/resume.md", self.karma.proof(task["checks"][1], changes))


class Notifications(Base):
    def told(self):
        return [call.args for call in self.notes.call_args_list]

    def test_ticks_and_finishes_are_told_with_proof(self):
        self.add()
        self.settle()
        self.edit("Intern, Beta", "Intern, Beta\nEngineer, Acme")
        self.assertEqual([title for title, _ in self.told()], ["Ticked: Shows the Acme role"])
        self.assertIn('1 check left in "Update my resume"', self.told()[0][1])
        self.assertIn("Engineer, Acme", self.told()[0][1])
        self.edit("## Open source", "## Open source\nDocling work")
        self.assertEqual(self.told()[-1][0], "Finished: Update my resume")
        self.assertEqual(len(self.told()), 2)

    def test_a_question_is_told_but_the_answer_is_not(self):
        task = self.add(["Shows the Acme role"])
        self.karma.flip(task["id"], task["checks"][0]["id"])
        self.karma.flip(task["id"], task["checks"][0]["id"])
        self.settle()
        self.edit("Intern, Beta", "Engineer, Acme")
        self.assertEqual([title for title, _ in self.told()], ['Is "Shows the Acme role" done?'])
        self.karma.answer(self.karma.state["messages"][-1]["id"], True)
        self.assertEqual(self.karma.state["messages"][-1]["kind"], "finished")
        self.assertEqual(len(self.told()), 1)

    def test_they_can_be_switched_off(self):
        self.karma.state["notify"] = False
        self.add()
        self.settle()
        self.edit("Intern, Beta", "Engineer, Acme")
        self.assertEqual(self.told(), [])


class OneAtATime(Base):
    CHECKS = ("Shows the Acme role", "Mentions the Docling work", "Mentions Kaggle", "Mentions Zebra")

    def open(self):
        return [s for s in self.karma.view()["suggestions"].values() if s["status"] == "open"]

    def start(self):
        task = self.add(self.CHECKS)
        self.settle()
        self.edit("Intern, Beta", "Intern, Beta\nEngineer, Acme")
        for _ in range(3):
            self.settle()
        return task

    def test_one_save_brings_one_suggestion_across_all_tasks(self):
        other = self.add(self.CHECKS)
        self.start()
        self.assertTrue(other["checks"][0]["met"])
        self.assertEqual(len(self.open()), 1)

    def test_it_is_shown_and_saved_at_once(self):
        self.start()
        again = store.Store()
        self.addCleanup(again.db.close)
        self.assertEqual(list(again.state["suggestions"]), list(self.karma.state["suggestions"]))
        self.assertEqual(again.state["messages"][-1]["kind"], "suggestion")

    def test_the_next_comes_once_the_first_is_dealt_with(self):
        task = self.start()
        first = next(iter(self.karma.state["suggestions"]))
        fake_sarvam.Fake.line = {"text": "- Kaggle, silver", "after": "## Open source"}
        self.addCleanup(setattr, fake_sarvam.Fake, "line", {"text": "- Maintainer, Docling", "after": "## Open source"})
        self.karma.apply(first, "- Docling, [YOUR ROLE]")
        for _ in range(3):
            self.settle()
        self.assertEqual(self.open(), [])  # the gap in the first is still being filled in
        self.edit("[YOUR ROLE]", "maintainer")
        for _ in range(3):
            self.settle()
        self.assertTrue(task["checks"][1]["met"])
        self.assertEqual([s["text"] for s in self.open()], ["- Kaggle, silver"])

    def test_one_that_is_ignored_does_not_block_for_ever(self):
        self.start()
        with mock.patch.object(engine, "SUGGEST_GAP", 0.0):
            fake_sarvam.Fake.lines = [{"text": "- Kaggle, silver", "after": ""}]
            self.karma.look()
        self.assertEqual(len(self.open()), 2)

    def test_doing_it_yourself_closes_the_suggestion(self):
        self.start()
        self.edit("## Open source", "## Open source\nDocling fixes")
        first = next(iter(self.karma.view()["suggestions"].values()))
        self.assertEqual(first["status"], "settled")

    def test_asking_again_replaces_the_draft(self):
        task = self.start()
        fake_sarvam.Fake.lines = [{"text": "- Docling, parser fixes", "after": ""}]
        self.karma.draft(task["id"], task["checks"][1]["id"])
        self.assertEqual([s["text"] for s in self.open()], ["- Docling, parser fixes"])
        self.assertEqual(sum(m.get("kind") == "suggestion" for m in self.karma.state["messages"]), 1)

    def test_a_failed_offer_is_tried_again(self):
        task = self.add()
        self.settle()
        with mock.patch.object(self.karma, "draft", side_effect=sarvam.SarvamError("busy")), self.assertRaises(sarvam.SarvamError):
            self.edit("Intern, Beta", "Intern, Beta\nEngineer, Acme")
            for _ in range(3):
                self.settle()
        self.assertFalse(task["checks"][1]["offered"])
        self.settle()
        self.assertEqual(len(self.open()), 1)


class AnySystem(unittest.TestCase):
    TRICKY = ('-e "quit" $(whoami); `id` <b>', "it's \"50% <done>\" & $env:PATH \u0928\u092e\u0938\u094d\u0924\u0947")

    def test_each_system_gets_the_words_as_data(self):
        title, body = self.TRICKY
        with mock.patch.object(notify, "tool", return_value="tool"):
            for system in ("linux", "darwin", "win32"):
                with self.subTest(system), mock.patch.object(notify.sys, "platform", system):
                    words, extra, script = notify.command(title, body)
                    if system == "win32":
                        self.assertEqual(extra, {"KARMA_TITLE": title, "KARMA_BODY": body})
                        self.assertEqual(words[-1], notify.WINDOWS)
                    elif system == "darwin":
                        self.assertEqual((words[1:], script), (["-", title, body], notify.APPLE))
                    else:
                        self.assertEqual(words[-3:-1], ["--", title])
                        self.assertIn("&lt;done&gt;", words[-1])

    def test_no_tool_or_a_failing_one_is_not_a_crash(self):
        with mock.patch.object(notify, "tool", return_value=None):
            self.assertFalse(notify.deliver("a", "b"))
        with mock.patch.object(notify, "tool", return_value="tool"):
            for trouble in (OSError, subprocess.TimeoutExpired("tool", 1)):
                with mock.patch.object(notify.subprocess, "run", side_effect=trouble):
                    self.assertFalse(notify.deliver("a", "b"))

    def test_long_words_are_cut(self):
        self.assertEqual(notify.tidy("a\0b\n c", 10), "a b c")
        self.assertEqual(notify.tidy("abcdef", 4), "abc\u2026")

    @unittest.skipUnless(os.environ.get("KARMA_TRY_NOTIFICATION") and notify.able(), "shows a real notification")
    def test_a_real_notification(self):
        for title, body in (("Karma's tests", "A plain notification"), self.TRICKY):
            with self.subTest(title):
                if not notify.deliver(title, body):
                    words, extra, script = notify.command(title, body)
                    again = subprocess.run(words, env={**os.environ, **extra}, input=script, capture_output=True, timeout=30)
                    self.fail(f"{again.returncode}: {again.stderr.decode(errors='replace')}")

    def test_a_browser_is_found_where_each_system_keeps_it(self):
        with tempfile.TemporaryDirectory() as temp:
            for system, place in {"macos": "Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "windows": "Google/Chrome/Application/chrome.exe"}.items():
                browser = Path(temp, system, place)
                browser.parent.mkdir(parents=True)
                browser.touch()
                there = str(Path(temp, system))
                with self.subTest(system), mock.patch.object(shutil, "which", return_value=None), \
                        mock.patch.dict(os.environ, {"HOME": there, "USERPROFILE": there, "LOCALAPPDATA": there}):
                    self.assertIn(str(browser), main.app_browsers())

    def test_no_such_browser_or_a_broken_one_falls_back_to_the_default(self):
        for found, start in (([], None), (["broken"], OSError)):
            with mock.patch.object(main, "app_browsers", return_value=found), mock.patch.object(main.subprocess, "Popen", side_effect=start), \
                    mock.patch.object(main.webbrowser, "open") as default:
                main.open_window("http://localhost:1/")
                default.assert_called_once()

    def test_windows_line_endings_are_kept(self):
        self.assertEqual(engine.Karma.insert("# A\r\none\r\n\r\n# B\r\n", "# A", "new"), "# A\r\none\r\nnew\r\n\r\n# B\r\n")

    def test_a_key_file_saved_by_notepad_is_read(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.dict(os.environ):
            os.environ.pop("SARVAM_API_KEY", None)
            Path(temp, ".env").write_bytes(b"\xef\xbb\xbfSARVAM_API_KEY=abc\r\n")
            sarvam.load_env(Path(temp, ".env"))
            self.assertEqual(os.environ["SARVAM_API_KEY"], "abc")


class Drafts(Base):
    def draft(self, *answers):
        task = self.add()
        self.edit("Intern, Beta", "Intern, Beta\nEngineer, Acme")
        fake_sarvam.Fake.seen.clear()
        fake_sarvam.Fake.lines = [{"text": text, "after": "## Open source"} for text in answers]
        self.karma.draft(task["id"], task["checks"][1]["id"])
        return self.karma.state["suggestions"][self.karma.state["messages"][-1]["suggestion"]]["text"]

    def test_repeats_and_echoes_are_thrown_away(self):
        for bad in ("Engineer, Acme", "- engineer, acme", "## Open source", "Mentions the Docling work", engine.LINE_PROMPT[:60], ""):
            with self.subTest(bad):
                self.assertEqual(self.draft(bad, "- Docling fixes"), "- Docling fixes")
                self.assertEqual(len(fake_sarvam.Fake.seen), 2)

    def test_gives_up_when_nothing_is_new(self):
        with self.assertRaises(engine.Problem):
            self.draft(*["Engineer, Acme"] * engine.DRAFT_TRIES)

    def test_invented_links_and_loose_gaps_become_marked_gaps(self):
        self.assertEqual(self.draft("- [Docling](https://example.com/x), [ROLE]"), "- [Docling]([YOUR LINK]), [YOUR ROLE]")

    def test_only_headings_and_changes_are_sent(self):
        self.draft("- Docling fixes")
        sent = fake_sarvam.Fake.seen[0][1]
        for shown in ("Engineer, Acme", "## Education"):
            self.assertIn(shown, sent)
        for hidden in ("Intern, Beta", "ABC College"):
            self.assertNotIn(hidden, sent)


class Privacy(Base):
    def test_secrets_are_skipped_and_redacted(self):
        for name in (".env", "aws.key", "hf_token.txt", "my-passwords.md"):
            (self.work / name).write_text("SECRETVALUE")
        self.assertEqual([Path(p).name for p in files.walk(self.work).files], ["resume.md"])
        self.add()
        self.settle()
        self.edit("Intern, Beta", "Engineer, Acme\npassword: hunter2\nhf_abcdefghijklmnopqrst")
        sent = "".join(body for _, body in fake_sarvam.Fake.seen)
        self.assertIn("Engineer, Acme", sent)
        for secret in ("hunter2", "hf_abcdefghij", "SECRETVALUE"):
            self.assertNotIn(secret, sent)

    def test_links_out_of_the_folder_are_ignored(self):
        outside = Path(self.temp.name) / "outside.md"
        outside.write_text("private")
        (self.work / "link.md").symlink_to(outside)
        self.assertNotIn(str(self.work / "link.md"), files.walk(self.work).files)

    def test_only_files_that_change_are_sent(self):
        (self.work / "diary.md").write_text("Dear diary\n")
        self.resume.write_text(RESUME + "api_key = abc123\n")
        self.add(target="*")
        self.settle()
        self.edit("Intern, Beta", "Engineer, Acme")
        sent = "".join(body for path, body in fake_sarvam.Fake.seen if path == "/v2/systemone")
        self.assertIn("ABC College", sent)
        for kept in ("Dear diary", "abc123"):
            self.assertNotIn(kept, sent)

    def test_everything_sent_is_logged(self):
        self.add()
        self.settle()
        self.edit("Intern, Beta", "Engineer, Acme")
        self.assertEqual(len(fake_sarvam.Fake.seen), len(self.karma.store.sent()))
        logged = [sent["body"] for sent in self.karma.store.sent() if sent["model"] == "Prism"]
        self.assertIn(self.shown_to_prism()[-1], logged[0])

    def test_home_and_hidden_folders_are_refused(self):
        (Path.home() / ".ssh" / "deep").mkdir(parents=True)
        for path in (Path.home(), Path.home().parent, Path(Path.home().anchor), Path.home() / ".ssh", Path.home() / ".ssh" / "deep"):
            with self.subTest(path), self.assertRaisesRegex(engine.Problem, "inside your home"):
                self.karma.set_folders([str(path)])

    def test_a_home_behind_a_link_is_still_home(self):
        link = self.work.parent / "elsewhere"
        link.symlink_to(self.work, target_is_directory=True)
        with mock.patch.dict(os.environ, HOME=str(link), USERPROFILE=str(link)):
            self.assertTrue(files.off_limits(str(self.work)))
            self.assertEqual(files.nice(self.resume), "~/resume.md")

    def test_items_hidden_by_a_flag_are_skipped(self):
        for name, info in {
            "windows": SimpleNamespace(st_file_attributes=stat.FILE_ATTRIBUTE_HIDDEN),
            "macos": SimpleNamespace(st_flags=stat.UF_HIDDEN),
            "junction": SimpleNamespace(st_file_attributes=0, st_reparse_tag=files.JUNCTION),
        }.items():
            with self.subTest(name):
                self.assertTrue(files.is_marked(info))
        self.assertFalse(files.is_marked(os.stat(self.resume)))
        app_data = self.work / "AppData"
        app_data.mkdir()
        (app_data / "private.md").write_text("x")
        inode = os.stat(app_data).st_ino
        with mock.patch.object(files, "is_marked", lambda info: stat.S_ISDIR(info.st_mode) and info.st_ino in (inode, 0)):
            self.assertEqual(list(files.walk(self.work).files), [str(self.resume)])
            self.assertEqual(files.subfolders(self.work), [])


class Doors(Base):
    def setUp(self):
        super().setUp()
        self.access = server.Access()
        self.web = server.make_server(self.karma, self.access, port=0)
        self.web.server_close()
        import socket
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.web = server.make_server(self.karma, self.access, port=self.port)
        threading.Thread(target=self.web.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(self.web.server_close)
        self.addCleanup(self.web.shutdown)

    def ask(self, method, path, body=None, **headers):
        link = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        link.request(method, path, json.dumps(body) if body is not None else None, {"Host": f"localhost:{self.port}", "Content-Type": "application/json", **headers})
        reply = link.getresponse()
        return reply.status, reply.read(), reply.headers

    def test_only_paired_devices_get_in(self):
        cookie = {"Cookie": f"karma={self.access.secret}"}
        self.assertEqual(self.ask("GET", "/api/state")[0], 401)
        self.assertEqual(self.ask("POST", "/api/do", {"action": "pause"})[0], 401)
        self.assertEqual(self.ask("GET", "/api/state", **cookie)[0], 200)
        self.assertEqual(self.ask("GET", "/api/state", **{**cookie, "Host": "evil.example"})[0], 403)
        self.assertEqual(self.ask("POST", "/api/do", {"action": "pause"}, **cookie, Origin="https://evil.example")[0], 403)
        self.assertFalse(self.karma.state["paused"])
        self.assertEqual(self.ask("POST", "/api/do", {"action": "pause"}, **cookie)[0], 200)
        self.assertTrue(self.karma.state["paused"])

    def test_a_refused_key_is_asked_for_again(self):
        cookie = {"Cookie": f"karma={self.access.secret}"}
        fake_sarvam.Fake.refuse = True
        with self.assertRaises(sarvam.SarvamError):
            self.karma.plan("update my resume")
        view = self.karma.view()
        self.assertEqual((view["key"], view["rejected"]), (False, True))
        status, body, _ = self.ask("POST", "/api/do", {"action": "key", "key": "a-wrong-key-789"}, **cookie)
        self.assertEqual(status, 400)
        self.assertIn("didn't accept that key", json.loads(body)["error"])
        self.assertEqual(os.environ["SARVAM_API_KEY"], "test-key-123")  # a wrong one is never kept
        self.assertFalse((store.home() / ".env").exists())
        fake_sarvam.Fake.refuse = False
        self.assertEqual(self.ask("POST", "/api/do", {"action": "key", "key": "another-key-456"}, **cookie)[0], 200)
        self.assertTrue(self.karma.view()["key"])
        self.karma.plan("update my resume")
        self.assertEqual(self.karma.state["messages"][-1]["kind"], "draft")

    def test_a_key_is_saved_when_sarvam_cant_be_reached(self):
        with mock.patch.object(sarvam, "BASE", "http://127.0.0.1:9"):
            self.assertFalse(sarvam.refuses("another-key-456"))

    def test_folders_can_be_shown_and_added_later(self):
        cookie = {"Cookie": f"karma={self.access.secret}"}
        other = self.work.parent / "other"
        other.mkdir()
        for _ in range(2):
            self.assertEqual(self.ask("POST", "/api/do", {"action": "say", "text": "Where do you look?"}, **cookie)[0], 200)
        self.assertEqual(sum(m.get("kind") == "places" for m in self.karma.state["messages"]), 1)
        self.assertEqual(self.ask("POST", "/api/do", {"action": "folders", "paths": [str(self.work), str(other)]}, **cookie)[0], 200)
        self.assertEqual(self.karma.roots(), [str(self.work), str(other)])

    def test_a_task_is_added_changed_and_taken_back_from_the_screen(self):
        cookie = {"Cookie": f"karma={self.access.secret}"}

        def do(action, **more):
            return self.ask("POST", "/api/do", {"action": action, **more}, **cookie)[0]

        self.assertEqual(do("add", text="update my resume"), 200)
        self.wait_until_idle()
        plan = self.karma.view()["needs"][0]
        self.assertEqual(do("confirm", message=plan["id"], name=plan["name"], checks=plan["checks"], target=str(self.resume)), 200)
        task = self.karma.state["tasks"][0]
        self.assertEqual(self.ask("GET", "/api/places")[0], 401)
        self.assertEqual(self.ask("GET", "/api/places?task=none", **cookie)[0], 400)
        status, places, _ = self.ask("GET", f"/api/places?task={task['id']}", **cookie)
        self.assertEqual((status, [p["path"] for p in json.loads(places)]), (200, [str(self.resume), "*"]))
        checks = [{"id": c["id"], "text": c["text"]} for c in task["checks"]]
        self.assertEqual(do("edit", task=task["id"], checks=checks, name="Polish my CV", target="/etc/passwd"), 400)
        self.assertEqual((task["name"], task["target"]), ("Update my resume", str(self.resume)))  # all of it or nothing
        self.assertEqual(do("edit", task=task["id"], checks=checks, name="Polish my CV", target="*"), 200)
        self.assertEqual((task["name"], task["target"]), ("Polish my CV", "*"))
        self.assertIsNone(self.karma.view()["removed"])
        self.assertEqual(do("delete", task=task["id"]), 200)
        self.assertEqual(self.karma.view()["removed"], {"id": task["id"], "name": "Polish my CV", "done": False})
        self.assertEqual(do("restore"), 200)
        self.assertIsNone(self.karma.view()["removed"])

    def test_pairing_links_work_once(self):
        code = self.access.new_code()
        status, _, headers = self.ask("GET", f"/pair?code={code}")
        self.assertEqual(status, 200)
        self.assertIn("HttpOnly", headers["Set-Cookie"])
        self.assertEqual(self.ask("GET", f"/pair?code={code}")[0], 403)

    def test_static_files_stay_inside_the_web_folder(self):
        self.assertEqual(self.ask("GET", "/")[0], 200)
        for path in ("/../engine.py", "/%2e%2e/engine.py", "/../../README.md"):
            self.assertEqual(self.ask("GET", path)[0], 404)

    def test_the_screen_never_sees_file_backups(self):
        task = self.add()
        self.karma.draft(task["id"], task["checks"][1]["id"])
        self.karma.apply(self.karma.state["messages"][-1]["suggestion"], "x")
        self.assertNotIn('"before"', json.dumps(self.karma.view()))


class Pieces(unittest.TestCase):
    def test_insert_goes_under_its_heading(self):
        self.assertEqual(engine.Karma.insert("# A\none\n\n# B\ntwo\n", "# A", "new"), "# A\none\nnew\n\n# B\ntwo\n")
        self.assertEqual(engine.Karma.insert("# A\none\n", "", "new"), "# A\none\n\nnew\n")
        self.assertEqual(engine.Karma.insert("# A\none\n", "# A", "new"), "# A\none\nnew\n")
        self.assertEqual(engine.Karma.insert("# A\n```\n# note\nrun\n```\n\n# B\n", "# A", "new"), "# A\n```\n# note\nrun\n```\nnew\n\n# B\n")
        self.assertEqual(engine.Karma.insert("one\n\\end{document}\n", "", "new"), "one\n\nnew\n\\end{document}\n")

    def test_lists_read_naturally(self):
        self.assertEqual([engine.listed(x) for x in (["a"], ["a", "b"], ["a", "b", "c"])], ["a", "a and b", "a, b and c"])

    def test_actions_follow_the_thresholds(self):
        self.assertEqual([judge.action_for(p) for p in (0.95, 0.9, 0.7, 0.2)], ["tick", "tick", "ask", "watch"])


if __name__ == "__main__":
    unittest.main()
