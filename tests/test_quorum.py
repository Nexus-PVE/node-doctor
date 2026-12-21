"""0.9.2 quorum watch: confirmed changes are recorded and alerted once, nothing else is."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from nodedoctor import alerts, checks, collect, quorum
from nodedoctor import server as _srv
from nodedoctor.store import Store
from tests.test_checks import CFG, fake_fetch, up

_srv.App.CONFIRM_WAIT = 0


def core(at, agree=3, missing=0, fail_at=2, h="a1b2c3", nodes=8, inter=True):
    q = {"agree": agree, "missing": missing, "disagree": 0, "delayed": 0, "fail_at": fail_at}
    if h:
        q["hash"] = h
    return {"at": at, "quorum": q, "network": {"nodes": nodes, "intersection": inter}}


class WatchTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "quorum.json"
        self.now = [1000.0]
        self.w = quorum.Watch(self.path, clock=lambda: self.now[0])

    def test_first_reading_is_the_baseline(self):
        self.assertEqual(self.w.observe(core(1)), [])
        self.assertEqual(self.w.view(), {"since": 1000.0, "events": []})

    def test_missing_validators_are_not_a_change(self):
        self.w.observe(core(1))
        for at in (2, 3, 4):
            self.assertEqual(self.w.observe(core(at, agree=1, missing=2)), [])

    def test_change_needs_two_separate_readings(self):
        self.w.observe(core(1))
        new = dict(agree=4, fail_at=3, h="ffff00")
        self.assertEqual(self.w.observe(core(2, **new)), [])
        self.assertEqual(self.w.observe(core(2, **new)), [])      # the same helper reading again
        got = self.w.observe(core(3, **new))
        self.assertEqual(got, [{"t": 1000.0, "kind": "set", "old": {"total": 3, "fail_at": 2},
                                "new": {"total": 4, "fail_at": 3}}])
        self.assertEqual(self.w.observe(core(4, **new)), [])      # told once

    def test_a_blip_is_forgotten(self):
        self.w.observe(core(1))
        self.w.observe(core(2, inter=False))
        self.w.observe(core(3))
        self.assertEqual(self.w.observe(core(4, inter=False)), [])
        self.assertEqual([e["kind"] for e in self.w.observe(core(5, inter=False))], ["split"])
        self.w.observe(core(6))
        self.assertEqual([e["kind"] for e in self.w.observe(core(7))], ["joined"])

    def test_same_size_other_validators(self):
        self.w.observe(core(1))
        self.w.observe(core(2, h="999999"))
        e = self.w.observe(core(3, h="999999"))[0]
        self.assertEqual((e["kind"], e["old"]), ("set", e["new"]))

    def test_value_no_longer_reported_is_not_a_change(self):
        self.w.observe(core(1))
        for at in (2, 3, 4):
            self.assertEqual(self.w.observe(dict(core(at, h=None), network={})), [])
        self.assertEqual(self.w.observe({"error": "x"}), [])
        self.assertEqual(self.w.observe(None), [])
        self.w.observe(core(5, h="bbbbbb"))                       # the remembered hash is still compared
        self.assertEqual(len(self.w.observe(core(6, h="bbbbbb"))), 1)

    def test_wider_quorum_size_is_listed(self):
        self.w.observe(core(1))
        self.w.observe(core(2, nodes=9))
        self.assertEqual(self.w.observe(core(3, nodes=9)), [{"t": 1000.0, "kind": "nodes", "old": 8, "new": 9}])

    def test_survives_restart_private_file_and_bad_file(self):
        self.w.observe(core(1))
        self.w.observe(core(2, nodes=9))
        self.w.observe(core(3, nodes=9))
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertNotIn("node_id", self.path.read_text())
        again = quorum.Watch(self.path)
        self.assertEqual(len(again.view()["events"]), 1)
        self.assertEqual(again.observe(core(4, nodes=9)), [])
        self.path.write_text("{not json")
        self.assertEqual(quorum.Watch(self.path).view()["events"], [])

    def test_events_from_elsewhere_are_cleaned(self):
        got = quorum.clean_events([{"t": 5, "kind": "split", "x": "<b>"}, {"t": "5", "kind": "split"},
                                   {"t": 5, "kind": "evil"}, {"t": 5, "kind": "nodes", "old": "7", "new": 8},
                                   {"t": 6, "kind": "set", "old": {"total": 3}, "new": {"total": 4, "fail_at": "2"}}, 7])
        self.assertEqual(got, [{"t": 5.0, "kind": "split"},
                               {"t": 6.0, "kind": "set", "old": {"total": 3, "fail_at": None}, "new": {"total": 4, "fail_at": None}}])


class AlertTest(unittest.TestCase):
    def alerter(self, lang="en", url="https://ntfy.sh/x"):
        self.sent = []
        return alerts.Alerter(url, sender=lambda u, title, text, level: self.sent.append((title, text, level)) or True,
                              name="n1", lang=lang)

    def test_set_change(self):
        a = self.alerter()
        text = a.quorum_change({"kind": "set", "old": {"total": 3, "fail_at": 2}, "new": {"total": 4, "fail_at": 3}})
        self.assertIn("3 validators (stops if 2 fail), now 4 validators (stops if 3 fail)", text)
        self.assertEqual(self.sent[0][2], "info")
        text = a.quorum_change({"kind": "set", "old": {"total": 3, "fail_at": None}, "new": {"total": 3, "fail_at": None}})
        self.assertIn("other validators, still 3 validators", text)

    def test_split_joined_and_quiet_kinds(self):
        a = self.alerter("vi")
        a.quorum_change({"kind": "split"})
        a.quorum_change({"kind": "joined"})
        self.assertEqual([s[2] for s in self.sent], ["problem", "ok"])
        self.assertIn("không còn giao nhau", self.sent[0][0])
        self.assertIsNone(a.quorum_change({"kind": "nodes", "old": 7, "new": 8}))
        self.assertIsNone(self.alerter(url="").quorum_change({"kind": "split"}))
        self.assertEqual(len(self.sent), 0)

    def test_both_languages_have_every_text(self):
        self.assertEqual(set(alerts.TEXT["en"]), set(alerts.TEXT["vi"]))


class AppTest(unittest.TestCase):
    def make(self, **cfg):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        base = dict(CFG, interval=60, ai_base_url="", ai_model="", data_dir=self.dir.name)
        base.update(cfg)
        app = _srv.App(base, Store(str(Path(self.dir.name) / "t.db")), fake_fetch(), up)
        self.sent = []
        app.alerter.url = "https://ntfy.sh/x"
        app.alerter.sender = lambda u, title, text, level: self.sent.append(title) or True
        return app

    def test_alert_once_and_quiet_in_maintenance(self):
        app = self.make()
        app._quorum_watch({"core": core(1)})
        app._quorum_watch({"core": core(2, inter=False)})
        app._quorum_watch({"core": core(3, inter=False)})
        app._quorum_watch({"core": core(4, inter=False)})
        self.assertEqual(len(self.sent), 1)
        app._quorum_watch({"core": core(5)}, quiet=True)
        events = app._quorum_watch({"core": core(6)}, quiet=True)
        self.assertEqual([e["kind"] for e in events], ["joined"])
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(len(app.quorum_view()["events"]), 2)
        self.assertEqual(app.agent_payload()["quorum"], app.quorum.view())

    def test_copy_shows_the_nodes_list(self):
        app = self.make(agent_url="http://node:8090", remote_token="t")
        app._remote = lambda: {"quorum": {"since": 50, "events": [{"t": 60, "kind": "split"}, {"t": 61, "kind": "bad"}]}}
        self.assertEqual(app.quorum_view(), {"since": 50, "events": [{"t": 60.0, "kind": "split"}]})
        app._remote = lambda: {"version": "0.9.1"}               # older node: this copy's own list
        self.assertEqual(app.quorum_view(), app.quorum.view())

    def test_hash_is_collected_but_not_shown(self):
        info = {"info": {"quorum": {"qset": {"agree": 3, "missing": 0, "disagree": 0, "delayed": 0, "fail_at": 2,
                                             "hash": "A1B2C3", "validators": ["GSECRETNODEID"]}}}}
        got = collect.summarise_core(info, {})
        self.assertEqual(got["quorum"]["hash"], "a1b2c3")
        self.assertNotIn("GSECRETNODEID", json.dumps(got))
        bad = collect.summarise_core({"info": {"quorum": {"qset": {"agree": 3, "hash": "<script>"}}}}, {})
        self.assertNotIn("hash", bad["quorum"])
        view = checks.network_view({"_embedded": {"records": []}}, None, got)
        self.assertNotIn("hash", view["core"]["quorum"])


if __name__ == "__main__":
    unittest.main()
