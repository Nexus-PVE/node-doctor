import json
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

import nodedoctor.server as _srv
_srv.App.CONFIRM_WAIT = 0
from nodedoctor import alerts, checks, doctor, server
from nodedoctor.store import Store

CFG = {
    "horizon_url": "http://node:31401",
    "history_url": "http://node:31403/.well-known/stellar-history.json",
    "peer_host": "node", "peer_port": 31402,
    "public_url": "https://public", "timeout": 1,
}


def fake_fetch(local=1000, hist=None, public=1003, horizon_up=True, public_up=True):
    def fetch(url, timeout):
        if url.startswith("http://node:31401"):
            if not horizon_up:
                raise urllib.error.URLError("refused")
            return {"core_latest_ledger": local, "history_latest_ledger": local}
        if url.startswith("http://node:31403"):
            if hist is None:
                raise urllib.error.URLError("refused")
            return {"currentLedger": hist}
        if url.startswith("https://public"):
            if not public_up:
                raise urllib.error.URLError("down")
            return {"history_latest_ledger": public, "core_latest_ledger": public + 1}
        raise AssertionError(url)
    return fetch


def up(host, port, timeout):
    return True


def down(host, port, timeout):
    return False


class ChecksTest(unittest.TestCase):
    def test_healthy(self):
        r = checks.run_checks(CFG, fake_fetch(), up, now=1)
        self.assertEqual(r.level, "ok")
        self.assertEqual(r.lag, 3)
        self.assertGreaterEqual(r.score, 90)

    def test_out_of_sync(self):
        r = checks.run_checks(CFG, fake_fetch(local=1000, public=2000), up, now=1)
        self.assertEqual(r.level, "fail")
        self.assertEqual(r.lag, 1000)

    def test_lagging_warns(self):
        r = checks.run_checks(CFG, fake_fetch(local=1000, public=1030), up, now=1)
        self.assertEqual(r.level, "warn")

    def test_archive_up_to_date(self):
        r = checks.run_checks(CFG, fake_fetch(local=1000, hist=959), up, now=1)
        c = next(c for c in r.checks if c.id == "history")
        self.assertEqual(c.status, "ok")
        self.assertIn("up to date (41 ledgers behind the node)", c.detail)
        self.assertEqual(r.info["archive_behind"], 41)

    def test_archive_stopped_publishing_warns_but_node_stays_ok(self):
        r = checks.run_checks(CFG, fake_fetch(local=1000, hist=703), up, now=1)
        c = next(c for c in r.checks if c.id == "history")
        self.assertEqual(c.status, "warn")
        self.assertIn("Not publishing", c.detail)
        self.assertIn("297 ledgers (4 checkpoints)", c.detail)
        self.assertEqual(r.level, "ok", "the archive is optional: no alert")
        from nodedoctor import metrics
        text = metrics.render({"version": "1", "report": {"info": r.info}})
        self.assertIn("node_doctor_history_archive_lag_ledgers 297", text)

    def test_archive_not_judged_without_node_ledger(self):
        r = checks.run_checks(CFG, fake_fetch(hist=640, horizon_up=False, public=700), up, now=1)
        c = next(c for c in r.checks if c.id == "history")
        self.assertEqual(c.status, "ok")
        self.assertNotIn("archive_behind", r.info)

    def test_archive_boundary_is_three_checkpoints(self):
        ok, _ = checks.history_fresh(checks.Check("history", "History archive", "ok", "x", 1), 1000, 1191)
        warn, _ = checks.history_fresh(checks.Check("history", "History archive", "ok", "x", 1), 1000, 1192)
        self.assertEqual((ok.status, warn.status), ("ok", "warn"))

    def test_peer_closed_fails(self):
        r = checks.run_checks(CFG, fake_fetch(), down, now=1)
        self.assertEqual(r.level, "fail")

    def test_history_fallback_uses_wider_threshold(self):
        r = checks.run_checks(CFG, fake_fetch(horizon_up=False, hist=1000, public=1060), up, now=1)
        self.assertEqual(r.local_ledger, 1000)
        sync = next(c for c in r.checks if c.id == "sync")
        self.assertEqual(sync.status, "ok")

    def test_node_offline(self):
        r = checks.run_checks(CFG, fake_fetch(horizon_up=False), down, now=1)
        self.assertEqual(r.level, "fail")
        self.assertIsNone(r.lag)

    def test_public_down_is_unknown_not_fail(self):
        r = checks.run_checks(CFG, fake_fetch(public_up=False), up, now=1)
        sync = next(c for c in r.checks if c.id == "sync")
        self.assertEqual(sync.status, "unknown")
        self.assertNotEqual(r.level, "fail")


