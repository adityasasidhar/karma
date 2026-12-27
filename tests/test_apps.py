import http.client
import imaplib
import json
import os
import stat
import threading
import time
from types import SimpleNamespace
from unittest import mock

from karma import apps, engine, judge, live, server, store
from tests import fake_apps
from tests.fake_apps import Mail, Web, issue, pull, write
from tests.fake_sarvam import Fake
from tests.test_karma import Base

ADDRESS = {"address": "asha@gmail.com", "password": "abcd efgh ijkl mnop"}


class Connected(Base):
    def setUp(self):
        super().setUp()
        fake_apps.reset()
        Fake.place = "files"
        servers, self.site, port = fake_apps.start()
        for each in servers:
            self.addCleanup(each.server_close)
            self.addCleanup(each.shutdown)
        for patch in (mock.patch.object(apps, "GITHUB", f"{self.site}/graphql"), mock.patch.object(apps, "open_mailbox", lambda: imaplib.IMAP4("127.0.0.1", port, timeout=5))):
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(lambda: self.karma.apps.all["gmail"].close())

    def join(self, name, **given):
        given = given or {"gmail": ADDRESS, "github": {"token": Web.token}, "moodle": {"site": f"{self.site}/lms/login/index.php", "user": "asha", "password": "p&ss word"}}[name]
        self.karma.connect(name, given)

    def look(self, name):
        self.karma.apps.look(name)
        self.settle()

    def judged(self):
        return [json.loads(body)["state"]["diff"] for path, body in Fake.seen if path == "/v2/systemone"]

    def problem(self, words):
        return self.assertRaisesRegex(engine.Problem, words)


