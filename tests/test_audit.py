"""0.9.0 audit: levels, reasons, uptime versus warnings, doctor advice and alert language agree."""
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
from nodedoctor import alerts, checks, doctor, server, settings
from nodedoctor.checks import Check
from nodedoctor.store import Store
from tests.test_checks import CFG, fake_fetch, up


def sample(t, level, checks_=(), lag=1, stall=False):
    rep = {"checked_at": t, "score": {"ok": 100, "warn": 75, "fail": 25}[level], "level": level,
           "local_ledger": 1000, "public_ledger": 1000 + lag, "lag": lag,
           "checks": [{"id": i, "label": i.title(), "status": s} for i, s in checks_]}
    if stall:
        rep["info"] = {"network_stall_s": 240}
    return rep


class LevelTest(unittest.TestCase):
    def test_headline_never_says_healthy_beside_a_warning(self):
        ok = [Check("sync", "Sync", "ok", ""), Check("peer", "Peer port", "ok", "")]
        clock = Check("clock", "Clock sync", "warn", "")
        self.assertEqual(checks.score_checks(ok)[1], "ok")
        self.assertEqual(checks.score_checks(ok + [clock])[1], "warn")

    def test_optional_checks_do_not_change_the_level_unless_they_fail(self):
        ok = [Check("sync", "Sync", "ok", ""), Check("peer", "Peer port", "ok", "")]
        self.assertEqual(checks.score_checks(ok + [Check("history", "History archive", "warn", "")])[1], "ok")
        self.assertEqual(checks.score_checks(ok + [Check("horizon", "Node API (Horizon)", "fail", "")])[1], "warn")

    def test_why_names_the_checks_behind_the_level(self):
        cs = [{"id": "sync", "status": "warn"}, {"id": "history", "status": "warn"}, {"id": "clock", "status": "warn"}]
        self.assertEqual(checks.why(cs, "warn"), "sync")
        self.assertEqual(checks.why(cs[1:], "warn"), "clock")
        self.assertEqual(checks.why(cs, "ok"), "")
        self.assertEqual(checks.why([], "warn", stall=True), "stall")
        self.assertEqual(checks.why([{"id": "sync", "status": "fail"}, {"id": "disk", "status": "warn"}], "fail"), "sync")


class StoreReasonTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / "h.db")

    def tearDown(self):
        self.tmp.cleanup()

    def test_warning_time_is_reported_apart_from_uptime(self):
        store, now = Store(self.path), time.time()
        for i in range(120, 0, -1):          # two hours, one sample a minute, the first hour warning
            warn = i > 60
            store.add(sample(now - i * 60, "warn" if warn else "ok", [("sync", "warn")] if warn else [], lag=20 if warn else 1))
        rep = store.report(now=now)
        day = rep["day"]
        self.assertEqual(day["uptime"], 100.0)            # no failure ...
        self.assertEqual(day["incidents"], 0)
        self.assertAlmostEqual(day["warn_s"], 3600, delta=120)   # ... but an hour of warnings is said
        self.assertEqual(day["warn_why"], ["sync"])
        self.assertEqual(store.history()[0]["why"], "sync")
        self.assertIn("Time with warnings:", alerts.weekly_text(rep))
        self.assertIn("Thời gian có cảnh báo:", alerts.weekly_text(rep, "vi"))

    def test_old_rows_get_their_reason_from_the_stored_report(self):
        store, now = Store(self.path), time.time()
        store.add(sample(now - 60, "warn", [("clock", "warn")]))
        store._db.execute("ALTER TABLE samples DROP COLUMN why")     # a history file from 0.8.x
        store._db.commit()
        store._db.close()
        again = Store(self.path)             # opening it adds the column and fills it in
        self.assertEqual(again.history()[0]["why"], "clock")


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(str(Path(self.tmp.name) / "h.db"))
        self.flaky = {"n": 0, "bad_first": 0}

        def probe(host, port, timeout):
            self.flaky["n"] += 1
            return self.flaky["n"] > self.flaky["bad_first"]
        self.app = server.App(dict(CFG, interval=60, ai_base_url="", ai_model="", data_dir=self.tmp.name),
                              self.store, fake_fetch(), probe)
        self.srv = server.ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(self.app))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def tearDown(self):
        self.srv.shutdown()
        self.tmp.cleanup()

    def post(self, path, body=b"{}", headers=None):
        req = urllib.request.Request(self.base + path, method="POST", data=body, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_one_missed_answer_is_not_stored_as_a_failure(self):
        self.assertEqual(self.app.check_once()["level"], "ok")
        self.flaky.update(n=0, bad_first=1)          # the next probe fails once, then answers
        self.assertEqual(self.app.check_once()["level"], "ok")
        self.flaky.update(n=0, bad_first=99)         # really down: still reported
        self.assertEqual(self.app.check_once()["level"], "fail")

    def test_check_and_diagnose_need_this_page(self):
        own = {"X-Node-Doctor": "settings", "Content-Type": "application/json"}
        for path in ("/api/check", "/api/diagnose"):
            self.assertEqual(self.post(path)[0], 403)
            self.assertEqual(self.post(path, headers=dict(own, Origin="http://evil.example"))[0], 403)
            self.assertEqual(self.post(path, headers=own)[0], 200)

    def test_settings_error_names_the_field(self):
        own = {"X-Node-Doctor": "settings", "Content-Type": "application/json"}
        code, body = self.post("/api/settings", json.dumps({"NODE_HOST": "not a host!"}).encode(), own)
        self.assertEqual((code, body["field"]), (400, "NODE_HOST"))
        with self.assertRaises(settings.FieldError) as cm:
            settings.validate({"NODE_NAME": "x" * 80}, {})
        self.assertEqual(cm.exception.field, "NODE_NAME")

    def test_page_history_is_thinned_and_served_to_agents(self):
        now = time.time()
        for i in range(600, 0, -1):                  # 30 minutes of 3-second samples
            self.store.add(sample(now - i * 3, "warn" if 200 < i <= 220 else "ok", [("sync", "warn")] if 200 < i <= 220 else []))
        self.app._hist_view = None
        view = self.app.history_view()
        self.assertLess(len(view["samples"]), 80)
        self.assertEqual(sum(1 for a, b in zip(view["samples"], view["samples"][1:]) if a["level"] != b["level"]), 2)
        self.assertEqual(view["uptime_24h"], 100.0)
        self.assertEqual(server.thin([]), [])


class RemoteHistoryTest(unittest.TestCase):
    """The Pi Desktop copy shows the node's own last 24 hours when the node's agent has them."""

    def make(self, agent):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        cfg = dict(CFG, interval=60, ai_base_url="", ai_model="", data_dir=self.tmp.name,
                   agent_url="http://node:18432", remote_token="t" * 24)
        return server.App(cfg, Store(str(Path(self.tmp.name) / "h.db")), fake_fetch(), up, agent_fetch=agent)

    def test_uses_the_nodes_history(self):
        def agent(url, token, timeout):
            if url.endswith("/api/agent/history"):
                return {"samples": [{"t": 1.0, "level": "warn", "why": "sync", "lag": 20, "score": 75, "x": "dropped"},
                                    {"t": "bad"}, "junk"], "uptime_24h": 99.5, "monitored_seconds": 86000}
            raise urllib.error.URLError("no facts in this test")
        view = self.make(agent).history_view()
        self.assertEqual((view["source"], view["uptime_24h"], view["monitored_seconds"]), ("node", 99.5, 86000))
        self.assertEqual(view["samples"], [{"t": 1.0, "score": 75, "level": "warn", "local_ledger": None,
                                            "public_ledger": None, "lag": 20, "maint": None, "why": "sync"}])

    def test_older_node_falls_back_to_this_copy(self):
        def agent(url, token, timeout):
            raise urllib.error.HTTPError(url, 404, "not found", None, None)
        app = self.make(agent)
        app.store.add(sample(time.time() - 30, "ok"))
        view = app.history_view()
        self.assertEqual((view["source"], len(view["samples"])), ("this copy", 1))


class DoctorTest(unittest.TestCase):
    def rep(self, *cs, **extra):
        return dict({"checks": [{"id": i, "label": i, "status": s, "detail": ""} for i, s in cs], "score": 50}, **extra)

    def test_no_restart_advice_while_the_network_is_paused(self):
        d = doctor.rule_diagnosis(self.rep(("sync", "warn"), info={"network_stall_s": 300}))
        self.assertIn("whole Pi network", d["summary"])
        self.assertTrue(any("Do not restart" in s for s in d["steps"]))
        self.assertFalse(any("docker restart" in s for s in d["steps"]))

    def test_advice_matches_a_linux_node(self):
        steps = " ".join(doctor.rule_diagnosis(self.rep(("sync", "fail"), ("peer", "fail")))["steps"])
        self.assertIn("sudo docker", steps)
        self.assertNotIn("restart Node Doctor", steps)
        self.assertNotIn("Restart the Pi Node from Pi Desktop", steps)

    def test_every_check_that_can_warn_or_fail_has_advice(self):
        for cid, status in (("consensus", "warn"), ("consensus", "fail"), ("peers", "warn"), ("clock", "warn"),
                            ("disk", "warn"), ("disk", "fail"), ("container", "warn"), ("container", "fail"),
                            ("container", "unknown"), ("horizon", "fail"), ("history", "warn"), ("sync", "warn")):
            self.assertTrue(doctor.rule_diagnosis(self.rep((cid, status)))["steps"], (cid, status))

    def test_summary_agrees_with_the_level(self):
        self.assertIn("healthy", doctor.rule_diagnosis(self.rep(("history", "warn")))["summary"])
        self.assertIn("Needs attention", doctor.rule_diagnosis(self.rep(("clock", "warn")))["summary"])
        self.assertIn("Needs attention", doctor.rule_diagnosis(self.rep(("horizon", "fail")))["summary"])

    def test_ai_is_asked_to_answer_in_the_page_language(self):
        seen = {}

        class Resp:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return json.dumps({"choices": [{"message": {"content": '{"summary": "ok", "steps": []}'}}]}).encode()

        def opener(req, timeout):
            seen["body"] = req.data.decode()
            return Resp()
        cfg = {"ai_base_url": "http://m/v1", "ai_model": "x", "ai_api_key": "k", "lang": "vi"}
        doctor.ai_diagnosis(self.rep(("sync", "fail")), cfg, opener=opener)
        self.assertIn("Vietnamese", seen["body"])
        doctor.ai_diagnosis(self.rep(("sync", "fail")), dict(cfg, lang="en"), opener=opener)
        self.assertNotIn("Vietnamese", seen["body"])


class AlertLanguageTest(unittest.TestCase):
    def test_alerts_follow_the_page_language(self):
        sent = []
        clock = [1000.0]
        a = alerts.Alerter("https://ntfy.example/x", after=1, sender=lambda *args: sent.append(args) or True,
                           name="vm110", min_s=0, clock=lambda: clock[0], lang="vi")
        bad = {"level": "fail", "score": 25, "checks": [{"label": "Sync", "status": "fail"}]}
        a.observe(bad)
        a.observe({"level": "ok", "score": 100, "checks": []})
        self.assertEqual(sent[0][1], "vm110: đang gặp sự cố")
        self.assertIn("Mục lỗi: Đồng bộ. Điểm 25.", sent[0][2])
        self.assertEqual(sent[1][1], "vm110: đã hoạt động trở lại")
        self.assertEqual(set(alerts.TEXT["en"]), set(alerts.TEXT["vi"]))
        en = alerts.Alerter("https://ntfy.example/x", after=1, sender=lambda *args: sent.append(args) or True, min_s=0)
        en.observe(bad)
        self.assertEqual(sent[-1][1], "Pi Node has a problem")


if __name__ == "__main__":
    unittest.main()
