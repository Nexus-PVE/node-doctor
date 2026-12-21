"""0.9.1 resource trends: readings are kept, summarised and served, also through an agent."""
from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path

from nodedoctor import server as _srv
from nodedoctor.store import Store
from tests.test_checks import CFG, fake_fetch, up

_srv.App.CONFIRM_WAIT = 0


def host(load=1.0, mem=50.0, swap=10.0):
    return {"load": [load, 0.0, 0.0], "mem_used_pct": mem, "swap_used_pct": swap, "cpus": 4}


class StoreResources(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.dir.name) / "t.db")

    def tearDown(self):
        self.dir.cleanup()

    def test_one_reading_per_five_minutes(self):
        now = time.time()
        self.assertTrue(self.store.add_resources(host(), {"cpu_pct": 20, "mem_pct": 60}, now=now - 400))
        self.assertFalse(self.store.add_resources(host(), None, now=now - 200))
        self.assertTrue(self.store.add_resources(host(load=3.0), None, now=now))
        out = self.store.resources(24, now=now)
        self.assertEqual(len(out["series"]), 2)
        self.assertEqual(out["summary"]["load"], {"avg": 2.0, "max": 3.0, "now": 3.0})
        self.assertEqual(out["summary"]["ccpu"]["now"], 20.0)      # the container was missing once
        self.assertIsNone(out["series"][-1]["ccpu"])

    def test_nothing_to_record(self):
        self.assertFalse(self.store.add_resources(None, None))
        self.assertFalse(self.store.add_resources({"load": "x", "mem_used_pct": True}, {}))
        out = self.store.resources(24)
        self.assertEqual((out["series"], out["summary"], out["per_day"]), ([], {}, {}))

    def test_week_is_averaged_into_steps_and_old_rows_go(self):
        now = time.time()
        for i in range(9 * 288, 0, -1):
            self.store.add_resources(host(mem=40 + (i % 7)), None, now=now - i * 300, every=0)
        day, week = self.store.resources(24, now=now), self.store.resources(168, now=now)
        self.assertEqual(day["hours"], 24)
        self.assertLessEqual(len(week["series"]), 288)
        self.assertGreater(len(week["series"]), 200)
        self.assertLessEqual(week["span_s"], 7 * 86400)
        self.assertEqual(self.store.resources(9999, now=now)["hours"], 168)   # only 24 or 168
        self.store.add_resources(host(), None, now=now)
        oldest = self.store._db.execute("SELECT MIN(t) FROM resources").fetchone()[0]
        self.assertGreaterEqual(oldest, now - 7 * 86400 - 1)

    def test_memory_growth_needs_two_days(self):
        now = time.time()
        for i in range(288, 0, -1):          # one day: no rate yet
            self.store.add_resources(host(mem=50 + (288 - i) * 0.01), None, now=now - i * 300, every=0)
        self.assertEqual(self.store.resources(168, now=now)["per_day"], {})
        self.store.clear()
        for i in range(3 * 288, 0, -1):      # three days, +2 points a day, swap flat
            self.store.add_resources(host(mem=50 + (3 * 288 - i) * 2 / 288, swap=10), None, now=now - i * 300, every=0)
        per_day = self.store.resources(168, now=now)["per_day"]
        self.assertAlmostEqual(per_day["mem"], 2.0, places=1)
        self.assertAlmostEqual(per_day["swap"], 0.0, places=2)


class View(unittest.TestCase):
    def make(self, **cfg):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        base = dict(CFG, interval=60, ai_base_url="", ai_model="", data_dir=self.dir.name)
        base.update(cfg)
        return _srv.App(base, Store(str(Path(self.dir.name) / "t.db")), fake_fetch(), up)

    def test_local_view(self):
        app = self.make(node_name="n1")
        app.host = lambda: host()
        app.store.add_resources(host(), None)
        out = app.resources_view(24)
        self.assertEqual((out["cpus"], out["node_name"], len(out["series"])), (4, "n1", 1))
        self.assertNotIn("error", out)

    def test_agent_readings_are_cleaned(self):
        app = self.make(agent_url="http://node:8090", remote_token="t")
        seen = []

        def fetch(url, token, timeout):
            seen.append(url)
            return {"series": [{"t": 5, "load": 1.5, "mem": "<b>", "x": 1}, "junk", {"load": 2}],
                    "summary": {"load": {"avg": 1.5, "max": 2, "now": "bad"}, "evil": {"avg": 1}},
                    "per_day": {"mem": 1.2, "other": 9}, "span_s": 600, "node_name": "<script>"}
        app.agent_fetch = fetch
        out = app.resources_view(168)
        self.assertTrue(any(u.endswith("/api/agent/resources?hours=168") for u in seen))
        self.assertEqual(out["series"], [{"t": 5, "load": 1.5, "mem": None, "swap": None, "ccpu": None, "cmem": None}])
        self.assertEqual(out["summary"], {"load": {"avg": 1.5, "max": 2, "now": None}})
        self.assertEqual(out["per_day"], {"mem": 1.2})
        self.assertNotEqual(out["node_name"], "<script>")

    def test_older_agent_says_what_to_do(self):
        app = self.make(agent_url="http://node:8090", remote_token="t")

        def fetch(url, token, timeout):
            raise OSError("404")
        app.agent_fetch = fetch
        out = app.resources_view(24)
        self.assertEqual(out["series"], [])
        self.assertIn("0.9.1", out["error"])

    def test_copy_behind_an_agent_keeps_no_readings_of_its_own(self):
        src = Path(_srv.__file__).read_text()
        self.assertIn('if not self.cfg.get("agent_url"):', src)


if __name__ == "__main__":
    unittest.main()
