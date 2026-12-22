"""A malformed tz value must never drop the connection: it is treated as 0 (UTC)."""
import json
import socket
import tempfile
import threading
import unittest
from pathlib import Path

import nodedoctor.server as _srv
_srv.App.CONFIRM_WAIT = 0
from nodedoctor import server
from nodedoctor.store import Store
from tests.test_checks import CFG, fake_fetch, up

TOKEN = "secret-token-1234567890abcdef"
# "--5": isdigit() is true after stripping the signs, int() refuses it.
# 0xB2 is the superscript two in Latin-1: str.isdigit() is true, int() refuses it.
BAD = {"two signs": b"--5", "superscript two": b"\xb2", "sign only": b"-", "sign after": b"5-",
       "too long": b"123456", "letters": b"abc", "empty": b""}


def raw_get(port, path: bytes, token=""):
    """One GET with the path bytes sent as they are. Returns (status, json) or (None, None) when
    the server closed the connection without an answer."""
    head = b"GET " + path + b" HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n"
    if token:
        head += b"Authorization: Bearer " + token.encode() + b"\r\n"
    with socket.create_connection(("127.0.0.1", port), timeout=10) as s:
        s.sendall(head + b"\r\n")
        data = b""
        while True:
            chunk = s.recv(65536)
            if not chunk:
                break
            data += chunk
    if not data:
        return None, None
    top, _, body = data.partition(b"\r\n\r\n")
    return int(top.split()[1]), json.loads(body)


class BadTz(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        cfg = dict(CFG, interval=60, ai_base_url="", ai_model="", data_dir=self.tmp.name, agent_token=TOKEN)
        self.app = server.App(cfg, Store(str(Path(self.tmp.name) / "h.db")), fake_fetch(), up)
        self.page = self._serve(server.make_handler(self.app))
        self.agent = self._serve(server.make_agent_handler(self.app))

    def tearDown(self):
        self.tmp.cleanup()

    def _serve(self, handler):
        httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        return httpd.server_address[1]

    def test_agent_report_answers_bad_tz_like_utc(self):
        want = raw_get(self.agent, b"/api/agent/report?tz=0", TOKEN)[1]["days"]
        for name, value in BAD.items():
            with self.subTest(name):
                code, out = raw_get(self.agent, b"/api/agent/report?tz=" + value, TOKEN)
                self.assertEqual(code, 200)
                self.assertEqual(out["days"], want)

    def test_page_report_answers_bad_tz_like_utc(self):
        want = raw_get(self.page, b"/api/report?tz=0")[1]["days"]
        for name, value in BAD.items():
            with self.subTest(name):
                code, out = raw_get(self.page, b"/api/report?tz=" + value)
                self.assertEqual(code, 200)
                self.assertEqual(out["days"], want)

    def test_good_tz_still_counts(self):
        self.assertEqual(server.tz_minutes("-420"), -420)
        self.assertEqual(server.tz_minutes("300"), 300)
        self.assertEqual(server.tz_minutes("0"), 0)
        for bad in ("--5", "\xb2", "-", "5-", "123456", "+5", " 5", "٣", None):
            self.assertEqual(server.tz_minutes(bad), 0, repr(bad))

    def test_agent_answers_500_instead_of_silence_on_an_unexpected_error(self):
        def boom(*a, **k):
            raise RuntimeError("secret detail /var/lib/x")
        self.app.summary = boom
        code, out = raw_get(self.agent, b"/api/agent/summary", TOKEN)
        self.assertEqual(code, 500)
        self.assertEqual(out, {"error": "internal error"})

    def test_agent_still_wants_the_token_first(self):
        self.assertEqual(raw_get(self.agent, b"/api/agent/report?tz=--5")[0], 401)


if __name__ == "__main__":
    unittest.main()