class DoctorTest(unittest.TestCase):
    def test_rules_healthy(self):
        rep = checks.run_checks(CFG, fake_fetch(), up, now=1).to_dict()
        d = doctor.rule_diagnosis(rep)
        self.assertIn("healthy", d["summary"])
        self.assertTrue(all("Optional" in s for s in d["steps"]))

    def test_rules_peer_steps(self):
        rep = checks.run_checks(CFG, fake_fetch(), down, now=1).to_dict()
        d = doctor.rule_diagnosis(rep)
        self.assertTrue(any("31400" in s for s in d["steps"]))

    def test_ai_falls_back_on_error(self):
        rep = checks.run_checks(CFG, fake_fetch(), down, now=1).to_dict()

        def boom(req, timeout):
            raise urllib.error.URLError("no model")
        d = doctor.ai_diagnosis(rep, {"ai_base_url": "http://m/v1", "ai_model": "x"}, opener=boom)
        self.assertEqual(d["source"], "rules")
        self.assertIn("note", d)

    def test_ai_parses_reply_and_sends_no_secrets(self):
        rep = checks.run_checks(CFG, fake_fetch(), up, now=1).to_dict()
        seen = {}

        class Resp:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self, n):
                content = json.dumps({"summary": "All good.", "steps": ["Nothing to do."]})
                return json.dumps({"choices": [{"message": {"content": content}}]}).encode()

        def opener(req, timeout):
            seen["body"] = req.data.decode()
            seen["auth"] = req.get_header("Authorization")
            return Resp()
        d = doctor.ai_diagnosis(rep, {"ai_base_url": "http://m/v1", "ai_model": "x", "ai_api_key": "k"}, opener=opener)
        self.assertEqual(d["source"], "ai")
        self.assertEqual(d["summary"], "All good.")
        self.assertEqual(seen["auth"], "Bearer k")
        self.assertNotIn("k\"", seen["body"].replace("\"k\"", ""))


class StoreAndServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(str(Path(self.tmp.name) / "h.db"))
        self.app = server.App(dict(CFG, interval=60, ai_base_url="", ai_model=""), self.store, fake_fetch(), up)
        self.srv = server.ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(self.app))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def tearDown(self):
        self.srv.shutdown()
        self.tmp.cleanup()

    def get(self, path, method="GET"):
        req = urllib.request.Request(self.base + path, method=method, data=b"{}" if method == "POST" else None,
                                     headers={"X-Node-Doctor": "settings", "Content-Type": "application/json"} if method == "POST" else {})
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, r.headers, r.read()

    def test_status_and_history(self):
        code, _, body = self.get("/api/status")
        s = json.loads(body)
        self.assertEqual(code, 200)
        self.assertEqual(s["report"]["level"], "ok")
        self.assertEqual(s["monitored_seconds"], 0)
        _, _, body = self.get("/api/history")
        self.assertEqual(len(json.loads(body)["samples"]), 1)

    def test_diagnose(self):
        _, _, body = self.get("/api/diagnose", "POST")
        self.assertEqual(json.loads(body)["source"], "rules")

    def test_static_and_csp(self):
        code, headers, body = self.get("/")
        self.assertEqual(code, 200)
        self.assertIn(b"Node Doctor", body)
        self.assertIn("default-src 'self'", headers["Content-Security-Policy"])

    def test_path_traversal_blocked(self):
        with self.assertRaises(urllib.error.HTTPError) as cm:
            self.get("/../server.py")
        self.assertEqual(cm.exception.code, 404)