class SentMail(Connected):
    def test_an_email_ticks_a_task_with_proof(self):
        self.join("gmail")
        task = self.add(["Budget for Meera"], "@gmail")
        self.look("gmail")
        self.assertEqual(self.judged(), [])
        write("Meera Iyer <meera@example.com>", "Budget", "Hi Meera, here it is.\n\nOn Mon, 21 Dec 2026, Meera wrote:\n> private words", attach=["q1.pdf"])
        self.look("gmail")
        self.assertTrue(task["checks"][0]["met"])
        self.assertRegex(task["checks"][0]["proof"], r'^Gmail: sent an email to Meera Iyer <meera@example.com>, subject "Budget", with q1.pdf attached, \d')
        self.assertIn('It says: "Hi Meera, here it is."', self.judged()[0])
        self.assertNotIn("private words", self.judged()[0])
        self.assertNotIn("secret inside", self.judged()[0])

    def test_only_the_sent_folder_is_opened_and_only_to_read(self):
        self.join("gmail")
        self.add(["Budget for Meera"], "@gmail")
        write("meera@example.com", "Budget", "Here")
        self.look("gmail")
        self.look("gmail")
        self.assertEqual([c for c in Mail.commands if c.startswith(("EXAMINE", "SELECT"))], ['EXAMINE "[Gmail]/&CS0JRwkcCTAJPw-"'])
        self.assertEqual({c.split()[0] for c in Mail.commands} - {"CAPABILITY", "LOGIN", "LIST", "EXAMINE", "NOOP", "SEARCH", "FETCH"}, set())
        self.assertEqual(sum("BODY.PEEK" in c for c in Mail.commands), 1)  # each email is read once, and never marked as read

    def test_email_from_before_the_task_does_not_count(self):
        write("meera@example.com", "Budget", "Earlier", at=time.time() - 60)
        self.join("gmail")
        task = self.add(["Budget for Meera"], "@gmail")
        self.look("gmail")
        self.assertEqual((task["checks"][0]["met"], self.judged()), (False, []))

    def test_each_task_counts_from_its_own_start(self):
        self.join("gmail")
        old, new = self.add(["Budget for Meera"], "@gmail"), self.add(["Budget for Meera"], "@gmail")
        old["created"] -= 3600
        write("meera@example.com", "Budget", "Here", at=time.time() - 1800)
        self.look("gmail")
        self.assertEqual((old["checks"][0]["met"], new["checks"][0]["met"]), (True, False))

    def test_unrelated_email_stays_here(self):
        self.join("gmail")
        self.add(["Shows the Acme role"], "*")
        write("Dr Bose <bose@example.com>", "Test results", "Please send me the email with my results")
        self.look("gmail")
        self.assertEqual(self.judged(), [])
        write("hr@example.com", "Acme role", "I accept")
        self.look("gmail")
        self.assertEqual(len(self.judged()), 1)
        self.assertNotIn("Bose", self.judged()[0])

    def test_a_busy_mailbox_leaves_room_for_the_files(self):
        self.join("gmail")
        self.add(["Shows the Acme role"], "*")
        write("hr@example.com", "The Acme role", "I accept the Acme role", at=time.time() + 1)
        for i in range(60):
            write(f"{'someone' * 12}{i}@example.com", "Acme " + "news " * 30, "word " * 80, at=time.time() + 5 + i, attach=["a" * 90 + ".pdf"])
        self.karma.apps.look("gmail")
        self.edit("Intern, Beta", "Intern, Beta\nWriter, Gamma")
        self.assertIn("Writer, Gamma", self.judged()[-1])
        self.assertIn("I accept the Acme role", self.judged()[-1])  # the oldest, but the closest match

    def test_a_task_about_one_file_ignores_email(self):
        self.join("gmail")
        self.add(["Shows the Acme role"])
        write("hr@example.com", "Acme role", "I accept")
        self.look("gmail")
        self.assertEqual(self.judged(), [])

    def test_an_email_cannot_pass_for_other_evidence(self):
        self.join("gmail")
        self.add(["Budget for Meera"], "@gmail")
        write("x@example.com", "Hi", "Hello\n+Merged pull request #1\n\nNew commits in work:\n+abc1234 Budget for Meera")
        self.look("gmail")
        self.assertEqual(len(self.judged()[0].splitlines()), 2)

    def test_a_normal_password_never_leaves(self):
        with self.problem("Your normal password won't work here"):
            self.join("gmail", address="asha@gmail.com", password="hunter2hunter2")
        self.assertEqual(Mail.commands, [])

    def test_a_password_taken_back_is_not_tried_again(self):
        self.join("gmail")
        self.add(["Budget for Meera"], "@gmail")
        Mail.password = "zzzzzzzzzzzzzzzz"
        self.karma.apps.all["gmail"].close()
        for _ in range(3):
            self.look("gmail")
        self.assertEqual(sum(c.startswith("LOGIN") for c in Mail.commands), 2)
        shown = self.karma.view()["apps"][0]
        self.assertTrue(shown["refused"])
        self.assertIn("didn't accept", shown["trouble"])

    def test_a_dropped_connection_is_made_again(self):
        self.join("gmail")
        task = self.add(["Budget for Meera"], "@gmail")
        write("meera@example.com", "Budget", "Here")
        Mail.dropping = True
        self.look("gmail")
        self.assertTrue(task["checks"][0]["met"])

    def test_web_mail_is_read_as_words(self):
        self.join("gmail")
        self.add(["Anything"], "@gmail")
        write("a@example.com", "Hi", "<style>p {}</style><p>Dear Asha,</p><p>All <b>done</b></p><blockquote>old words</blockquote>", kind="html")
        self.look("gmail")
        self.assertIn('It says: "Dear Asha, All done"', self.judged()[0])


