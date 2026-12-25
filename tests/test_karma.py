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
        engine.QUIET, engine.SUGGEST_AFTER = 0.0, 0.05
        self.karma = engine.Karma(store.Store())
        self.addCleanup(self.karma.store.db.close)
        self.karma.set_folders([str(self.work)])
        self.karma.begin()

    def settle(self):
        for _ in range(4):
            self.karma.look()
            time.sleep(0.02)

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
        threading.Thread(target=self.web.serve_forever, daemon=True).start()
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

    def test_actions_follow_the_thresholds(self):
        self.assertEqual([judge.action_for(p) for p in (0.95, 0.9, 0.7, 0.2)], ["tick", "tick", "ask", "watch"])


if __name__ == "__main__":
    unittest.main()
