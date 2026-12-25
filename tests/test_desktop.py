import contextlib
import http.client
import io
import json
import os
import plistlib
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from karma import __main__ as main
from karma import desktop, server, store
from tests.test_karma import Base


class Icons(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(os.path.realpath(self.temp.name), "it's a $home")
        self.home.mkdir()
        places = mock.patch.dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home), APPDATA=str(self.home / "roaming"), KARMA_HOME=str(self.home / "data"))
        places.start()
        self.addCleanup(places.stop)
        for name in ("XDG_DATA_HOME", "XDG_CONFIG_HOME"):
            os.environ.pop(name, None)

    def stand_in(self):
        """A Python in an awkward place that only writes down how it was called."""
        fake = self.home / 'my "own" 100% python'
        fake.write_text('#!/bin/sh\npwd > "$HOME/seen"\necho "$@" >> "$HOME/seen"\n')
        fake.chmod(0o755)
        return mock.patch.object(sys, "executable", str(fake))

    def seen(self):
        for _ in range(100):
            if (self.home / "seen").exists() and (self.home / "seen").read_text().count("\n") == 2:
                break
            time.sleep(0.05)
        return (self.home / "seen").read_text().splitlines()

    @unittest.skipIf(os.name == "nt", "that's not how Windows does it")
    def test_linux_gets_a_menu_entry_that_starts_it(self):
        there = self.home / "karma.desktop"
        with self.stand_in():
            desktop.linux(there)
        lines = dict(line.split("=", 1) for line in there.read_text().splitlines()[1:])
        self.assertEqual((lines["Name"], lines["Terminal"], lines["Path"]), ("Karma", "false", str(desktop.ROOT)))
        self.assertTrue(Path(lines["Icon"]).is_file())
        # Undone the way the desktop does it: first the file's own escapes, then the quotes, which here work as in a shell.
        subprocess.run(["sh", "-c", lines["Exec"].replace("\\\\", "\\").replace("%%", "%")], cwd=lines["Path"], check=True, timeout=10)
        self.assertEqual(self.seen(), [str(desktop.ROOT), "-m karma --app"])
        if shutil.which("desktop-file-validate"):
            done = subprocess.run(["desktop-file-validate", str(there)], capture_output=True, text=True, timeout=10)
            self.assertEqual((done.returncode, done.stdout), (0, ""))

    @unittest.skipIf(os.name == "nt", "that's not how Windows does it")
    def test_a_mac_gets_an_app_that_starts_it_and_ends(self):
        there = self.home / "Applications" / "Karma.app"
        with self.stand_in(), mock.patch.object(sys, "platform", "darwin"):
            self.assertEqual(desktop.install(), there)
            desktop.install()  # again, over the first one
        about = plistlib.loads((there / "Contents/Info.plist").read_bytes())
        subprocess.run([str(there / "Contents/MacOS" / about["CFBundleExecutable"])], cwd=self.home, check=True, timeout=10)
        self.assertEqual(self.seen(), [str(desktop.ROOT), "-m karma --app"])
        icon = (there / "Contents/Resources/karma.icns").read_bytes()
        self.assertEqual((icon[:4], struct.unpack(">I", icon[4:8])[0], icon[8:12], icon[16:24]), (b"icns", len(icon), b"ic09", b"\x89PNG\r\n\x1a\n"))
        if sys.platform == "darwin":
            subprocess.run(["plutil", "-lint", str(there / "Contents/Info.plist")], check=True, capture_output=True, timeout=20)
            subprocess.run(["sips", "-g", "pixelWidth", str(there / "Contents/Resources/karma.icns")], check=True, capture_output=True, timeout=20)
        with mock.patch.object(sys, "platform", "darwin"):
            self.assertEqual((desktop.remove(), there.exists(), desktop.remove()), (True, False, False))

    @unittest.skipUnless(sys.platform == "win32", "needs Windows")
    def test_windows_gets_a_start_menu_shortcut(self):
        there = desktop.install()
        read = "$l = (New-Object -ComObject WScript.Shell).CreateShortcut($env:LINK); $l.TargetPath; $l.Arguments; $l.WorkingDirectory; $l.IconLocation"
        done = subprocess.run(["powershell", "-NoProfile", "-Command", read], env={**os.environ, "LINK": str(there)}, capture_output=True, text=True, timeout=60)
        target, given, folder, icon = done.stdout.splitlines()
        self.assertEqual((Path(target).name.lower(), given, Path(folder)), ("pythonw.exe", "-m karma --app", desktop.ROOT))
        self.assertEqual(Path(icon.rsplit(",", 1)[0]).read_bytes()[:4], b"\0\0\1\0")
        self.assertEqual((desktop.remove(), there.exists()), (True, False))

    @unittest.skipIf(os.name == "nt", "that's not how Windows does it")
    def test_it_can_start_when_the_user_logs_in(self):
        with self.stand_in(), mock.patch.object(sys, "platform", "linux"):
            desktop.start_at_login(True)
            there = self.home / ".config" / "autostart" / "karma.desktop"
            lines = dict(line.split("=", 1) for line in there.read_text().splitlines()[1:])
            subprocess.run(["sh", "-c", lines["Exec"].replace("\\\\", "\\").replace("%%", "%")], cwd=lines["Path"], check=True, timeout=10)
            self.assertEqual(self.seen(), [str(desktop.ROOT), "-m karma --app --no-window"])
            self.assertTrue(desktop.starts_at_login())
            desktop.start_at_login(False)
            desktop.start_at_login(False)  # twice does no harm
            self.assertFalse(desktop.starts_at_login())
        with mock.patch.object(sys, "platform", "darwin"):
            desktop.start_at_login(True)
            about = plistlib.loads((self.home / "Library/LaunchAgents/app.karma.local.plist").read_bytes())
            self.assertEqual((about["ProgramArguments"], about["WorkingDirectory"], about["RunAtLoad"]), ([sys.executable, "-m", "karma", "--app", "--no-window"], str(desktop.ROOT), True))
            desktop.install()
            desktop.remove()  # without the icon, nothing should start by itself either
            self.assertFalse(desktop.starts_at_login())

    @unittest.skipUnless(sys.platform == "win32", "needs Windows")
    def test_it_can_start_when_the_user_logs_in_to_windows(self):
        desktop.start_at_login(True)
        read = "$l = (New-Object -ComObject WScript.Shell).CreateShortcut($env:LINK); $l.Arguments; $l.WorkingDirectory"
        done = subprocess.run(["powershell", "-NoProfile", "-Command", read], env={**os.environ, "LINK": str(desktop.login_place())}, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.stdout.splitlines(), ["-m karma --app --no-window", str(desktop.ROOT)])
        desktop.start_at_login(False)
        self.assertFalse(desktop.starts_at_login())

    def test_what_a_terminal_would_have_given(self):
        tools = self.home / ".local" / "bin"
        tools.mkdir(parents=True)
        with mock.patch.dict(os.environ, PATH=os.pathsep.join(["", "first"])), mock.patch.object(sys, "stdout"), mock.patch.object(sys, "stderr"):
            desktop.settle_in()
            path = os.environ["PATH"].split(os.pathsep)
            print("something went wrong")
            sys.stdout.close()
        self.assertEqual((path[0], str(tools) in path, "" in path), ("first", True, False))
        self.assertIn("something went wrong", (store.home() / "karma.log").read_text())