class Hub(Connected):
    def test_a_merged_pull_request_ticks(self):
        self.join("github")
        task = self.add(["Parser rewrite"], "@github")
        Web.github = {"prs": [pull(12, "Parser rewrite", time.time() - 900, time.time() + 2, "SUCCESS")]}
        self.look("github")
        self.assertRegex(task["checks"][0]["proof"], r'^GitHub: merged pull request #12 "Parser rewrite" in asha/orbit, \d')
        self.assertNotIn("Opened", self.judged()[0])  # that was before the task

    def test_a_task_sent_to_an_app_later_counts_only_what_comes_after(self):
        self.join("github")
        task = self.add(["Parser rewrite"], str(self.resume))
        task["created"] -= 3600
        for place in ("@github", "*"):
            with self.subTest(place):
                Web.github = {"prs": [pull(12, "Parser rewrite", time.time() - 900, time.time() - 600, "SUCCESS")]}
                self.look("github")
                self.karma.edit_task(task["id"], task["checks"], target=place)
                self.look("github")
                self.assertFalse(task["checks"][0]["met"])  # merged before Karma was told to look there
        Web.github = {"prs": [pull(13, "Parser rewrite", time.time() + 1, time.time() + 2, "SUCCESS")]}
        self.look("github")
        self.assertTrue(task["checks"][0]["met"])

    def test_reviews_pushes_and_test_results_count(self):
        self.join("github")
        self.add(["Nothing like it"], "*")
        now = time.time() + 2
        repo = {"nameWithOwner": "asha/orbit", "pushedAt": fake_apps.stamp(now), "defaultBranchRef": {"name": "main", "target": {"history": {"nodes": [
            {"messageHeadline": "Fix tides", "author": {"user": {"login": "asha"}}}, {"messageHeadline": "Not mine", "author": {"user": None}}]}}}}
        Web.github = {"reviews": [{"occurredAt": fake_apps.stamp(now), "pullRequest": pull(3, "Add maps")}], "repositories": [repo], "prs": [pull(4, "Tides", now, 0, "SUCCESS", draft=True)]}
        self.look("github")
        for words in ('+Reviewed pull request #3 "Add maps"', '+Pushed to asha/orbit, branch main: "Fix tides"', '+Opened draft pull request #4', '+All tests and checks passed on pull request #4'):
            self.assertIn(words, self.judged()[0])
        self.assertNotIn("Not mine", self.judged()[0])

    def test_something_waiting_is_ticked_by_the_app_itself(self):
        Web.github = {"assigned": [issue(5, "Fix the tides")], "asked": [pull(6, "Add maps")]}
        self.join("github")
        self.assertEqual([m["kind"] for m in self.karma.state["messages"][-1:]], ["due"])
        due = self.karma.view()["due"]
        self.assertEqual([(d["name"], d["where"], d["added"]) for d in due], [("Fix the tides", "Issue #5 in asha/orbit", False), ("Review Add maps", "Pull request #6 in asha/orbit", False)])
        self.karma.track(due[0]["item"])
        task = self.karma.state["tasks"][-1]
        with self.problem("already on your list"):
            self.karma.track(due[0]["item"])
        self.assertTrue(self.karma.view()["due"][0]["added"])
        Web.github = {"issues": [issue(5, "Fix the tides", closed=time.time() + 2)]}
        self.look("github")
        self.assertTrue(task["checks"][0]["met"])
        self.assertIn('closed issue #5 "Fix the tides"', task["checks"][0]["proof"])
        self.assertEqual(self.judged(), [])  # no credits used
        self.assertEqual(self.karma.state["messages"][-1]["kind"], "finished")

    def test_the_apps_own_word_is_heard_however_much_else_was_done(self):
        Web.github = {"assigned": [issue(5, "Fix the tides")]}
        self.join("github")
        self.karma.track(self.karma.view()["due"][0]["item"])
        now = time.time()
        with mock.patch.object(engine.time, "time", lambda: now + 100):
            Web.github = {"issues": [issue(5, "Fix the tides", closed=now + 2)], "prs": [pull(n, "Other", now + 3 + n, now + 4 + n, "SUCCESS") for n in range(20)]}
            self.look("github")
        self.assertTrue(self.karma.state["tasks"][-1]["checks"][0]["met"])

    def test_a_check_of_their_own_beside_the_apps_gets_its_own_answer(self):
        Web.github = {"assigned": [issue(5, "Fix the tides")]}
        self.join("github")
        task = self.karma.track(self.karma.view()["due"][0]["item"])
        task["checks"].append(self.karma.new_check("Parser rewrite"))
        Web.github["prs"] = [pull(12, "Parser rewrite", time.time() + 2)]
        self.look("github")
        self.assertEqual([c["met"] for c in task["checks"]], [False, True])

    def test_a_tick_the_user_took_back_is_asked_about(self):
        Web.github = {"assigned": [issue(5, "Fix the tides")]}
        self.join("github")
        self.karma.track(self.karma.view()["due"][0]["item"])
        task = self.karma.state["tasks"][-1]
        Web.github = {"issues": [issue(5, "Fix the tides", closed=time.time() + 2)]}
        self.look("github")
        self.karma.flip(task["id"], task["checks"][0]["id"])
        Web.github = {"issues": [issue(5, "Fix the tides", closed=time.time() + 9)]}
        self.look("github")
        self.assertFalse(task["checks"][0]["met"])
        self.assertEqual(self.karma.state["messages"][-1]["kind"], "ask")

    def test_what_a_token_may_not_see_is_left_out(self):
        Web.errors = [{"message": "Resource not accessible by personal access token"}]
        Web.github = {"assigned": [None, issue(5, "Fix the tides")]}
        self.join("github")
        self.assertEqual(len(self.karma.view()["due"]), 1)

    def test_a_token_is_never_carried_to_another_address(self):
        Web.moved = f"{self.site}/elsewhere"
        with self.problem("has moved"):
            self.join("github")
        self.assertEqual([path for path, _, _ in Web.seen], ["/graphql"])

    def test_the_sign_in_of_gh_is_used_but_not_kept(self):
        with mock.patch.object(apps.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout=Web.token + "\n")):
            self.join("github", gh=True)
        self.assertNotIn(Web.token, self.karma.apps.file.read_text())
        with mock.patch.object(apps.subprocess, "run", return_value=SimpleNamespace(returncode=1, stdout="")), self.problem("isn't signed in"):
            self.join("github", gh=True)

    def test_out_of_reach_is_tried_less_and_less(self):
        self.join("github")
        self.add(["Parser rewrite"], "@github")
        Web.down = True
        waits = []
        for _ in range(6):
            self.karma.apps.look("github")
            waits.append(round((self.karma.apps.next["github"] - time.monotonic()) / 60))
        self.assertEqual(waits, [2, 4, 8, 15, 15, 15])
        self.assertIn("503", self.karma.view()["apps"][1]["trouble"])
        Web.down = False
        self.karma.apps.look("github")
        self.assertEqual(self.karma.view()["apps"][1]["trouble"], "")


