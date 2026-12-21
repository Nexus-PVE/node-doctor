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
from nodedoctor import alerts, metrics, server, settings
from nodedoctor.store import Store
from tests.test_checks import CFG, fake_fetch, up


def sample(t, level="ok", maint=False):
    r = {"checked_at": t, "score": 100 if level == "ok" else 0, "level": level,
         "local_ledger": 1, "public_ledger": 1, "lag": 0, "checks": [], "info": {}}
    if maint:
        r["maintenance"] = True
    return r


class MaintenanceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(str(Path(self.tmp.name) / "h.db"))
        self.sent = []
        cfg = dict(CFG, interval=60, ai_base_url="", ai_model="", data_dir=self.tmp.name)
        self.app = server.App(cfg, self.store, fake_fetch(horizon_up=False), up)
        self.app.alerter = alerts.Alerter("https://ntfy.sh/x", after=1, min_s=0,
                                          sender=lambda u, title, text, level: self.sent.append(title))

    def tearDown(self):
        self.tmp.cleanup()

    def test_off_by_default(self):
        self.assertEqual(self.app.maintenance(), {"on": False, "until": None})

    def test_pauses_alerts_and_marks_samples(self):
        self.app.set_maintenance(30)
        rep = self.app.check_once()
        self.assertTrue(rep["maintenance"])
        self.assertEqual(self.sent, [])
        self.assertEqual(self.store.history()[-1]["maint"], 1)
        self.app.set_maintenance(0)
        self.app._stored = None
        self.app.check_once()
        self.assertEqual(len(self.sent), 1)  # alerts work again afterwards

    def test_survives_restart(self):
        self.app.set_maintenance(-1)
        again = server.App(self.app.cfg, self.store, fake_fetch(), up)
        self.assertEqual(again.maintenance(), {"on": True, "until": None})
        self.app.set_maintenance(0)
        again = server.App(self.app.cfg, self.store, fake_fetch(), up)
        self.assertFalse(again.maintenance()["on"])

    def test_timed_window_ends(self):
        m = self.app.set_maintenance(60)
        self.assertTrue(m["on"])
        self.assertFalse(self.app.maintenance(now=m["until"] + 1)["on"])

    def test_rejects_other_values(self):
        for bad in (5, "30", True, None, 99999):
            with self.assertRaises(ValueError):
                self.app.set_maintenance(bad)

    def test_demo_blocked(self):
        self.app.cfg["demo"] = True
        with self.assertRaises(PermissionError):
            self.app.set_maintenance(30)

    def test_not_counted_in_uptime_or_report(self):
        now = time.time()
        for i in range(10):
            self.store.add(sample(now - 1000 + i * 60, "ok"))
        for i in range(5):
            self.store.add(sample(now - 300 + i * 60 + 1, "fail", maint=True))
        self.assertEqual(self.store.uptime(), 1.0)
        rep = self.store.report(now=now, interval=60)
        self.assertEqual(rep["incident_count"], 0)
        self.assertGreater(rep["maintenance_s"], 0)

    def test_metric(self):
        st = {"report": sample(time.time()), "maintenance": {"on": True, "until": None}}
        self.assertIn("node_doctor_maintenance 1", metrics.render(st))


class MaintenanceEndpointTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(str(Path(self.tmp.name) / "h.db"))
        cfg = dict(CFG, interval=60, ai_base_url="", ai_model="", data_dir=self.tmp.name,
                   grafana_url="http://10.0.0.5:3000")
        self.app = server.App(cfg, self.store, fake_fetch(), up)
        self.srv = server.ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(self.app))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def tearDown(self):
        self.srv.shutdown()
        self.tmp.cleanup()

    def post(self, body, headers=True):
        h = {"X-Node-Doctor": "settings", "Content-Type": "application/json"} if headers else {}
        req = urllib.request.Request(self.base + "/api/maintenance", method="POST",
                                     data=json.dumps(body).encode(), headers=h)
        with urllib.request.urlopen(req, timeout=5) as r:
            return json.loads(r.read())

    def test_start_and_end(self):
        self.assertTrue(self.post({"minutes": 240})["on"])
        with urllib.request.urlopen(self.base + "/api/status", timeout=5) as r:
            s = json.loads(r.read())
        self.assertTrue(s["maintenance"]["on"])
        self.assertEqual(s["grafana"], {"url": "http://10.0.0.5:3000", "auto": False})
        self.assertFalse(self.post({"minutes": 0})["on"])

    def test_bad_value_and_cross_site(self):
        with self.assertRaises(urllib.error.HTTPError) as cm:
            self.post({"minutes": 7})
        self.assertEqual(cm.exception.code, 400)
        with self.assertRaises(urllib.error.HTTPError) as cm:
            self.post({"minutes": 30}, headers=False)
        self.assertEqual(cm.exception.code, 403)


class GrafanaLinkTest(unittest.TestCase):
    def test_valid(self):
        f = settings.FIELDS["GRAFANA_URL"]
        self.assertEqual(f(" http://192.168.1.99:3000 "), "http://192.168.1.99:3000")
        self.assertEqual(f("https://grafana.example/d/lnd"), "https://grafana.example/d/lnd")
        self.assertEqual(f(""), "")

    def test_rejected(self):
        f = settings.FIELDS["GRAFANA_URL"]
        for bad in ("javascript:alert(1)", "ftp://x", "http://user:pw@host:3000", "http://", "http://a b",
                    "http://x/" + "a" * 200):
            with self.assertRaises(ValueError, msg=bad):
                f(bad)


if __name__ == "__main__":
    unittest.main()


class GrafanaFindTest(unittest.TestCase):
    def _app(self, peer_host, answers, grafana_url=""):
        self.asked = []

        def probe(host, port, timeout):
            self.asked.append((host, port))
            return answers
        cfg = dict(CFG, interval=60, ai_base_url="", ai_model="", peer_host=peer_host, grafana_url=grafana_url)
        return server.App(cfg, None, fake_fetch(), probe)

    def test_found_on_node_address(self):
        app = self._app("192.168.1.99", True)
        app.grafana_look(now=1000)
        self.assertEqual(app.grafana()["url"], "http://192.168.1.99:3000")
        self.assertEqual(self.asked, [("192.168.1.99", 3000)])
        app.grafana_look(now=1030)  # asks at most once a minute
        self.assertEqual(len(self.asked), 1)

    def test_not_found(self):
        app = self._app("192.168.1.99", False)
        app.grafana_look(now=1000)
        self.assertEqual(app.grafana(), {"url": "", "auto": True, "port": 3000})

    def test_on_the_node_itself(self):
        app = self._app("127.0.0.1", True)
        app.grafana_look(now=1000)
        g = app.grafana()
        self.assertTrue(g["same_host"])
        self.assertEqual(g["url"], "")  # the page uses the host name it was opened with
        self.assertEqual(self.asked, [("127.0.0.1", 3000)])

    def test_set_link_wins_and_no_probe(self):
        app = self._app("192.168.1.99", True, grafana_url="https://g.example")
        app.grafana_look(now=1000)
        self.assertEqual(app.grafana(), {"url": "https://g.example", "auto": False})
        self.assertEqual(self.asked, [])