class OneCopy(Base):
    def setUp(self):
        super().setUp()
        self.access = server.Access()
        self.start()

    def start(self, host="127.0.0.1"):
        self.web = server.make_server(self.karma, self.access, host, port=0)
        self.port = self.web.server_address[1]
        self.web.server_close()
        self.web = server.make_server(self.karma, self.access, host, port=self.port)
        self.thread = threading.Thread(target=self.web.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.web.server_close)
        self.addCleanup(self.web.shutdown)
        desktop.note_port(self.port)

    def run_main(self, *words):
        said, opened = io.StringIO(), []
        with mock.patch.object(sys, "argv", ["karma", *words]), mock.patch.object(main, "open_window", opened.append), \
                mock.patch.object(main, "Karma", side_effect=AssertionError("a second copy was started")), contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            try:
                main.main()
            except SystemExit as end:
                return said.getvalue(), opened, end.code
        return said.getvalue(), opened, 0

    def test_a_second_start_opens_the_first_ones_window(self):
        said, opened, code = self.run_main("--app")
        self.assertEqual((said, code, len(opened)), ("", 0, 1))
        self.assertTrue(opened[0].startswith(f"http://localhost:{self.port}/pair?code="))
        self.assertTrue(self.access.redeem(opened[0].partition("code=")[2]))
        said, opened, _ = self.run_main("--no-window")
        self.assertIn("already running", said)
        self.assertEqual(opened, [])

    def test_asking_for_a_phone_says_what_to_do(self):
        said, opened, code = self.run_main("--phone")
        self.assertEqual((opened, code), ([], 1))
        self.assertIn("Quit Karma", said)

    def test_only_who_can_read_the_secret_gets_in(self):
        now = int(time.time())
        for given in ("", "x", f"{now}.", f"{now}.{'0' * 64}", server.proof("another secret", now), server.proof(self.access.secret, now - 100), server.proof(self.access.secret, now + 100)):
            with self.subTest(given[:14]):
                self.assertFalse(self.access.proves(given))
        self.assertTrue(self.access.proves(server.proof(self.access.secret, now)))
        (store.home() / "device.key").write_text("another secret")
        self.assertIsNone(desktop.running())
        self.assertEqual(self.access.codes, {})

    def test_an_old_note_or_another_program_is_no_karma(self):
        self.web.shutdown()
        self.web.server_close()
        self.assertIsNone(desktop.running())
        for note in ("", "nonsense", "99999999"):
            (store.home() / "port").write_text(note)
            self.assertIsNone(desktop.running())
        desktop.forget_port()
        desktop.forget_port()
        self.assertIsNone(desktop.running())

    def test_quit_stops_it_but_not_from_a_phone(self):
        talk = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        self.addCleanup(talk.close)

        def quit_it():
            talk.request("POST", "/api/do", json.dumps({"action": "quit"}), {"Cookie": f"karma={self.access.secret}", "Content-Type": "application/json"})
            reply = talk.getresponse()
            return reply.status, reply.read()

        with mock.patch.object(self.web.RequestHandlerClass, "is_local", lambda *_: False):
            self.assertEqual(quit_it()[0], 400)
        self.assertTrue(self.thread.is_alive())
        self.assertEqual(quit_it()[0], 200)
        self.thread.join(5)
        self.assertFalse(self.thread.is_alive())

    def test_the_icon_can_be_added_from_the_window(self):
        talk = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        self.addCleanup(talk.close)

        def add():
            talk.request("POST", "/api/do", json.dumps({"action": "icon"}), {"Cookie": f"karma={self.access.secret}", "Content-Type": "application/json"})
            reply = talk.getresponse()
            return reply.status, json.loads(reply.read())

        with mock.patch.object(desktop, "install") as install:
            self.assertEqual(add()[0], 200)
            install.assert_called_once_with()
            install.side_effect = OSError("no room")
            status, said = add()
        self.assertEqual((status, said["error"]), (400, "I couldn't add the icon on this system."))

    def test_a_browser_that_hangs_up_is_not_reported(self):
        for error, silent in ((BrokenPipeError(), True), (ConnectionResetError(), True), (ValueError("a real fault"), False)):
            with self.subTest(type(error).__name__), contextlib.redirect_stderr(io.StringIO()) as said:
                try:
                    raise error
                except Exception:
                    self.web.handle_error(None, ("127.0.0.1", 1))
                self.assertEqual(said.getvalue() == "", silent)


    def test_the_data_folder_has_one_owner(self):
        lock = desktop.only_one()
        other = [sys.executable, "-c", "from karma import desktop; print(bool(desktop.only_one()))"]
        ask = lambda: subprocess.run(other, cwd=desktop.ROOT, env={**os.environ, "KARMA_HOME": str(store.home())}, capture_output=True, text=True, timeout=30).stdout.strip()
        self.assertEqual(ask(), "False")
        lock.close()
        self.assertEqual(ask(), "True")

    def test_a_second_start_waits_for_one_that_is_still_starting(self):
        desktop.forget_port()  # it has the data, but doesn't answer yet
        lock = desktop.only_one()
        self.addCleanup(lock.close)
        env = {**os.environ, "HOME": str(store.home()), "USERPROFILE": str(store.home()), "KARMA_HOME": str(store.home()), "SARVAM_API_KEY": "stand-in"}
        second = subprocess.Popen([sys.executable, "-m", "karma", "--app", "--no-window"], cwd=desktop.ROOT, env=env)
        self.addCleanup(second.wait)
        self.addCleanup(second.kill)
        with self.assertRaises(subprocess.TimeoutExpired):
            second.wait(2)
        desktop.note_port(self.port)
        self.assertEqual(second.wait(20), 0)

    def test_the_server_starts_without_looking_up_names(self):
        with mock.patch("socket.getfqdn", side_effect=AssertionError("this can take seconds on a Mac")):
            server.make_server(None, self.access, port=0).server_close()


