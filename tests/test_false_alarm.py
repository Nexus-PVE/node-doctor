"""False-alarm marks: a past warning or failure period can be counted as healthy, and undone."""
import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

import nodedoctor.server as _srv
_srv.App.CONFIRM_WAIT = 0
from nodedoctor import server
from nodedoctor.store import Store
from tests.test_checks import CFG, fake_fetch as node_fetch, up

T0 = time.time()
HOUR = 3600.0


def sample(t, level="ok", why=""):
    return {"checked_at": t, "score": 100 if level == "ok" else 40, "level": level, "local_ledger": 1,
            "public_ledger": 1, "lag": 0, "info": {},
            "checks": [{"id": why, "status": level, "name": why}] if why else []}


def fill(store, now=T0):
    """6 hours, one sample a minute: ok, 1 h of disk warnings, ok, 10 min of sync failures, ok."""
    t = now - 6 * HOUR
    while t <= now:
        age = now - t
        if 4 * HOUR < age <= 5 * HOUR:
            store.add(sample(t, "warn", "disk"))
        elif 2 * HOUR < age <= 2 * HOUR + 600:
            store.add(sample(t, "fail", "sync"))
        else:
            store.add(sample(t))
        t += 60


class StoreMarks(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.store = Store(str(Path(self.dir.name) / "h.db"))
        fill(self.store)

    def tearDown(self):
        self.dir.cleanup()

    def periods(self):
        return {p["kind"]: p for p in self.store.alarm_periods(T0)}

    def test_periods_are_found_with_their_checks(self):
        p = self.periods()
        self.assertEqual(set(p), {"warn", "fail"})
        self.assertEqual(p["warn"]["why"], ["disk"])
        self.assertEqual(p["fail"]["why"], ["sync"])
        self.assertAlmostEqual(p["warn"]["stop"] - p["warn"]["start"], HOUR, delta=120)

    def test_report_lists_warnings_and_counts_them(self):
        r = self.store.report(T0)
        self.assertGreater(r["week"]["warn_s"], 3000)
        self.assertEqual(len(r["warnings"]), 1)
        self.assertEqual(r["warnings"][0]["why"], ["disk"])
        self.assertFalse(r["warnings"][0]["ongoing"])
        self.assertEqual(r["false_alarms"], [])
        self.assertEqual(r["week"]["false_alarm_s"], 0)

    def test_marked_warning_no_longer_counts_and_is_listed(self):
        w = self.periods()["warn"]
        self.store.mark_false_alarm(w["start"], "warn", now=T0)
        r = self.store.report(T0)
        self.assertLess(r["week"]["warn_s"], 60)
        self.assertGreater(r["week"]["false_alarm_s"], 3000)
        self.assertEqual(r["warnings"], [])
        self.assertEqual([f["kind"] for f in r["false_alarms"]], ["warn"])
        self.assertEqual(r["false_alarms"][0]["why"], ["disk"])
        self.assertEqual(r["week"]["incidents"], 1)          # the failure is untouched

    def test_marked_failure_restores_uptime(self):
        before = self.store.report(T0)
        self.assertLess(before["week"]["uptime"], 100)
        self.store.mark_false_alarm(self.periods()["fail"]["start"], "fail", now=T0)
        after = self.store.report(T0)
        self.assertEqual(after["week"]["uptime"], 100)
        self.assertEqual(after["week"]["incidents"], 0)
        self.assertEqual(after["incidents"], [])
        self.assertGreater(after["week"]["warn_s"], 3000)   # the warning is untouched

    def test_undo_brings_everything_back(self):
        w = self.periods()["warn"]
        before = self.store.report(T0)
        self.store.mark_false_alarm(w["start"], "warn", now=T0)
        self.assertTrue(self.store.unmark_false_alarm(w["start"]))
        self.assertEqual(self.store.report(T0), before)
        self.assertFalse(self.store.unmark_false_alarm(w["start"]))

    def test_only_a_recorded_period_can_be_marked(self):
        with self.assertRaises(ValueError):
            self.store.mark_false_alarm(T0 - 30 * 60, "warn", now=T0)       # healthy time
        with self.assertRaises(ValueError):
            self.store.mark_false_alarm(self.periods()["warn"]["start"], "fail", now=T0)   # wrong kind
        self.assertEqual(self.store.false_alarms(0), [])

    def test_a_period_still_going_cannot_be_marked(self):
        for i in range(1, 6):
            self.store.add(sample(T0 + 60 * i, "warn", "disk"))
        now = T0 + 300
        going = [p for p in self.store.alarm_periods(now) if p["stop"] is None]
        self.assertEqual(len(going), 1)
        with self.assertRaises(ValueError) as e:
            self.store.mark_false_alarm(going[0]["start"], "warn", now=now)
        self.assertIn("still going", str(e.exception))
        self.assertTrue(self.store.report(now)["warnings"][0]["ongoing"])

    def test_the_24_hour_strip_shows_marked_time_as_ok(self):
        w = self.periods()["warn"]
        self.store.mark_false_alarm(w["start"], "warn", now=T0)
        rows = [s for s in self.store.history(24 * HOUR) if w["start"] <= s["t"] < w["stop"]]
        self.assertTrue(rows)
        self.assertTrue(all(s["level"] == "ok" and s.get("false_alarm") for s in rows))

    def test_clear_removes_marks(self):
        self.store.mark_false_alarm(self.periods()["warn"]["start"], "warn", now=T0)
        self.store.clear()
        self.assertEqual(self.store.false_alarms(0), [])


def fake_fetch(calls):
    def fetch(url, token="", timeout=4, method="GET"):
        calls.append((url, method, token))
        if "/api/agent/false-alarm" in url:
            return {"ok": True, "on": "node"}
        raise OSError("down")
    return fetch


class AppAndHttp(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.cfg = dict(CFG, interval=60, ai_base_url="", ai_model="", data_dir=self.dir.name)
        self.store = Store(str(Path(self.dir.name) / "h.db"))
        self.now = T0
        fill(self.store, self.now)
        self.calls = []
        self.app = server.App(self.cfg, self.store, node_fetch(), up)
        self.app.agent_fetch = fake_fetch(self.calls)
        self.warn = [p for p in self.store.alarm_periods(self.now) if p["kind"] == "warn"][0]

    def tearDown(self):
        self.dir.cleanup()

    def test_mark_and_undo_through_the_app(self):
        self.assertEqual(self.app.false_alarm(self.warn["start"], "warn"), {"ok": True, "on": "node"})
        self.assertEqual(len(self.app.history_report()["false_alarms"]), 1)
        self.app.false_alarm(self.warn["start"], "warn", undo=True)
        self.assertEqual(self.app.history_report()["false_alarms"], [])

    def test_bad_input_is_refused(self):
        for start, kind in (("x", "warn"), (None, "warn"), (self.warn["start"], "ok"), (-5, "warn"), (self.now + 9e6, "fail")):
            with self.assertRaises(ValueError):
                self.app.false_alarm(start, kind)
        with self.assertRaises(ValueError):
            self.app.false_alarm(self.warn["start"], "warn", undo=True)       # nothing to undo

    def test_via_an_agent_the_node_is_asked(self):
        self.cfg.update(agent_url="http://node.example:8498", remote_token="tok")
        out = self.app.false_alarm(self.warn["start"], "warn")
        self.assertEqual(out, {"ok": True, "on": "node"})
        url, method, token = [c for c in self.calls if "false-alarm" in c[0]][0]
        self.assertEqual((method, token), ("POST", "tok"))
        self.assertIn("kind=warn", url)
        self.assertIn("undo=0", url)
        self.assertEqual(self.store.false_alarms(0), [])      # nothing marked on this copy

    def test_an_older_node_falls_back_to_this_copy(self):
        def old(url, token="", timeout=4, method="GET"):
            e = OSError("not found")
            e.code = 404
            raise e
        self.app.agent_fetch = old
        self.cfg.update(agent_url="http://node.example:8498")
        self.assertEqual(self.app.false_alarm(self.warn["start"], "warn"), {"ok": True, "on": "this copy"})
        self.assertEqual(len(self.store.false_alarms(0)), 1)

    def _serve(self, handler):
        httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        return f"http://127.0.0.1:{httpd.server_address[1]}"

    def _post(self, url, body=None, headers=None):
        req = urllib.request.Request(url, data=json.dumps(body or {}).encode(), method="POST", headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def test_page_endpoint_needs_the_header(self):
        base = self._serve(server.make_handler(self.app))
        body = {"start": self.warn["start"], "kind": "warn"}
        code, _ = self._post(base + "/api/false-alarm", body, {"Content-Type": "application/json"})
        self.assertEqual(code, 403)
        self.assertEqual(self.store.false_alarms(0), [])
        ok = {"Content-Type": "application/json", "X-Node-Doctor": "settings"}
        code, out = self._post(base + "/api/false-alarm", body, ok)
        self.assertEqual((code, out["ok"]), (200, True))
        code, out = self._post(base + "/api/false-alarm", {"start": 12345, "kind": "warn"}, ok)
        self.assertEqual(code, 400)
        self.assertIn("No such period", out["error"])
        code, _ = self._post(base + "/api/false-alarm", dict(body, undo=True), ok)
        self.assertEqual(code, 200)
        self.assertEqual(self.store.false_alarms(0), [])

    def test_agent_endpoint_needs_the_token(self):
        self.cfg.update(agent_token="secret-token-123")
        base = self._serve(server.make_agent_handler(self.app))
        q = f"/api/agent/false-alarm?start={self.warn['start']:.3f}&kind=warn&undo=0"
        code, _ = self._post(base + q)
        self.assertEqual(code, 401)
        self.assertEqual(self.store.false_alarms(0), [])
        auth = {"Authorization": "Bearer secret-token-123"}
        code, out = self._post(base + q, headers=auth)
        self.assertEqual((code, out), (200, {"ok": True, "on": "node"}))
        self.assertEqual(len(self.store.false_alarms(0)), 1)
        code, _ = self._post(base + "/api/agent/false-alarm?start=1&kind=warn", headers=auth)
        self.assertEqual(code, 400)


if __name__ == "__main__":
    unittest.main()