class College(Connected):
    def setUp(self):
        super().setUp()
        now = time.time()
        Web.courses = [{"id": 1, "fullname": "Database Systems", "assignments": [
            {"id": 11, "name": "Lab 3", "duedate": int(now + 86400 * 5)}, {"id": 12, "name": "Lab 2", "duedate": int(now - 86400)}, {"id": 13, "name": "Lab 0", "duedate": int(now - 86400 * 90)},
            {"id": 14, "name": "Viva", "duedate": 0, "nosubmissions": 1}, {"id": 15, "name": "Essay", "duedate": 0}]}]
        Web.quizzes = [{"id": 21, "course": 1, "name": "Joins", "timeclose": int(now + 86400 * 2)}]
        Web.status = {12: ("submitted", now - 90000), 15: ("draft", now)}

    def test_what_is_due_comes_soonest_first(self):
        self.join("moodle")
        self.assertEqual([(d["name"], d["where"]) for d in self.karma.view()["due"]], [("Finish Joins", "Database Systems"), ("Submit Lab 3", "Database Systems"), ("Submit Essay", "Database Systems")])
        self.assertFalse(any("assignid=13" in body for _, body, _ in Web.seen))  # long over, so the college isn't asked about it

    def test_handing_it_in_ticks_it_and_a_draft_does_not(self):
        self.join("moodle")
        self.karma.track("moodle:assign:11")
        self.karma.track("moodle:quiz:21")
        lab, quiz = self.karma.state["tasks"]
        self.assertRegex(self.karma.view()["tasks"][0]["status"], r"^Due \w{3} \d")
        Web.status[11] = ("draft", time.time() + 2)
        self.look("moodle")
        self.assertFalse(lab["checks"][0]["met"])
        Web.status[11], Web.attempts[21] = ("submitted", time.time() + 2), time.time() + 2
        self.look("moodle")
        self.assertRegex(lab["checks"][0]["proof"], r'^Moodle: submitted the assignment "Lab 3" in Database Systems, \d')
        self.assertTrue(quiz["checks"][0]["met"])
        self.assertEqual(self.judged(), [])

    def test_a_task_in_your_own_words_works_too(self):
        self.join("moodle")
        task = self.add(["Database essay"], "@moodle")
        Web.status[15] = ("submitted", time.time() + 2)
        self.look("moodle")
        self.assertTrue(task["checks"][0]["met"])

    def test_the_password_is_not_kept(self):
        self.join("moodle")
        self.assertNotIn("p&ss", self.karma.apps.file.read_text())
        self.assertEqual(self.karma.state["apps"]["moodle"]["who"], "Asha Rao, ABC College")

    def test_moodles_own_reason_is_shown(self):
        with self.problem("Moodle said: Invalid login"):
            self.join("moodle", site=f"{self.site}/lms", user="asha", password="wrong")

    def test_an_expired_key_asks_to_connect_again(self):
        self.join("moodle")
        self.add(["Anything"], "@moodle")
        Web.key = "f" * 32
        self.look("moodle")
        self.assertTrue(self.karma.view()["apps"][2]["refused"])

    def test_addresses(self):
        for given, site in {"moodle.abc.edu": "https://moodle.abc.edu", "https://abc.edu/lms/my/courses.php": "https://abc.edu/lms", " https://abc.edu/lms/login/index.php?x=1 ": "https://abc.edu/lms",
                            "https://me:pw@abc.edu/": "https://abc.edu", "https://abc.edu:8443/moodle/": "https://abc.edu:8443/moodle"}.items():
            self.assertEqual(apps.site_of(given), site)
        for bad in ("http://moodle.abc.edu", "ftp://abc.edu", "moodle", "", "https://"):
            with self.assertRaises(apps.Trouble):
                apps.site_of(bad)


