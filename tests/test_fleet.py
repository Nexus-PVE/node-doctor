import os
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path

import nodedoctor.server as _srv
_srv.App.CONFIRM_WAIT = 0
from nodedoctor import fleet, server
from nodedoctor.store import Store

from test_checks import CFG, fake_fetch, up

TOKEN = "t" * 32


class FleetTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = self.tmp.name

    def test_add_remove_and_token_kept_private(self):
        pub = fleet.change(self.dir, {"add": {"name": "backup", "address": "192.168.1.21", "token": TOKEN}})
        self.assertEqual(pub, [{"name": "backup", "url": "http://192.168.1.21:18432", "token_end": "tttt"}])
        self.assertEqual(os.stat(Path(self.dir) / "nodes.json").st_mode & 0o777, 0o600)
        with self.assertRaises(ValueError):
            fleet.change(self.dir, {"add": {"name": "again", "address": "192.168.1.21", "token": TOKEN}})
        with self.assertRaises(ValueError):
            fleet.change(self.dir, {"add": {"name": "x", "address": "192.168.1.22", "token": "short"}})
        with self.assertRaises(ValueError):
            fleet.change(self.dir, {"add": {"name": "x", "address": "not a host!", "token": TOKEN}})
        self.assertEqual(fleet.change(self.dir, {"remove": 0}), [])
        with self.assertRaises(ValueError):
            fleet.change(self.dir, {"remove": 0})

    def test_fetch_all_reports_each_node(self):
        nodes = [{"name": "a", "url": "http://a:18432", "token": TOKEN},
                 {"name": "b", "url": "http://b:18432", "token": TOKEN},
                 {"name": "c", "url": "http://c:18432", "token": TOKEN}]

        def fetch(url, token, timeout):
            self.assertEqual(token, TOKEN)
            if url.startswith("http://a"):
                return {"score": 100, "level": "ok", "lag": 0, "secret": "never copied"}
            if url.startswith("http://b"):
                raise urllib.error.HTTPError(url, 401, "no", {}, None)
            raise OSError("down")

        out = fleet.fetch_all(nodes, fetch, 1)
        self.assertTrue(out[0]["ok"])
        self.assertEqual(out[0]["score"], 100)
        self.assertNotIn("secret", out[0])
        self.assertNotIn("token", out[0])
        self.assertIn("refused the token", out[1]["error"])
        self.assertIn("Can't reach", out[2]["error"])

    def test_app_summary_and_nodes_view(self):
        cfg = dict(CFG, interval=60, ai_base_url="", ai_model="", port_scan=False, data_dir=self.dir, node_name="main")
        app = server.App(cfg, Store(str(Path(self.dir) / "s.db")), fake_fetch(), up,
                         agent_fetch=lambda url, token, timeout: {"score": 70, "level": "warn"})
        app.check_once()
        s = app.summary()
        self.assertIn(s["level"], ("ok", "warn", "fail"))
        self.assertEqual(s["node_name"], "main")
        fleet.change(self.dir, {"add": {"name": "b", "address": "192.168.1.30", "token": TOKEN}})
        app._nodes_cache = None
        v = app.nodes_view()
        self.assertEqual([n["name"] for n in v["nodes"]], ["main", "b"])
        self.assertTrue(v["nodes"][0]["self"])
        self.assertEqual(v["nodes"][1]["score"], 70)
        self.assertNotIn(TOKEN, str(v))


if __name__ == "__main__":
    unittest.main()
