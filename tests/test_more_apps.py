import json
import threading
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock
from urllib.parse import parse_qs, urlencode, urlsplit

from karma import apps, engine, google, study, work
from tests.fake_apps import stamp
from tests.fake_sarvam import Fake
from tests.test_karma import Base


class Stand(BaseHTTPRequestHandler):
    """Every new app at once: what each path answers is set by the test."""

    routes = {}  # path -> the answer, or a function of (query, body) that gives it
    seen = []  # (method, path, headers, body)

    def log_message(self, *args):
        pass

    def do_GET(self):
        self.serve("GET")

    def do_POST(self):
        self.serve("POST")

    def serve(self, method):
        url = urlsplit(self.path)
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
        self.seen.append((method, url.path, dict(self.headers), body))
        reply = self.routes.get(url.path, 404)
        if callable(reply):
            reply = reply({k: v[0] for k, v in parse_qs(url.query).items()}, body)
        if isinstance(reply, int):
            status, data = reply, b"{}"
        else:
            status, data = 200, reply.encode() if isinstance(reply, str) else json.dumps(reply).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def ics(*events):
    return "\r\n".join(["BEGIN:VCALENDAR", "X-WR-CALNAME:College", *events, "END:VCALENDAR", ""])


def event(uid, title, at, *more):
    return "\r\n".join(["BEGIN:VEVENT", f"UID:{uid}", f"SUMMARY:{title}", f"DTSTART:{datetime.fromtimestamp(at, timezone.utc):%Y%m%dT%H%M%SZ}",
                        *more, "BEGIN:VALARM", "SUMMARY:not this", "END:VALARM", "END:VEVENT"])