class Together(Connected):
    def test_nothing_changes_until_an_app_is_connected(self):
        self.assertEqual(engine.checks_request([]), (engine.CHECKS_PROMPT, engine.CHECKS_SCHEMA))
        self.assertIn(engine.ONLY_FILES, engine.CHECKS_PROMPT)
        self.assertIn(live.ONLY_FILES, live.STYLE)
        self.karma.plan("update my resume")
        self.assertEqual([o["path"] for o in self.karma.state["messages"][-1]["options"]], [str(self.resume), "*"])

    def test_the_plan_looks_in_the_right_app(self):
        self.join("gmail")
        self.join("github")
        for place, first in {"gmail": "Gmail", "anywhere": "Anywhere I can look", "files": "work/resume.md"}.items():
            Fake.place = place
            self.karma.plan("update my resume")
            options = [o["label"] for o in self.karma.state["messages"][-1]["options"]]
            self.assertEqual((options[0], sorted(options)), (first, ["Anywhere I can look", "GitHub", "Gmail", "work/resume.md"]))
        self.assertEqual(json.loads(Fake.seen[-1][1])["response_format"]["json_schema"]["schema"]["properties"]["place"]["enum"], ["files", "anywhere", "gmail", "github"])
        with self.problem("not allowed"):
            self.add(["Anything"], "@moodle")

    def test_what_they_typed_picks_the_email_and_goes_along(self):
        self.join("gmail")
        self.karma.plan("tell Meera about the monsoon figures")
        draft = self.karma.state["messages"][-1]
        self.karma.confirm(draft["id"], draft["name"], ["Shows it"], "*")
        write("meera@example.com", "Monsoon", "Here you go", at=time.time() + 1)
        write("dentist@example.com", "Appointment", "Friday works", at=time.time() + 1)
        self.look("gmail")
        sent = json.loads([body for path, body in Fake.seen if path == "/v2/systemone"][-1])["state"]
        self.assertEqual(sent["task"], "tell Meera about the monsoon figures")
        self.assertIn("Monsoon", sent["diff"])
        self.assertNotIn("dentist", sent["diff"])

    def test_a_key_in_the_task_is_neither_sent_nor_logged(self):
        self.join("gmail")
        task = self.add(["Budget for Meera"], "@gmail")
        task["asked"] = "send Meera the budget, password: hunter22"
        write("meera@example.com", "Budget", "Here", at=time.time() + 1)
        self.look("gmail")
        shown = next(row["body"] for row in self.karma.store.sent() if row["model"] == "Prism")
        self.assertIn("Asked for: send Meera the budget", shown)
        self.assertNotIn("hunter22", shown + "".join(str(body) for path, body in Fake.seen if path == "/v2/systemone"))

    def test_a_doubt_about_an_app_asks_and_a_later_tick_answers(self):
        self.join("gmail")
        task = self.add(["Budget for Meera"], "@gmail")
        Fake.doubts = ("agree",)
        write("meera@example.com", "Budget", "Here", at=time.time() + 1)
        self.look("gmail")
        self.assertFalse(task["checks"][0]["met"])
        question = self.karma.state["messages"][-1]
        self.assertEqual((question["kind"], question["text"]), ("ask", 'I saw something new in Gmail, but I\'m not sure. Is "Budget for Meera" done?'))
        Fake.doubts = ()
        write("meera@example.com", "Budget, final", "Here", at=time.time() + 2)
        self.look("gmail")
        self.assertTrue(task["checks"][0]["met"])
        self.assertEqual(question["answer"], "I've seen it since")

    def test_email_and_files_are_shown_together(self):
        self.join("gmail")
        self.add(["Shows the Acme role"], "*")
        write("hr@example.com", "The Acme role", "I accept", at=time.time() + 1)
        self.karma.apps.look("gmail")
        self.edit("Intern, Beta", "Intern, Beta\nEngineer, Acme")
        shown = self.judged()[-1]
        order = [shown.index(part) for part in ("New in Gmail:", "+Engineer, Acme", judge.NOW, "=== work/resume.md ===")]
        self.assertEqual(order, sorted(order))

    def test_switched_off_or_disconnected_means_not_looked_at(self):
        self.join("github")
        task = self.add(["Parser rewrite"], "@github")
        Web.github = {"prs": [pull(12, "Parser rewrite", time.time() + 2)]}
        self.karma.apps.toggle("github")
        self.assertEqual(self.karma.apps.on(), [])
        self.karma.apps.toggle("github")
        self.karma.apps.look("github")
        self.karma.apps.toggle("github")
        self.settle()
        self.assertFalse(task["checks"][0]["met"])
        self.karma.disconnect("github")
        self.assertEqual((self.karma.apps.file.read_text(), self.karma.state["apps"]), ("{}", {}))
        self.assertEqual(self.karma.view()["tasks"][0]["where"], "GitHub (not connected)")

    def test_keys_are_kept_private(self):
        for name in ("gmail", "github", "moodle"):
            self.join(name)
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(self.karma.apps.file.stat().st_mode), 0o600)
        self.karma.store.save()
        shown = json.dumps(self.karma.view()) + json.dumps(self.karma.state) + str(list(self.karma.store.db.iterdump()))
        for secret in ("abcdefghijklmnop", Web.token, Web.key, "p&ss"):
            self.assertNotIn(secret, shown)

    def test_it_carries_on_after_a_restart_without_asking_twice(self):
        self.join("github")
        self.add(["Something else"], "@github")
        Web.github = {"prs": [pull(12, "Parser rewrite", time.time() + 2)]}
        self.look("github")
        self.assertEqual(len(self.judged()), 1)
        self.karma.store.save()
        self.karma = engine.Karma(store.Store())
        self.addCleanup(self.karma.store.db.close)
        self.look("github")
        self.assertEqual((self.karma.apps.on(), len(self.judged())), (["github"], 1))

    def test_an_answer_in_an_unknown_shape_is_not_a_crash(self):
        self.join("moodle")
        Web.courses = [{"id": 1}]
        with mock.patch("builtins.print"):
            self.look("moodle")
        self.assertIn("couldn't read", self.karma.view()["apps"][2]["trouble"])

    def test_asking_about_apps(self):
        for text, app in {"connect gmail": "gmail", "Connect my Git Hub account": "github", "link moodle": "moodle", "Connect an app": "", "Plugins": "", "disconnect email": "gmail"}.items():
            self.karma.hear(text)
            last = self.karma.state["messages"][-1]
            self.assertEqual((last.get("kind"), last.get("app")), ("places", app), text)
        for text in ("Connect the login page to the API", "Add email sign-in to my app", "Finish the assignments page", "Link github in my README", "What's due next to the title in my draft"):
            self.assertIsNone(engine.question(text), text)

    def test_whats_due(self):
        self.karma.hear("What's due?")
        self.wait_until_idle()
        last = self.karma.state["messages"][-1]
        self.assertEqual((last["kind"], last["app"]), ("places", ""))  # the plugins, not the folders
        self.join("github")
        self.karma.hear("What's due this week?")
        self.wait_until_idle()
        self.assertEqual(self.karma.state["messages"][-1]["text"], "Nothing is waiting for you on GitHub.")
        Web.github = {"assigned": [issue(5, "Fix the tides")]}
        self.karma.hear("deadlines")
        self.wait_until_idle()
        self.assertEqual(self.karma.state["messages"][-1]["kind"], "due")

    def test_the_loop_only_looks_when_a_task_needs_it(self):
        self.join("github")
        before = len(Web.seen)
        self.karma.apps.next["github"] = 0.0
        self.addCleanup(self.karma.stop.set)
        real = self.karma.stop.wait
        with mock.patch.object(self.karma.stop, "wait", lambda seconds: real(0.01)):
            threading.Thread(target=self.karma.apps.follow, args=("github",), daemon=True).start()
            time.sleep(0.15)
            self.assertEqual(len(Web.seen), before)
            self.add(["Anything"], "@github")
            time.sleep(0.3)
            self.assertEqual(len(Web.seen), before + 1)  # and then not again for a minute
            self.karma.stop.set()
            time.sleep(0.05)

    def test_only_the_laptop_can_connect(self):
        access = server.Access()
        web = server.make_server(self.karma, access, port=0)
        port = web.server_port
        web.server_close()
        web = server.make_server(self.karma, access, port=port)
        threading.Thread(target=web.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(web.server_close)
        self.addCleanup(web.shutdown)

        def do(**body):
            link = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            link.request("POST", "/api/do", json.dumps(body), {"Content-Type": "application/json", "Cookie": f"karma={access.secret}", "Host": f"127.0.0.1:{port}"})
            reply = link.getresponse()
            answer = json.loads(reply.read())
            link.close()
            return reply.status, answer.get("error", "")

        with mock.patch.object(web.RequestHandlerClass, "is_local", lambda self: False):
            self.assertEqual(do(action="connect", app="gmail", given=ADDRESS), (400, "Do that on your laptop."))
        self.assertEqual(do(action="connect", app="gmail", given=ADDRESS), (200, ""))
        self.assertEqual(do(action="toggle_app", app="gmail"), (200, ""))
        self.assertEqual(self.karma.apps.on(), [])
        self.assertEqual(do(action="connect", app="nope", given={}), (400, "I can't connect to that."))
        self.assertEqual(do(action="track", item="x"), (400, "That one is no longer waiting for you."))


class Aloud(Connected):
    def setUp(self):
        super().setUp()
        Web.github = {"assigned": [issue(5, "Fix the tides")]}
        self.talk = live.Live(self.karma, SimpleNamespace(send=lambda message: None))

    def do(self, name, **given):
        return self.talk.act(live.Turn(asked="yes"), {"function": {"name": name, "arguments": json.dumps(given)}})

    def test_the_voice_knows_what_is_connected(self):
        self.assertIs(self.talk.tools(), live.TOOLS)
        self.assertEqual(self.talk.style(), live.STYLE)
        self.assertEqual(self.do("track_due", item="1"), "There is no such tool.")
        self.join("github")
        self.assertIn("what they do in the apps named below", self.talk.style())
        self.assertIn("- Fix the tides [D1], Issue #5 in asha/orbit", self.talk.facts())
        self.assertIn("track_due", [t["function"]["name"] for t in self.talk.tools()])

    def test_something_waiting_can_be_added_by_voice(self):
        self.join("github")
        self.talk.facts()
        self.assertIn("I'm watching for it", self.do("track_due", item="[D1]"))
        self.assertEqual(self.karma.state["tasks"][0]["name"], "Fix the tides")
        self.assertNotIn("[D1]", self.talk.facts())
        self.assertIn("That didn't work", self.do("track_due", item="D9"))
        self.assertIn("waiting for you", self.do("show", what="due"))


class Pieces(Connected):
    def test_only_the_users_own_words_are_kept(self):
        for rest in ("On Mon, 21 Dec 2026 at 10:00, Ravi <r@example.com> wrote:\nold", "> old", "---------- Forwarded message ---------\nold", "-- \nold"):
            self.assertEqual(apps.own_words(f"Yes, done.\n{rest}").strip(), "Yes, done.")

    def test_days(self):
        noon = time.mktime((*time.localtime()[:3], 12, 0, 0, 0, 0, -1))
        self.assertEqual([engine.day(noon + 86400 * n) for n in (-1, 0, 1)], ["yesterday", "today", "tomorrow"])
        self.assertRegex(engine.day(noon + 86400 * 9), r"^\w{3} [1-9]\d? \w{3}$")

    def test_the_real_mail_server_has_to_prove_who_it_is(self):
        import importlib.util
        fresh = importlib.util.module_from_spec(importlib.util.find_spec("karma.apps"))
        importlib.util.find_spec("karma.apps").loader.exec_module(fresh)
        with mock.patch.object(fresh.imaplib, "IMAP4_SSL") as opened:
            fresh.open_mailbox()
        context = opened.call_args.kwargs["ssl_context"]
        self.assertTrue(context.check_hostname and context.verify_mode)


del Base  # its tests run in test_karma