class AlertTest(unittest.TestCase):
    def _alerter(self, sent, **kw):
        return alerts.Alerter("https://ntfy.sh/x", after=3, min_s=0,
                              sender=lambda u, title, text, level: sent.append((title, text, level)), **kw)

    def test_alert_after_three_fails_then_recovery(self):
        sent = []
        a = self._alerter(sent, name="Kenneth's Node")
        bad = checks.run_checks(CFG, fake_fetch(), down, now=1).to_dict()
        good = checks.run_checks(CFG, fake_fetch(), up, now=1).to_dict()
        for _ in range(4):
            a.observe(bad)
        self.assertEqual(len(sent), 1)
        self.assertIn("Peer port", sent[0][1])
        self.assertEqual(sent[0][0], "Kenneth's Node: has a problem")
        self.assertEqual(sent[0][2], "problem")
        a.observe(good)
        self.assertEqual(len(sent), 2)
        self.assertIn("back to normal", sent[1][0])

    def test_fast_interval_waits_for_min_duration(self):
        sent, now = [], [0.0]
        a = alerts.Alerter("https://ntfy.sh/x", after=3, min_s=120, clock=lambda: now[0],
                           sender=lambda u, title, text, level: sent.append(title))
        bad = checks.run_checks(CFG, fake_fetch(), down, now=1).to_dict()
        for _ in range(10):        # 10 checks, 3 s apart = 27 s
            a.observe(bad)
            now[0] += 3
        self.assertEqual(sent, [])
        now[0] = 125
        a.observe(bad)
        self.assertEqual(len(sent), 1)

    def _captured(self, url, level="problem"):
        got = []
        class Resp:
            def __enter__(self): return self
            def __exit__(self, *a): return False
        ok = alerts.send(url, "Node: has a problem", "Failing: Sync.", level,
                         opener=lambda req, timeout: got.append(req) or Resp())
        return ok, (got[0] if got else None)

    def test_ntfy_has_title_priority_and_tag(self):
        ok, req = self._captured("https://ntfy.sh/my-topic")
        self.assertTrue(ok)
        self.assertEqual(req.data, b"Failing: Sync.")
        self.assertEqual(req.get_header("Title"), "Node: has a problem")
        self.assertEqual(req.get_header("Priority"), "high")

    def test_telegram_moves_chat_id_into_the_body(self):
        ok, req = self._captured("https://api.telegram.org/bot123:ABC/sendMessage?chat_id=-1001")
        self.assertTrue(ok)
        self.assertEqual(req.full_url, "https://api.telegram.org/bot123:ABC/sendMessage")
        body = json.loads(req.data)
        self.assertEqual(body["chat_id"], "-1001")
        self.assertIn("Failing: Sync.", body["text"])

    def test_telegram_without_chat_id_is_refused(self):
        ok, req = self._captured("https://api.telegram.org/bot123:ABC/sendMessage")
        self.assertFalse(ok)
        self.assertIsNone(req)

    def test_discord_and_slack_get_json(self):
        for url, key in (("https://discord.com/api/webhooks/1/a", "content"), ("https://hooks.slack.com/services/x", "text")):
            ok, req = self._captured(url)
            self.assertIn(key, json.loads(req.data))
        self.assertEqual(alerts.kind("https://evil.example/hooks.slack.com"), "ntfy")

    def test_http_url_refused(self):
        self.assertFalse(alerts.send("http://example.com", "t", "x"))

    def test_weekly_text(self):
        now = 10 * 86400
        rep = {"now": now, "week": {"start": now - 7 * 86400, "n": 100, "uptime": 99.5, "monitored_s": 7 * 86400},
               "incidents": [{"start": now - 86400, "duration_s": 600, "cause": "node", "checks": ["Sync"]},
                             {"start": now - 2 * 86400, "duration_s": 300, "cause": "network"}]}
        t = alerts.weekly_text(rep)
        self.assertIn("99.5%", t)
        self.assertIn("Problems with your node: 1, down 10 min", t)
        self.assertIn("Pi network pauses (not your node): 1", t)
        self.assertIn("Longest: 10 min (Sync)", t)
        self.assertIn("No checks", alerts.weekly_text({"now": now, "week": {"n": 0}}))


