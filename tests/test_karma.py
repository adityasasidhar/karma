import http.client
import json
import os
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path

from karma import engine, files, judge, sarvam, server, store
from tests import fake_sarvam

RESUME = "# Asha\n\n## Experience\nIntern, Beta\n\n## Open source\n\n## Education\nABC College\n"


class Base(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(os.path.realpath(self.temp.name))
        self.work = root / "work"
        self.work.mkdir()
        self.resume = self.work / "resume.md"
        self.resume.write_text(RESUME)
        os.environ.update(KARMA_HOME=str(root / "data"), SARVAM_API_KEY="test-key-123")
        self.fake, sarvam.BASE = fake_sarvam.start()
        self.addCleanup(self.fake.server_close)
        self.addCleanup(self.fake.shutdown)
        fake_sarvam.Fake.seen.clear()
        fake_sarvam.Fake.lines, fake_sarvam.Fake.refuse, sarvam.rejected = [], False, False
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

    def edit(self, old, new):
        self.resume.write_text(self.resume.read_text().replace(old, new))
        self.settle()


class Flow(Base):
    def test_finds_the_right_file(self):
        self.karma.plan("update my resume")
        self.assertEqual(self.karma.state["messages"][-1]["options"][0]["label"], "work/resume.md")

    def test_real_work_ticks_and_a_typo_does_not(self):
        task = self.add()
        self.settle()
        self.edit("ABC College", "ABC  College")
        self.assertEqual([c["met"] for c in task["checks"]], [False, False])
        self.edit("Intern, Beta", "Intern, Beta\nEngineer, Acme")
        self.assertEqual([c["met"] for c in task["checks"]], [True, False])
        self.assertIn("work/resume.md", task["checks"][0]["proof"])
        self.assertIn("Engineer, Acme", task["checks"][0]["proof"])

    def test_suggest_add_tick_and_undo(self):
        task = self.add()
        self.settle()
        self.edit("Intern, Beta", "Intern, Beta\nEngineer, Acme")
        self.settle()
        message = next(m for m in self.karma.state["messages"] if m.get("kind") == "suggestion")
        before = self.resume.read_text()
        self.karma.apply(message["suggestion"], "- Maintainer, Docling")
        self.assertIn("## Open source\n\n- Maintainer, Docling\n\n## Education", self.resume.read_text())
        self.settle()
        self.assertTrue(all(c["met"] for c in task["checks"]))
        self.assertEqual(self.karma.state["messages"][-1]["kind"], "finished")
        self.karma.undo(message["suggestion"])
        self.assertEqual(self.resume.read_text(), before)
        self.assertFalse(task["checks"][1]["met"])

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
                 "List the tasks for the sprint", "Write down what is left to pack", "Create a folder for the photos"]
        questions = {"what's on my list?": "list", "What\u2019s on my list": "list", "my tasks": "list", "show me my to-do list": "list", "what's left?": "list",
                     "what is next": "list", "what have you sent?": "sent", "What do you see?": "sent", "privacy": "sent", "why did you tick that?": "proof",
                     "Why?": "proof", "show me the proof": "proof", "add a folder": "places", "where do you look?": "places"}
        self.assertEqual({t: engine.question(t) for t in tasks}, dict.fromkeys(tasks))
        self.assertEqual({q: engine.question(q) for q in questions}, questions)
        self.karma.hear(tasks[0])
        self.wait_until_idle()
        self.assertEqual(self.karma.state["messages"][-1]["kind"], "draft")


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
        task = self.anywhere()
        self.resume.write_text(self.DONE)
        self.karma.set_folders([str(self.work), str(self.work.parent)])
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
        self.assertEqual([Path(p).name for p in files.scan(self.work)], ["resume.md"])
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
        self.assertNotIn(str(self.work / "link.md"), files.scan(self.work))

    def test_only_changes_are_sent_not_the_whole_file(self):
        filler = "\n".join(f"line {i}" for i in range(200))
        self.resume.write_text(RESUME + filler)
        self.add()
        self.settle()
        self.edit("Intern, Beta", "Engineer, Acme")
        self.assertNotIn("line 150", "".join(body for path, body in fake_sarvam.Fake.seen if path == "/v2/systemone"))

    def test_everything_sent_is_logged(self):
        self.add()
        self.settle()
        self.edit("Intern, Beta", "Engineer, Acme")
        self.assertEqual(len(fake_sarvam.Fake.seen), len(self.karma.store.sent()))

    def test_home_and_hidden_folders_are_refused(self):
        for path in (str(Path.home()), "/", str(Path.home() / ".ssh")):
            with self.assertRaises(engine.Problem):
                self.karma.set_folders([path])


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
        fake_sarvam.Fake.refuse = False
        self.assertEqual(self.ask("POST", "/api/do", {"action": "key", "key": "another-key-456"}, **cookie)[0], 200)
        self.assertTrue(self.karma.view()["key"])
        self.karma.plan("update my resume")
        self.assertEqual(self.karma.state["messages"][-1]["kind"], "draft")

    def test_folders_can_be_shown_and_added_later(self):
        cookie = {"Cookie": f"karma={self.access.secret}"}
        other = self.work.parent / "other"
        other.mkdir()
        for _ in range(2):
            self.assertEqual(self.ask("POST", "/api/do", {"action": "places"}, **cookie)[0], 200)
        self.assertEqual(sum(m.get("kind") == "places" for m in self.karma.state["messages"]), 1)
        self.assertEqual(self.ask("POST", "/api/do", {"action": "folders", "paths": [str(self.work), str(other)]}, **cookie)[0], 200)
        self.assertEqual(self.karma.roots(), [str(self.work), str(other)])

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