class ForReal(unittest.TestCase):
    def test_two_clicks_make_one_karma(self):
        """Two real starts at the same moment, the way the icon does it."""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
            env = {**os.environ, "HOME": temp, "USERPROFILE": temp, "KARMA_HOME": str(Path(temp, "data")), "SARVAM_API_KEY": "stand-in"}
            both = [subprocess.Popen([sys.executable, "-m", "karma", "--app", "--no-window"], cwd=desktop.ROOT, env=env) for _ in range(2)]
            try:
                deadline = time.time() + 30
                while time.time() < deadline and sum(p.poll() is None for p in both) != 1:
                    time.sleep(0.05)
                left = [p for p in both if p.poll() is None]
                self.assertEqual((len(left), [p.returncode for p in both if p.poll() is not None]), (1, [0]))
                with mock.patch.dict(os.environ, KARMA_HOME=env["KARMA_HOME"]):
                    self.assertTrue(desktop.running())
                    if os.name != "nt":
                        left[0].send_signal(signal.SIGINT)  # the same way out as quitting
                        self.assertEqual(left[0].wait(10), 0)
                        self.assertFalse((store.home() / "port").exists())
                    self.assertEqual((store.home() / "karma.log").read_text(), "")
            finally:
                for each in both:
                    each.kill()
                    each.wait()


if __name__ == "__main__":
    unittest.main()
