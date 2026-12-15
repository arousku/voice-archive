"""Exercise the CLI and HTTP session with fictional Items and temporary Archives."""

import http.client
import os
import re
import select
import signal
import socket
import subprocess
import sys
from unittest import mock
from urllib.parse import urlencode, urlsplit

from voice_archive import review, review_page

from .base import REPO
from .test_review import AT, ReviewBase

_CONNECT = socket.socket.connect


class ReviewPageTests(ReviewBase):
    def test_server_asks_for_an_ephemeral_ipv4_loopback_port(self):
        def fake_server_init(server, address, handler):
            server.server_port = 49152

        with mock.patch.object(review_page.HTTPServer, "__init__", autospec=True, side_effect=fake_server_init) as init:
            server = review_page._Session(self.archive, review.queue(self.archive))
        init.assert_called_once_with(server, ("127.0.0.1", 0), review_page._Request)

    def start(self):
        env = {"PATH": os.defpath, "PYTHONPATH": str(REPO / "src"), "VOICE_ARCHIVE_ROOT": str(self.root),
               "VOICE_ARCHIVE_STATE": str(self.state), "HOME": str(self.tmp / "home"),
               "XDG_CONFIG_HOME": str(self.tmp / "config"), "XDG_STATE_HOME": str(self.tmp / "state"),
               "XDG_CACHE_HOME": str(self.tmp / "cache"), "XDG_DATA_HOME": str(self.tmp / "data")}
        self.proc = subprocess.Popen([sys.executable, "-m", "voice_archive", "review", self.rec_id],
                                     env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(self.stop)
        self.assertTrue(select.select([self.proc.stdout], [], [], 5)[0], "no review URL")
        line = self.proc.stdout.readline().strip()
        self.assertTrue(line.startswith("Open http://127.0.0.1:"), line)
        self.assertEqual(self.proc.stdout.readline().strip(), "Press Ctrl-C to stop review.")
        url = urlsplit(line.removeprefix("Open "))
        self.port = url.port
        self.route = url.path
        self.host = url.netloc
        self.origin = f"http://{self.host}"
        self.audio = f"{self.route}audio/{self.rec_id}"

    def stop(self):
        if self.proc.poll() is None:
            self.proc.send_signal(signal.SIGINT)
        try:
            self.proc.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.communicate(timeout=5)

    def request(self, method="GET", path=None, body=None, headers=None):
        def loopback(sock, address):
            self.assertEqual(address, ("127.0.0.1", self.port))
            return _CONNECT(sock, address)

        with mock.patch.object(socket.socket, "connect", loopback):
            connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            try:
                connection.request(method, self.route if path is None else path, body=body, headers=headers or {})
                response = connection.getresponse()
                return response.status, dict(response.getheaders()), response.read()
            finally:
                connection.close()

    def page(self):
        status, headers, body = self.request()
        self.assertEqual(status, 200)
        self.assertEqual(headers["Cache-Control"], "no-store")
        return body.decode()

    def post(self, action, step=None, **fields):
        if step is None:
            step = re.search(r'name="step" value="([0-9]+)"', self.page()).group(1)
        data = urlencode({"step": step, "action": action, **fields})
        return self.request("POST", body=data, headers={"Origin": self.origin,
                            "Content-Type": "application/x-www-form-urlencoded"})[0]

    def test_checked_recorded_time_helps_edit_a_blank_summary(self):
        record = self.read()
        record["time"].update(recorded_at_candidate="2026-11-19T00:30:45+02:00", recorded_at_status="clock-checked",
                              recorded_at_conflict=False)
        record["derived_items"][0]["summary"] = None
        self.write(record)
        self.start()

        self.assertIn('<p>Recorded time: Thursday 2026-11-19 00:30:45+02:00</p>\n'
                      '<label>Summary line <textarea name="summary" rows="2"></textarea></label>', self.page())
        self.assertEqual(self.post("edit", type="todo", summary="Call on Friday 20 November."), 303)
        self.assertEqual(self.read()["derived_items"][0]["summary"], "Call on Friday 20 November.")
        self.assertEqual(self.post("undo"), 303)
        self.assertIsNone(self.read()["derived_items"][0]["summary"])

    def test_unverified_recorded_time_is_marked(self):
        record = self.read()
        record["time"].update(recorded_at_candidate="2026-11-19T00:30:45+02:00", recorded_at_status="unverified",
                              recorded_at_conflict=False)
        self.write(record)
        self.start()
        self.assertIn("Recorded time: Thursday 2026-11-19 00:30:45+02:00 (unverified)", self.page())

    def test_clock_checked_time_with_a_conflict_is_marked(self):
        record = self.read()
        record["time"].update(recorded_at_candidate="2026-11-19T00:30:45+02:00", recorded_at_status="clock-checked",
                              recorded_at_conflict=True)
        self.write(record)
        self.start()
        self.assertIn("Recorded time: Thursday 2026-11-19 00:30:45+02:00 (unverified)", self.page())

    def test_unknown_recorded_time_has_no_fallback_date(self):
        self.start()
        self.assertIn("<p>Recorded time unavailable.</p>", self.page())

    def test_owner_edit_undo_skip_dismiss_and_quit(self):
        self.start()
        page = self.page()
        self.assertIn("Call Mikalle tomorrow.", page)
        self.assertIn("soittaa Mikalle huomenna", page)
        self.assertIn(f"{self.audio}#t=0", page)
        self.assertEqual(self.post("skip"), 303)
        self.assertIn(f"{self.audio}#t=9.5", self.page())
        self.assertEqual(self.post("edit", type="memo", summary="Synthetic replacement."), 303)
        first, edited = self.read()["derived_items"]
        self.assertEqual(first["decision"], "open")
        self.assertEqual((edited["decision"], edited["decided_by"], edited["span"]),
                         ("edited", "owner", "kävimme Prahassa"))
        self.assertEqual(edited["model"], {"type": "memory", "other_name": "", "summary": "Visited Prahassa."})
        self.assertEqual(edited["summary"], "Synthetic replacement.")
        self.assertIn("No Items left", self.page())
        self.assertEqual(self.post("undo"), 303)
        self.assertIn("Visited Prahassa.", self.page())
        self.assertEqual(self.post("dismiss"), 303)
        self.assertEqual(self.read()["derived_items"][1]["decision"], "dismissed")
        self.assertEqual(self.post("quit"), 200)
        stdout, stderr = self.proc.communicate(timeout=5)
        self.assertEqual(self.proc.returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")
        self.assertNotIn("Synthetic replacement.", str(self.log()))

    def test_same_form_cannot_accept_the_next_item(self):
        self.start()
        self.assertEqual(self.post("accept", step=0), 303)
        before = self.written()
        self.assertEqual(self.post("accept", step=0), 409)
        self.assertEqual(self.written(), before)
        self.assertEqual([item["decision"] for item in self.read()["derived_items"]], ["accepted", "open"])

    def test_changed_summary_in_the_same_run_is_refused(self):
        self.start()
        self.page()
        record = self.read()
        record["derived_items"][0]["summary"] = "Changed synthetic Summary line."
        self.write(record)
        before = self.written()
        self.assertEqual(self.post("accept"), 303)
        self.assertIn("Item changed", self.page())
        self.assertEqual(self.written(), before)

    def test_new_correction_after_loading_the_page_refuses_accept(self):
        self.start()
        self.page()
        record = self.read()
        record["corrections"].append({"id": "co-1", "created_at": AT, "text": "Synthetic Correction.",
                                      "based_on": "tr-1", "note": ""})
        self.write(record)
        before = self.written()
        self.assertEqual(self.post("accept"), 303)
        self.assertIn("Item is Stale", self.page())
        self.assertEqual(self.written(), before)

    def test_identical_replacement_decision_cannot_be_undone(self):
        self.start()
        self.assertEqual(self.post("accept"), 303)
        decided_at = self.read()["derived_items"][0]["decided_at"]
        review.reopen(self.archive, self.rec_id, "it-1", self.run_at, by="owner")
        self.decide("accepted", now=decided_at)
        before = self.written()
        self.assertEqual(self.post("undo"), 303)
        self.assertIn("Record changed", self.page())
        self.assertEqual(self.written(), before)

    def test_missing_timing_and_missing_original_have_fallbacks(self):
        record = self.read()
        record["derived_items"][0].update(start=None, end=None)
        self.write(record)
        self.start()
        self.assertIn("Span timing unavailable", self.page())
        self.assertNotIn("#t=", self.page())
        (self.root / record["audio"]["relative_path"]).unlink()
        self.assertIn("Original missing or unavailable", self.page())
        self.assertEqual(self.request(path=self.audio)[0], 404)
        self.assertEqual(self.post("accept"), 303)
        self.assertEqual(self.read()["derived_items"][0]["decision"], "accepted")

    def test_escaped_text_and_audio_ranges(self):
        record = self.read()
        record["derived_items"][0].update(span="<script>fictional()</script>", summary="</textarea><img src=x>")
        self.write(record)
        self.start()
        page = self.page()
        self.assertIn("&lt;script&gt;fictional()&lt;/script&gt;", page)
        self.assertIn("&lt;/textarea&gt;&lt;img src=x&gt;", page)
        self.assertNotIn("<script>", page)
        self.assertNotIn("<img", page)
        status, headers, data = self.request(path=self.audio, headers={"Range": "bytes=1-3"})
        self.assertEqual((status, headers["Content-Range"], data), (206, "bytes 1-3/8", b"emp"))
        self.assertEqual(self.request(path=self.audio, headers={"Range": "bytes=-2"})[2], b"te")
        self.assertEqual(self.request(path=self.audio, headers={"Range": "bytes=9-"})[0], 416)

    def test_foreign_or_missing_host_origin_and_token_cannot_write_or_read(self):
        self.start()
        before = self.written()
        form = {"Content-Type": "application/x-www-form-urlencoded", "Origin": self.origin}
        cases = [
            ("GET", "/", {}, 403),
            ("GET", "/wrong/audio/" + self.rec_id, {}, 403),
            ("GET", self.route, {"Host": f"localhost:{self.port}"}, 403),
            ("GET", self.route, {"Host": f"{self.host}.fake"}, 403),
            ("GET", self.route, {"Host": ""}, 403),
            ("GET", self.route + "audio/rec-1234567890abcdef", {}, 404),
            ("GET", self.route + "audio/../../archive.json", {}, 404),
            ("POST", self.route, {"Content-Type": form["Content-Type"]}, 403),
            ("POST", self.route, {**form, "Origin": "http://example.test"}, 403),
            ("POST", "/wrong/", form, 403),
            ("POST", self.route, {**form, "Host": "example.test"}, 403),
        ]
        for method, path, headers, expected in cases:
            with self.subTest(method=method, path=path, headers=headers):
                status, _, data = self.request(method, path, "step=0&action=accept" if method == "POST" else None,
                                               headers)
                self.assertEqual((status, data), (expected, b""))
        self.assertEqual(self.written(), before)

    def test_symlink_cannot_serve_a_file_outside_the_originals(self):
        self.start()
        path = self.root / self.read()["audio"]["relative_path"]
        path.unlink()
        path.symlink_to(self.make("outside.mp3", b"elsewhere"))
        self.assertEqual(self.request(path=self.audio)[0], 404)

    def test_ctrl_c_stops_the_cli(self):
        self.start()
        self.proc.send_signal(signal.SIGINT)
        _, stderr = self.proc.communicate(timeout=5)
        self.assertEqual(self.proc.returncode, 0)
        self.assertEqual(stderr, "")