class ConfigTest(unittest.TestCase):
    def test_node_host_builds_urls(self):
        c = server.load_config({"NODE_HOST": "192.168.1.50", "AI_MODE": "rules", "AI_BASE_URL": "x"})
        self.assertEqual(c["horizon_url"], "http://192.168.1.50:31401")
        self.assertEqual(c["peer_host"], "192.168.1.50")
        self.assertEqual(c["ai_base_url"], "")

    def test_interval_floor(self):
        self.assertEqual(server.load_config({"CHECK_INTERVAL": "1"})["interval"], 1)
        self.assertEqual(server.load_config({"CHECK_INTERVAL": "0"})["interval"], 1)


if __name__ == "__main__":
    unittest.main()


class V012Test(unittest.TestCase):
    def test_unreachable_says_so(self):
        r = checks.run_checks(CFG, fake_fetch(horizon_up=False), down, now=1)
        self.assertTrue(r.unreachable)
        self.assertEqual(r.node, "node")
        self.assertIn("Can't reach your node at node", r.checks[0].detail)
        d = doctor.rule_diagnosis(r.to_dict())
        self.assertIn("can't reach", d["summary"])

    def test_reachable_node_not_flagged(self):
        r = checks.run_checks(CFG, fake_fetch(), down, now=1)
        self.assertFalse(r.unreachable)

    def test_singular_ledger(self):
        r = checks.run_checks(CFG, fake_fetch(local=1002, public=1003), up, now=1)
        self.assertIn("1 ledger behind", r.checks[0].detail)

    def test_node_info(self):
        root = {"core_version": "v19", "horizon_version": "2.27", "current_protocol_version": 28,
                "history_latest_ledger_closed_at": "2026-12-19T14:00:00Z",
                "core_latest_ledger": 10, "ingest_latest_ledger": 8}
        info = checks.node_info(root, {"current_protocol_version": 28}, 1797688805.0)
        self.assertEqual(info["protocol"], 28)
        self.assertEqual(info["network_protocol"], 28)
        self.assertEqual(info["ingest_lag"], 2)
        self.assertEqual(info["last_close_age_s"], 5)


class LinuxFallbackTest(unittest.TestCase):
    def test_gateway_parse(self):
        with tempfile.NamedTemporaryFile("w", delete=False) as f:
            f.write("Iface\tDestination\tGateway\nEth0\t00000000\t010011AC\t0003\n")
        self.assertEqual(server.default_gateway(f.name), "172.17.0.1")

    def test_resolve_falls_back(self):
        def nores(h):
            raise OSError("no")
        self.assertEqual(server.resolve_node("host.docker.internal", nores, lambda: "172.17.0.1"), "172.17.0.1")
        self.assertEqual(server.resolve_node("host.docker.internal", lambda h: "1.2.3.4", lambda: "x"),
                         "host.docker.internal")
        self.assertEqual(server.resolve_node("192.168.1.20", nores, lambda: "x"), "192.168.1.20")


class PeerDetailsTest(unittest.TestCase):
    def test_peers_only_reads_info_and_peers(self):
        calls = []
        def fetch(url, t):
            calls.append(url)
            if url.endswith("/info"):
                return {"info": {"state": "Synced!", "peers": {"authenticated_count": 22, "pending_count": 1}}}
            return {"authenticated_peers": {"inbound": [{"address": "203.0.113.9:31402"}] * 15, "outbound": [{"address": "b"}] * 7}}
        p = checks.core_peers("http://node:11626/", fetch, 1)
        self.assertEqual((p["peers_in"], p["peers_out"], p["peers_authenticated"]), (15, 7, 22))
        self.assertEqual(calls, ["http://node:11626/info", "http://node:11626/peers"])
        self.assertNotIn("203.0.113.9", json.dumps(p))

    def test_off_by_default(self):
        self.assertEqual(server.load_config({"CORE_ADMIN_URL": "http://x:11626"})["core_admin_url"], "")
        self.assertEqual(server.load_config({"PEER_DETAILS": "on", "CORE_ADMIN_URL": "http://x:11626"})
                         ["core_admin_url"], "http://x:11626")
        self.assertEqual(checks.core_peers("", None, 1), {})
