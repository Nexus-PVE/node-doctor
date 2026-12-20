import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DASH = ROOT / "grafana" / "linux-node-doctor.json"
METRICS = (ROOT / "nodedoctor" / "metrics.py").read_text()


class GrafanaDashboardTest(unittest.TestCase):
    def setUp(self):
        self.dash = json.loads(DASH.read_text())
        self.panels = [p for p in self.dash["panels"] if p["type"] != "row"]

    def test_basics(self):
        self.assertEqual(self.dash["uid"], "linux-node-doctor")
        names = [v["name"] for v in self.dash["templating"]["list"]]
        self.assertEqual(names, ["datasource", "instance"])
        self.assertGreaterEqual(len(self.panels), 20)

    def test_every_panel_uses_the_chosen_datasource(self):
        for p in self.panels:
            self.assertEqual(p["datasource"]["uid"], "${datasource}", p["title"])
            for t in p["targets"]:
                self.assertEqual(t["datasource"]["uid"], "${datasource}", p["title"])
                self.assertIn('instance=~"$instance"', t["expr"], p["title"])

    def test_every_metric_exists(self):
        exprs = " ".join(t["expr"] for p in self.panels for t in p["targets"])
        used = set(re.findall(r"node_doctor_([a-z0-9_]+)", exprs))
        used.add("info")  # instance variable query
        for name in sorted(used):
            self.assertRegex(METRICS, r'(metric\("%s"|node_doctor_%s\b)' % (name, name), name)

    def test_panels_do_not_overlap(self):
        cells = set()
        for p in self.dash["panels"]:
            g = p["gridPos"]
            self.assertLessEqual(g["x"] + g["w"], 24, p["title"])
            for x in range(g["x"], g["x"] + g["w"]):
                for y in range(g["y"], g["y"] + g["h"]):
                    self.assertNotIn((x, y), cells, p["title"])
                    cells.add((x, y))


if __name__ == "__main__":
    unittest.main()