class More(Base):
    def setUp(self):
        super().setUp()
        Fake.place = "files"
        Stand.routes, Stand.seen = {}, []
        web = ThreadingHTTPServer(("127.0.0.1", 0), Stand)
        web.daemon_threads = True
        threading.Thread(target=web.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(web.server_close)
        self.addCleanup(web.shutdown)
        self.site = f"http://127.0.0.1:{web.server_port}"
        for module, name, path in ((study, "CODEFORCES", "/cf"), (study, "LEETCODE", "/leet"), (work, "TODOIST", "/todo"), (work, "NOTION", "/notion"),
                                   (work, "KAGGLE", "/kaggle"), (google, "TOKEN", "/token"), (google, "CLASSROOM", "/class"), (google, "DRIVE", "/drive")):
            patch = mock.patch.object(module, name, self.site + path)
            patch.start()
            self.addCleanup(patch.stop)

    def look(self, name):
        self.karma.apps.look(name)
        self.settle()
        self.assertEqual(self.karma.state["apps"][name]["trouble"], "")
        return self.karma.state["apps"][name]

    def codeforces(self, *solved):
        Stand.routes["/cf/user.info"] = {"status": "OK", "result": [{"handle": "Asha"}]}
        Stand.routes["/cf/user.status"] = {"status": "OK", "result": [
            {"creationTimeSeconds": int(at), "verdict": verdict, "problem": {"contestId": n, "index": "A", "name": f"Tides {n}"}} for n, verdict, at in solved]}

    def test_solved_problems_are_evidence_and_wrong_answers_are_not(self):
        self.codeforces()
        self.karma.connect("codeforces", {"handle": "asha"})
        task = self.add(["3 Codeforces problems solved"], "@codeforces")
        self.codeforces((1, "OK", time.time() + 1), (2, "WRONG_ANSWER", time.time() + 1), (3, "OK", time.time() - 90000))
        self.look("codeforces")
        said = json.dumps([body for path, body in Fake.seen if path == "/v2/systemone"])
        self.assertIn("Tides 1", said)
        self.assertNotIn("Tides 2", said)
        self.assertNotIn("Tides 3", said)
        self.assertEqual(self.karma.apps.due(), [])
        self.assertTrue(task["checks"])

    def test_leetcode(self):
        Stand.routes["/leet"] = lambda query, body: {"data": {"matchedUser": {"username": "asha"}}} if "matchedUser" in body else {
            "data": {"recentAcSubmissionList": [{"title": "Two Sum", "titleSlug": "two-sum", "timestamp": str(int(time.time()) + 60)}]}}
        self.karma.connect("leetcode", {"user": "asha"})
        self.assertEqual([e["text"] for e in self.look("leetcode")["events"]], ['Solved the LeetCode problem "Two Sum"'])

    def test_a_calendar_shows_what_is_coming_and_never_ticks(self):
        soon = time.time() + 86400
        Stand.routes["/cal.ics"] = ics(
            event("a", "Maths exam\\, unit 2", soon), event("old", "Gone", time.time() - 86400),
            event("weekly", "Lab", soon - 70 * 86400, "RRULE:FREQ=WEEKLY"), event("done", "Ended", soon - 70 * 86400, "RRULE:FREQ=DAILY;COUNT=3"),
            event("off", "Called off", soon, "STATUS:CANCELLED"))
        self.karma.connect("calendar", {"address": f"{self.site}/cal.ics"})
        self.assertEqual(self.karma.state["apps"]["calendar"]["who"], "College")
        due = self.karma.apps.due()
        self.assertEqual([d["name"] for d in due], ["Maths exam, unit 2", "Lab", "Lab"])
        self.assertEqual(engine.checks_request(["calendar"]), (engine.CHECKS_PROMPT, engine.CHECKS_SCHEMA))
        task = self.karma.track(due[0]["item"])
        self.assertEqual(task["target"], "*")
        self.edit("Intern, Beta", "Intern, Beta\nMaths exam unit 2 is done")
        self.assertTrue([1 for path, body in Fake.seen if path == "/v2/systemone"])  # judged from the work, not the calendar

    def test_canvas_ticks_what_is_handed_in(self):
        thing = {"id": 5, "name": "Essay", "due_at": stamp(time.time() + 86400), "submission_types": ["online_upload"], "submission": {"submitted_at": None}}
        Stand.routes |= {"/api/v1/users/self": {"name": "Asha"}, "/api/v1/courses": [{"id": 1, "name": "History"}], "/api/v1/courses/1/assignments": [thing]}
        self.karma.connect("canvas", {"site": f"{self.site}/courses/1", "token": "7~" + "a" * 40})
        task = self.karma.track(self.karma.apps.due()[0]["item"])
        thing["submission"] = {"submitted_at": stamp(time.time() + 2)}
        self.look("canvas")
        self.look_at_disk()
        self.assertTrue(task["checks"][0]["met"])
        self.assertIn("Canvas: submitted the assignment", task["checks"][0]["proof"])

    def look_at_disk(self):
        for _ in range(2):
            with mock.patch.object(engine, "QUIET", 0):
                self.karma.look()

    def test_gitlab(self):
        Stand.routes |= {
            "/api/v4/user": {"id": 9, "username": "asha"},
            "/api/v4/events": [{"id": 1, "created_at": stamp(time.time() + 60), "action_name": "closed", "target_type": "Issue", "project_id": 3, "target_iid": 4, "target_title": "Tides"},
                               {"id": 2, "created_at": stamp(time.time() + 60), "action_name": "pushed to", "push_data": {"ref": "main", "commit_title": "Fix"}}],
            "/api/v4/issues": [{"project_id": 3, "iid": 6, "title": "Moon", "references": {"full": "asha/orbit#6"}, "due_date": None}],
            "/api/v4/merge_requests": []}
        self.karma.connect("gitlab", {"token": "glpat-" + "a" * 20, "site": self.site})
        state = self.look("gitlab")
        self.assertEqual([(e["text"], e["item"]) for e in state["events"]], [('Closed issue #4 "Tides"', "gitlab:issue:3:4"), ('Pushed to branch main: "Fix"', "")])
        self.assertEqual([d["item"] for d in state["due"]], ["gitlab:issue:3:6"])

    def test_todoist(self):
        Stand.routes |= {"/todo/user": {"full_name": "Asha"},
                         "/todo/tasks/completed/by_completion_date": {"items": [{"id": "x", "content": "Buy a lab coat", "completed_at": stamp(time.time() + 60)}]},
                         "/todo/tasks": {"results": [{"id": "y", "content": "Pay fees", "due": {"date": str((datetime.now() + timedelta(1)).date())}}, {"id": "z", "content": "Some day", "due": None}]}}
        self.karma.connect("todoist", {"token": "a" * 40})
        state = self.look("todoist")
        self.assertEqual([e["item"] for e in state["events"]], ["todoist:x"])
        self.assertEqual([d["name"] for d in state["due"]], ["Pay fees"])

    def test_notion_counts_only_their_own_edits(self):
        def page(id, title, editor="me", status=None):
            properties = {"Name": {"type": "title", "title": [{"plain_text": title}]}}
            if status:
                properties["Status"] = {"type": "status", "status": {"name": status}}
            return {"id": id, "last_edited_time": stamp(time.time() + 60), "last_edited_by": {"id": editor}, "properties": properties}

        Stand.routes |= {"/notion/users/me": {"name": "Karma", "bot": {"owner": {"user": {"id": "me"}}, "workspace_name": "Study"}},
                         "/notion/search": {"results": [page("1", "Notes"), page("2", "Theirs", "ravi"), page("3", "Lab", status="Done")]},
                         "/notion/blocks/1/children": {"results": [{"type": "paragraph", "paragraph": {"rich_text": [{"plain_text": "Tides are high."}]}}]}}
        self.karma.connect("notion", {"token": "ntn_" + "a" * 40})
        events = self.look("notion")["events"]
        self.assertEqual(sorted((e["text"], e["more"]) for e in events), [('Edited the Notion page "Notes"', "Tides are high."), ('Ticked off "Lab" in Notion', "")])

    def test_kaggle(self):
        Stand.routes |= {"/kaggle/ListCompetitions": {"competitions": [{"ref": "https://www.kaggle.com/competitions/titanic", "title": "Titanic", "deadline": stamp(time.time() + 86400)}]},
                         "/kaggle/ListSubmissions": {"submissions": [{"ref": 7, "date": stamp(time.time() + 60), "publicScore": "0.8"}]}}
        self.karma.connect("kaggle", {"token": "KGAT_" + "a" * 32})
        state = self.look("kaggle")
        self.assertEqual([(e["text"], e["item"]) for e in state["events"]], [('Submitted to the Kaggle competition "Titanic", scoring 0.8', "kaggle:titanic")])
        self.assertEqual(Stand.seen[-1][3], '{"competitionName": "titanic"}')

    def sign_in(self, name, deny=False):
        def browser(url):
            asked = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
            Stand.scope = asked["scope"]
            back = {"state": asked["state"], **({"error": "access_denied"} if deny else {"code": "abc"})}

            def answer():
                try:
                    urllib.request.urlopen(f"{asked['redirect_uri']}/?state=someone-elses&code=evil", timeout=5)
                except OSError:
                    pass  # turned away
                urllib.request.urlopen(f"{asked['redirect_uri']}/?{urlencode(back)}", timeout=5).read()

            threading.Thread(target=answer, daemon=True).start()
            return True

        Stand.routes["/token"] = lambda query, body: {"access_token": "at", "expires_in": 3600, "refresh_token": "rt", "scope": Stand.scope}
        with mock.patch.object(google.webbrowser, "open", browser):
            self.karma.connect(name, {"client": "1-a.apps.googleusercontent.com", "secret": "s"})

    def test_drive_reads_what_they_edited(self):
        Stand.routes |= {"/drive/about": {"user": {"emailAddress": "asha@example.com"}},
                         "/drive/files": {"files": [{"id": "d", "name": "Report", "mimeType": "application/vnd.google-apps.document", "modifiedByMeTime": stamp(time.time() + 60)},
                                                    {"id": "e", "name": "Theirs", "mimeType": "application/pdf"}]},
                         "/drive/files/d/export": "The tides report."}
        self.sign_in("drive")
        self.assertEqual([(e["text"], e["more"]) for e in self.look("drive")["events"]], [('Edited the Google document "Report"', "The tides report.")])
        self.assertIn("code=abc", [s[3] for s in Stand.seen if s[1] == "/token"][0])

    def test_classroom(self):
        turned = {"courseWorkId": "w", "state": "CREATED"}
        Stand.routes |= {"/class/courses": {"courses": [{"id": "1", "name": "Maths"}]},
                         "/class/courses/1/courseWork": {"courseWork": [{"id": "w", "title": "Sheet 1"}]},
                         "/class/courses/1/courseWork/-/studentSubmissions": {"studentSubmissions": [turned]}}
        self.sign_in("classroom")
        self.assertEqual([d["name"] for d in self.karma.apps.due()], ["Turn in Sheet 1"])
        turned |= {"state": "TURNED_IN", "submissionHistory": [{"stateHistory": {"state": "TURNED_IN", "stateTimestamp": stamp(time.time() + 60)}}]}
        state = self.look("classroom")
        self.assertEqual(([e["item"] for e in state["events"]], state["due"]), (["classroom:1:w"], []))

    def test_saying_no_to_google_keeps_nothing(self):
        with self.assertRaisesRegex(engine.Problem, "didn't finish"):
            self.sign_in("drive", deny=True)
        self.assertEqual(self.karma.apps.keys, {})

    def test_every_app_can_be_drawn_and_named(self):
        shown = self.karma.view()["apps"]
        self.assertEqual(len(shown), 13)
        for app in shown:
            self.assertTrue(app["sees"])
            self.assertIn(app["kind"], ("Study", "Coding practice", "Code", "Planning", "Writing and email"))
            self.assertEqual(app["form"] is None, app["id"] in ("gmail", "github", "moodle"), app["id"])
        for name in (a["id"] for a in shown):
            self.assertEqual(engine.app_in(f"connect my {name}"), name)
            if name != "gmail":
                self.assertIn(name, engine.PLACES | {"calendar": 0})


del Base  # its tests run in test_karma
