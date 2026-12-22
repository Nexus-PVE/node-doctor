import json
import os
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import nodedoctor.server as _srv
_srv.App.CONFIRM_WAIT = 0
from nodedoctor import checks, collect, doctor, server, settings, system
from nodedoctor.store import Store

from test_checks import CFG, fake_fetch, up

INSPECT = [{
    "Config": {"Image": "pinetwork/pi-node-docker:organization-mainnet-v1.0-p28.0.1"},
    "State": {"Status": "running", "StartedAt": "2026-12-17T02:10:00Z", "OOMKilled": False, "ExitCode": 0},
    "RestartCount": 1,
    "Mounts": [{"Type": "volume", "Source": "/var/lib/docker/volumes/mainnet/_data"}],
}]


class FakeRunner:
    def __init__(self, state="running", ufw="Status: active\n\nTo Action From\n31400:31409/tcp ALLOW Anywhere\n"):
        self.calls = []
        self.state, self.ufw = state, ufw

    def __call__(self, argv):
        self.calls.append(argv)
        if argv[:2] == ["docker", "ps"]:
            return "portainer\tportainer/portainer-ce\nmainnet\tpinetwork/pi-node-docker:org-mainnet\n"
        if argv[:2] == ["docker", "inspect"]:
            d = json.loads(json.dumps(INSPECT))
            d[0]["State"]["Status"] = self.state
            return json.dumps(d)
        if argv[:2] == ["docker", "stats"]:
            return json.dumps({"CPUPerc": "18.40%", "MemPerc": "67.90%", "MemUsage": "10.6GiB / 15.6GiB"})
        if argv[:2] == ["docker", "logs"]:
            return "ok\nERROR db busy\nwarning x\nfatal: y\npanicked? no\n"
        if argv[0] == "timedatectl":
            return "NTP=yes\nNTPSynchronized=yes\n"
        if argv[0] == "ufw":
            return self.ufw
        raise OSError("unexpected " + " ".join(argv))


READ_ONLY = {("docker", "ps"), ("docker", "inspect"), ("docker", "stats"), ("docker", "logs"),
             ("timedatectl", "show"), ("ufw", "status")}


class CollectTest(unittest.TestCase):
    def test_collect_finds_container_and_counts_errors_only(self):
        r = FakeRunner()
        with unittest.mock.patch("shutil.which", return_value="/usr/sbin/ufw"):
            f = collect.collect(r, now=1000.0)
        c = f["container"]
        self.assertEqual(c["name"], "mainnet")
        self.assertEqual(c["state"], "running")
        self.assertEqual(c["errors_10m"], 2)  # ERROR and fatal; log text is not kept
        self.assertNotIn("db busy", json.dumps(f))
        self.assertEqual(c["cpu_pct"], 18.4)
        self.assertTrue(f["clock"]["synced"])
        self.assertTrue(f["firewall"]["node_ports_allowed"])

    def test_only_read_only_commands(self):
        r = FakeRunner()
        with unittest.mock.patch("shutil.which", return_value="/usr/sbin/ufw"):
            collect.collect(r)
        execs = [a for a in r.calls if a[:2] == ["docker", "exec"]]
        for argv in r.calls:
            if argv not in execs:
                self.assertIn(tuple(argv[:2]), READ_ONLY, argv)
        # The only things ever run inside the node container: four fixed read-only GETs
        # and the process list.
        allowed = [f"http://127.0.0.1:11626/{p}" for p in ("info", "peers", "upgrades?mode=get", "metrics")]
        for argv in execs:
            if argv[3:] == ["supervisorctl", "status"]:
                continue
            self.assertEqual(argv[3:7], ["curl", "-s", "-m", "3"])
            self.assertIn(argv[7], allowed)
            self.assertEqual(len(argv), 8)

    def test_no_docker(self):
        def runner(argv):
            raise OSError("no docker")
        f = collect.collect(runner)
        self.assertIn("error", f["container"])
        self.assertEqual(f["clock"], {"synced": None})

    def test_disk_dedup(self):
        st = SimpleNamespace(f_blocks=100, f_bavail=40, f_frsize=1000)
        d = collect.disk_facts(["/", "/var"], statvfs=lambda p: st)
        self.assertEqual(len(d), 1)
        self.assertEqual(d[0]["used_pct"], 60.0)

    def test_peer_connections_from_proc(self):
        hdr = "  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid\n"
        rows = [
            "0: 0100007F:7A6A 00000000:0000 0A 0",       # listening on 31338: ignored
            "1: 0A000002:7A6A 05060708:C350 01 0",       # local 31338 (0x7A6A) -> no
            "2: 0A000002:7AAA 05060708:C350 01 0",       # local 31402 (0x7AAA) -> incoming
            "3: 0A000002:7AAA 05060709:C351 01 0",       # incoming
            "4: 0A000002:9C40 0506070A:7AAA 01 0",       # remote 31402 -> outgoing
            "5: 0A000002:9C41 0506070B:2D69 01 0",       # remote 11625 -> outgoing
            "6: 0A000002:9C42 0506070C:7AAA 06 0",       # TIME_WAIT: ignored
            "7: 0A000002:2D6A 0506070D:C352 01 0",       # local 11626 admin: ignored
        ]
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(f"{d}/42/net")
            Path(d, "42/net/tcp").write_text(hdr + "\n".join(rows) + "\n")
            got = collect.peer_connections(42, proc=d)
            self.assertEqual(got, {"peers_in": 2, "peers_out": 2})
            self.assertEqual(collect.peer_connections(43, proc=d), {})

    def test_peers_check(self):
        c = {x.id: x for x in system.system_checks(facts(container={"name": "m", "state": "running", "peers_in": 0, "peers_out": 7}))}
        self.assertEqual(c["peers"].status, "warn")
        c = {x.id: x for x in system.system_checks(facts(container={"name": "m", "state": "running", "peers_in": 21, "peers_out": 7}))}
        self.assertEqual(c["peers"].status, "ok")
        self.assertIn("21 incoming", c["peers"].detail)

    def test_write_atomic_world_readable(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "facts.json")
            collect.write_atomic(p, {"a": 1})
            self.assertEqual(json.load(open(p)), {"a": 1})
            self.assertEqual(os.stat(p).st_mode & 0o777, 0o644)


def facts(**over):
    f = {"collected_at": time.time(), "container": {"name": "mainnet", "state": "running", "restarts": 0},
         "disks": [{"path": "/", "total": 100e9, "free": 50e9, "used_pct": 50.0}],
         "clock": {"synced": True}}
    f.update(over)
    return f


class PiNodeStatusTest(unittest.TestCase):
    RAW = ("\x1b[1m Container Status\x1b[0m\nState: Synced!\nYour seed phrase is alpha beta\n"
           "Authenticated: 20 incoming, 7 outgoing\nPending: 0 incoming, 5 outgoing\n")

    def test_parsed_cleaned_and_secret_lines_hidden(self):
        pn = collect.pinode_facts(None, 1000.0, which=lambda n: "/usr/local/bin/pi-node",
                                  runner=lambda argv: self.RAW)
        self.assertNotIn("\x1b", pn["text"])
        self.assertNotIn("alpha", pn["text"])
        self.assertIn("[line hidden by Node Doctor]", pn["text"])
        self.assertEqual((pn["peers_in"], pn["peers_out"], pn["pending_out"]), (20, 7, 5))

    def test_not_installed_off_and_cached(self):
        self.assertIsNone(collect.pinode_facts(None, 1000.0, which=lambda n: None))
        prev = {"at": 900.0, "text": "old"}
        calls = []
        pn = collect.pinode_facts(prev, 1000.0, which=lambda n: "/x", runner=lambda a: calls.append(a) or "")
        self.assertEqual((pn, calls), (prev, []))
        with unittest.mock.patch.dict(os.environ, {"PINODE_STATUS": "off"}):
            self.assertIsNone(collect.pinode_facts(None, 1000.0, which=lambda n: "/x"))

    def test_peer_check_prefers_authenticated_counts(self):
        f = facts(container={"name": "m", "state": "running", "peers_in": 25, "peers_out": 16})
        f["pinode"] = {"at": f["collected_at"] - 60, "peers_in": 20, "peers_out": 7, "pending_out": 5}
        c = {x.id: x for x in system.system_checks(f)}
        self.assertEqual(c["peers"].detail, "20 incoming, 7 outgoing (5 more connecting).")
        f["pinode"]["at"] = f["collected_at"] - 3600   # stale report: fall back to TCP counts
        c = {x.id: x for x in system.system_checks(f)}
        self.assertTrue(c["peers"].detail.startswith("25 incoming"))


class CorePeersTest(unittest.TestCase):
    INFO = {"info": {"state": "Synced!", "peers": {"authenticated_count": 3, "pending_count": 1},
                     "quorum": {"node": "GSECRETID", "qset": {"agree": 3, "missing": 1, "disagree": 0,
                                                              "fail_at": 2, "hash": "abc", "phase": "EXTERNALIZE"}}}}
    PEERS = {"authenticated_peers": {
                 "inbound": [{"address": "203.0.113.7:31402", "elapsed": 100, "id": "GAAA", "latency": 90, "ver": "v28.0.1"},
                             {"address": "203.0.113.8:31402", "elapsed": 9000, "id": "GBBB", "latency": 300, "ver": "stellar-core 28.0.1 (abc)"}],
                 "outbound": [{"address": "198.51.100.9:31402", "elapsed": 50, "id": "GCCC", "latency": 120, "ver": "v28.0.0"}]},
             "pending_peers": {"inbound": None, "outbound": [{"address": "198.51.100.1:31402"}]}}

    UPGRADES = {"fee": {"nullopt": True}, "version": {"nullopt": True}, "time": "1970-01-01T00:00:00Z"}
    METRICS = {"metrics": {"ledger.ledger.close": {"type": "timer", "median": 10.7749, "99%": 21.5183},
                           "history.publish.success": {"count": 3448}, "history.publish.failure": {"count": 0},
                           "overlay.byte.read": {"1_min_rate": 105234.4}, "secret.thing": {"count": 1}}}

    def runner(self, calls):
        def run(argv):
            calls.append(argv)
            tail = argv[-1].rsplit("/", 1)[-1]
            return json.dumps({"info": self.INFO, "peers": self.PEERS, "upgrades?mode=get": self.UPGRADES,
                               "metrics": self.METRICS}[tail])
        return run

    def test_numbers_only_and_fixed_commands(self):
        calls = []
        c = collect.core_facts(self.runner(calls), "mainnet", None, 1000.0)
        self.assertEqual((c["peers_in"], c["peers_out"], c["pending"]), (2, 1, 1))
        self.assertEqual(c["versions"], [["v28.0.1", 2], ["v28.0.0", 1]])
        self.assertEqual((c["longest_s"], c["latency_ms"]), (9000, 120))
        self.assertEqual(c["quorum"], {"agree": 3, "missing": 1, "disagree": 0, "fail_at": 2,
                                       "phase": "EXTERNALIZE"})
        self.assertEqual((c["apply_ms"], c["apply_p99_ms"], c["publish_ok"], c["publish_fail"], c["bytes_in_s"]),
                         (10.8, 21.5, 3448, 0, 105234))
        self.assertIs(c["upgrade_pending"], False)
        dumped = json.dumps(c)
        for leak in ("203.0.113", "198.51.100", "GAAA", "GSECRETID", "abc", "secret"):
            self.assertNotIn(leak, dumped)
        self.assertEqual(calls, [["docker", "exec", "mainnet", "curl", "-s", "-m", "3", f"http://127.0.0.1:11626/{p}"]
                                 for p in ("info", "peers", "upgrades?mode=get", "metrics")])

    def test_extras_are_optional_and_network_summary(self):
        def run(argv):
            if argv[-1].endswith(("/info", "/peers")):
                return json.dumps(self.INFO if argv[-1].endswith("/info") else self.PEERS)
            return "not json"
        c = collect.core_facts(run, "mainnet", None, 1.0)
        self.assertNotIn("error", c)
        self.assertNotIn("apply_ms", c)
        info = {"info": {"protocol_version": 28, "ledger": {"version": 28, "maxSorobanTxSetSize": 1},
                         "quorum": {"qset": {"agree": 3, "lag_ms": 63},
                                    "transitive": {"node_count": 8, "intersection": True, "critical": None}}}}
        s = collect.summarise_core(info, {})
        self.assertEqual(s["network"], {"nodes": 8, "intersection": True})
        self.assertEqual((s["protocol"], s["contract_tx_max"], s["quorum"]["lag_ms"]), (28, 1, 63))
        self.assertTrue(collect.summarise_extra({"version": {"data": 29}}, None)["upgrade_pending"])

    def test_process_list(self):
        text = ("horizon                          RUNNING   pid 123, uptime 12 days, 17:29:46\n"
                "postgresql                       FATAL     Exited too quickly\n"
                "stellar-core                     RUNNING   pid 122, uptime 12 days, 17:29:46\n")
        calls = []
        p = collect.proc_facts(lambda a: (calls.append(a), text)[1], "mainnet")
        self.assertEqual(p, {"horizon": "RUNNING", "postgresql": "FATAL", "stellar-core": "RUNNING"})
        self.assertEqual(calls, [["docker", "exec", "mainnet", "supervisorctl", "status"]])
        self.assertIsNone(collect.proc_facts(lambda a: "", "mainnet"))
        def boom(a):
            raise OSError("x")
        self.assertIsNone(collect.proc_facts(boom, "mainnet"))

    def test_cached_off_and_failures(self):
        calls = []
        prev = {"at": 1000.0, "peers_in": 1}
        self.assertIs(collect.core_facts(self.runner(calls), "mainnet", prev, 1040.0), prev)
        self.assertEqual(calls, [])
        with unittest.mock.patch.dict(os.environ, {"CORE_PEERS": "off"}):
            self.assertIsNone(collect.core_facts(self.runner(calls), "mainnet", None, 1.0))
        self.assertIsNone(collect.core_facts(self.runner(calls), "", None, 1.0))
        for bad in (lambda a: "", lambda a: "[]", lambda a: "<html>"):
            self.assertIn("error", collect.core_facts(bad, "mainnet", None, 1.0))
        def boom(a):
            raise OSError("no curl")
        self.assertIn("error", collect.core_facts(boom, "mainnet", None, 1.0))
        odd = collect.summarise_core({"info": "x"}, {"authenticated_peers": {"inbound": "x", "outbound": [1, {"ver": 5}]}})
        self.assertEqual((odd["peers_in"], odd["peers_out"]), (0, 1))


class SystemChecksTest(unittest.TestCase):
    def by_id(self, f):
        return {c.id: c for c in system.system_checks(f)}

    def test_none_in_container_mode(self):
        self.assertEqual(system.system_checks(None), [])

    def test_healthy(self):
        c = self.by_id(facts())
        self.assertEqual({k: v.status for k, v in c.items()}, {"container": "ok", "disk": "ok", "clock": "ok"})

    def test_consensus_and_services(self):
        ok = self.by_id(facts(core={"quorum": {"agree": 3, "missing": 0, "delayed": 0, "disagree": 0,
                                                "fail_at": 2, "lag_ms": 63}},
                              procs={"horizon": "RUNNING", "postgresql": "RUNNING", "stellar-core": "RUNNING"}))
        self.assertEqual(ok["consensus"].status, "ok")
        self.assertEqual(ok["consensus"].detail, "3 of 3 validators agree, 63 ms behind.")
        self.assertIn("3 services up", ok["container"].detail)
        one = self.by_id(facts(core={"quorum": {"agree": 2, "missing": 1, "fail_at": 2}}))
        self.assertEqual(one["consensus"].status, "warn")
        self.assertIn("1 missing", one["consensus"].detail)
        two = self.by_id(facts(core={"quorum": {"agree": 1, "missing": 1, "disagree": 1, "fail_at": 2}}))
        self.assertEqual(two["consensus"].status, "fail")
        self.assertNotIn("consensus", self.by_id(facts(core={"error": "x"})))
        down = self.by_id(facts(procs={"horizon": "RUNNING", "postgresql": "FATAL", "stellar-core": "RUNNING"}))
        self.assertEqual(down["container"].status, "fail")
        self.assertIn("database is not running", down["container"].detail)

    def test_stopped_container_fails_and_scores(self):
        extra = system.system_checks(facts(container={"name": "mainnet", "state": "exited", "oom_killed": True}))
        self.assertEqual(extra[0].status, "fail")
        self.assertIn("out of memory", extra[0].detail)
        rep = checks.run_checks(dict(CFG, port_scan=False), fake_fetch(), up, extra=extra)
        self.assertEqual(rep.level, "fail")
        self.assertLess(rep.score, 100)

    def test_disk_thresholds(self):
        self.assertEqual(self.by_id(facts(disks=[{"path": "/", "used_pct": 90, "free": 1e9}]))["disk"].status, "warn")
        self.assertEqual(self.by_id(facts(disks=[{"path": "/", "used_pct": 97, "free": 1e9}]))["disk"].status, "fail")

    def test_clock_unsynced_warns(self):
        self.assertEqual(self.by_id(facts(clock={"synced": False}))["clock"].status, "warn")

    def test_stale_facts(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(facts(collected_at=time.time() - 900), f)
        try:
            loaded = system.load_facts(f.name)
            self.assertTrue(loaded["stale"])
            self.assertEqual(system.system_checks(loaded)[0].status, "unknown")
        finally:
            os.unlink(f.name)

    def test_host_stats_from_proc(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "loadavg").write_text("0.50 0.40 0.30 1/200 999\n")
            Path(d, "uptime").write_text("12345.6 100.0\n")
            Path(d, "meminfo").write_text("MemTotal: 1000 kB\nMemAvailable: 250 kB\nSwapTotal: 100 kB\nSwapFree: 50 kB\n")
            h = system.host_stats(d)
        self.assertEqual(h["load"], [0.5, 0.4, 0.3])
        self.assertEqual(h["mem_used_pct"], 75.0)
        self.assertEqual(h["swap_used_pct"], 50.0)
        self.assertEqual(h["uptime_s"], 12345)

    def test_rules_have_linux_steps(self):
        rep = {"score": 40, "checks": [{"id": "container", "label": "Node container", "status": "fail", "detail": ""}]}
        d = doctor.rule_diagnosis(rep)
        self.assertTrue(any("docker start" in s for s in d["steps"]))


class FastIntervalTest(unittest.TestCase):
    """CHECK_INTERVAL 1 s: the public API is asked at most every 10 s, history every 15 s."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_public_cached_and_samples_thinned(self):
        calls = []
        inner = fake_fetch()

        def counting(url, timeout):
            calls.append(url)
            return inner(url, timeout)

        cfg = dict(CFG, interval=1, ai_base_url="", ai_model="", port_scan=False)
        store = Store(str(Path(self.tmp.name) / "f.db"))
        app = server.App(cfg, store, counting, up)
        for _ in range(5):
            r = app.check_once()
        pub = [u for u in calls if u.startswith(CFG["public_url"])]
        self.assertEqual(len(pub), len(set(pub)))          # each public URL fetched once
        self.assertEqual(len(store.history()), 1)          # one stored sample, not five
        self.assertEqual(app.status()["report"]["checked_at"], r["checked_at"])  # newest shown

    def test_level_change_is_always_stored(self):
        cfg = dict(CFG, interval=1, ai_base_url="", ai_model="", port_scan=False)
        store = Store(str(Path(self.tmp.name) / "g.db"))
        inner, down = fake_fetch(), []

        def fetch(url, timeout):
            if down and url.startswith(CFG["horizon_url"]):
                raise OSError("refused")               # node API stops answering
            return inner(url, timeout)

        app = server.App(cfg, store, fetch, up)
        app.check_once()
        down.append(1)
        app.check_once()
        self.assertEqual(len(store.history()), 2)

    def test_interval_setting_accepts_3(self):
        from nodedoctor import settings
        self.assertEqual(settings.validate({"CHECK_INTERVAL": "3"}, {})["CHECK_INTERVAL"], "3")


class FetchLatestTest(unittest.TestCase):
    def test_api_first_then_raw(self):
        seen = []

        class Resp:
            def __init__(self, body): self.body = body
            def read(self, n): return self.body
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def fake_open(req, timeout):
            seen.append((req.full_url, req.get_header("Accept")))
            if "api.github.com" in req.full_url:
                raise OSError("rate limited")
            return Resp(b"9.9.9\n")

        with unittest.mock.patch("urllib.request.urlopen", fake_open):
            self.assertEqual(server.fetch_latest(), "9.9.9")
        self.assertIn("api.github.com", seen[0][0])
        self.assertEqual(seen[0][1], "application/vnd.github.raw+json")
        self.assertIn("raw.githubusercontent.com", seen[1][0])


class OsInfoTest(unittest.TestCase):
    def _info(self, text):
        with tempfile.NamedTemporaryFile("w", delete=False) as f:
            f.write(text)
        self.addCleanup(os.unlink, f.name)
        return system.os_info(f.name)

    def test_debian(self):
        i = self._info('PRETTY_NAME="Debian GNU/Linux 13 (trixie)"\nNAME="Debian GNU/Linux"\nVERSION_ID="13"\n')
        self.assertEqual(i["os"], "Debian 13")
        self.assertTrue(i["kernel"])

    def test_ubuntu_and_arch(self):
        self.assertEqual(self._info('NAME="Ubuntu"\nVERSION_ID="24.04"\n')["os"], "Ubuntu 24.04")
        self.assertEqual(self._info('NAME="Arch Linux"\nPRETTY_NAME="Arch Linux"\n')["os"], "Arch Linux")

    def test_missing_file(self):
        i = system.os_info("/nonexistent/os-release")
        self.assertNotIn("os", i)


class PortScanTest(unittest.TestCase):
    def test_scan_range(self):
        ports = checks.scan_ports("node", lambda h, p, t: p == 31402, 1)
        self.assertEqual(len(ports), 10)
        self.assertTrue(ports["31402"])
        self.assertFalse(ports["31400"])


TOKEN = "t" * 32


class AgentTest(unittest.TestCase):
    """Linux node serves facts with a token; Pi Desktop app reads them."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        fpath = str(Path(self.tmp.name) / "facts.json")
        collect.write_atomic(fpath, facts(container={"name": "mainnet", "state": "running", "restarts": 0,
                                                     "data_mounts": ["/srv/secret-path"]}))
        cfg = dict(CFG, interval=60, ai_base_url="", ai_model="", facts_file=fpath, agent_token=TOKEN)
        self.node_app = server.App(cfg, Store(str(Path(self.tmp.name) / "n.db")), fake_fetch(), up)
        self.asrv = server.ThreadingHTTPServer(("127.0.0.1", 0), server.make_agent_handler(self.node_app))
        threading.Thread(target=self.asrv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.asrv.server_address[1]}"

    def tearDown(self):
        self.asrv.shutdown()
        self.tmp.cleanup()

    def test_token_required(self):
        for tok in ("", "wrong"):
            with self.assertRaises(urllib.error.HTTPError) as cm:
                server.fetch_agent(self.url + "/api/agent/facts", tok, 2)
            self.assertEqual(cm.exception.code, 401)

    def test_only_facts_path(self):
        with self.assertRaises(urllib.error.HTTPError) as cm:
            server.fetch_agent(self.url + "/api/status", TOKEN, 2)
        self.assertEqual(cm.exception.code, 404)

    def test_payload_hides_mount_paths(self):
        data = server.fetch_agent(self.url + "/api/agent/facts", TOKEN, 2)
        self.assertEqual(data["facts"]["container"]["name"], "mainnet")
        self.assertNotIn("secret-path", json.dumps(data))
        self.assertIn("load", data["host"])

    def test_remote_dashboard_uses_agent(self):
        cfg = dict(CFG, interval=60, ai_base_url="", ai_model="", port_scan=False,
                   agent_url=self.url, remote_token=TOKEN)
        app = server.App(cfg, Store(str(Path(self.tmp.name) / "r.db")), fake_fetch(), up)
        s = app.status()
        self.assertEqual(s["mode"], "remote")
        self.assertIn("load", s["host"])
        ids = {c["id"]: c["status"] for c in s["report"]["checks"]}
        self.assertEqual(ids["container"], "ok")

    def test_update_through_agent(self):
        """Pi Desktop's button asks the node's own update service; the token is required."""
        req = urllib.request.Request(self.url + "/api/agent/update", data=b"{}", method="POST")
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(cm.exception.code, 401)
        cfg = dict(CFG, interval=60, ai_base_url="", ai_model="", port_scan=False,
                   agent_url=self.url, remote_token=TOKEN, data_dir=self.tmp.name)
        app = server.App(cfg, Store(str(Path(self.tmp.name) / "u.db")), fake_fetch(), up)
        app.latest_fetch = lambda: "9.9.9"
        # Node without the update service (for example a Docker install): refused, nothing written.
        self.node_app.cfg["data_dir"] = str(Path(self.tmp.name) / "node")
        Path(self.node_app.cfg["data_dir"]).mkdir()
        self.node_app.update_unit = str(Path(self.tmp.name) / "none")
        self.assertFalse(app.update_info()["can_update"])
        with self.assertRaises(PermissionError):
            app.request_update()
        unit = Path(self.tmp.name) / "node-doctor-update.path"
        unit.write_text("")
        self.node_app.update_unit = str(unit)
        app._remote_cache = None
        u = app.update_info()
        self.assertTrue(u["can_update"] and u["agent_newer"] and not u["pending"])
        self.assertTrue(app.request_update()["pending"])
        self.assertTrue((Path(self.node_app.cfg["data_dir"]) / "update-request").exists())
        # Nothing is written on the Pi Desktop side.
        self.assertFalse((Path(self.tmp.name) / "update-request").exists())

    def test_old_agent_gives_a_clear_message(self):
        cfg = dict(CFG, interval=60, ai_base_url="", ai_model="", agent_url=self.url, remote_token=TOKEN)
        app = server.App(cfg, Store(str(Path(self.tmp.name) / "o.db")), fake_fetch(), up)
        err = urllib.error.HTTPError(self.url, 404, "nf", {}, None)
        app.agent_fetch = unittest.mock.Mock(side_effect=err)
        with self.assertRaises(PermissionError) as cm:
            app.request_update()
        self.assertIn("sudo node-doctor update", str(cm.exception))

    def test_remote_agent_down_is_unknown(self):
        cfg = dict(CFG, interval=60, ai_base_url="", ai_model="", port_scan=False,
                   agent_url="http://127.0.0.1:9", remote_token=TOKEN, timeout=1)
        app = server.App(cfg, Store(str(Path(self.tmp.name) / "d.db")), fake_fetch(), up)
        ids = {c["id"]: c for c in app.check_once()["checks"]}
        self.assertEqual(ids["container"]["status"], "unknown")
        self.assertEqual(ids["sync"]["status"], "ok")


class SelfUpdateTest(unittest.TestCase):
    """The container copy downloads newer app code into its data volume."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def tarball(self, version, extra=()):
        import io
        import tarfile
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tf:
            files = [("node-doctor-main/nodedoctor/server.py", f'VERSION = "{version}"\n'.encode()),
                     ("node-doctor-main/nodedoctor/static/app.js", b"//"),
                     ("node-doctor-main/linux/install.sh", b"#!/bin/sh\n"),
                     ("node-doctor-main/README.md", b"x")]
            for name, body in files:
                ti = tarfile.TarInfo(name)
                ti.size = len(body)
                tf.addfile(ti, io.BytesIO(body))
            for ti in extra:
                tf.addfile(ti, io.BytesIO(b"x" * ti.size))
        return buf.getvalue()

    def test_installs_only_app_files_of_a_newer_version(self):
        from nodedoctor import selfupdate as su
        new = su.install(self.data, "0.3.3", lambda: self.tarball("0.4.0"))
        self.assertEqual(new, "0.4.0")
        root = su.current(self.data)
        self.assertTrue(root.endswith("v0.4.0"))
        self.assertTrue((Path(root) / "nodedoctor" / "static" / "app.js").exists())
        self.assertFalse((Path(root) / "linux").exists())
        self.assertFalse((Path(root) / "README.md").exists())
        for same_or_older in ("0.3.3", "0.3.0", "junk"):
            with self.assertRaises(ValueError):
                su.install(self.data, "0.4.0", lambda v=same_or_older: self.tarball(v))
        self.assertTrue(su.current(self.data).endswith("v0.4.0"))      # untouched by refusals

    def test_refuses_odd_archives(self):
        import tarfile
        from nodedoctor import selfupdate as su
        bad = tarfile.TarInfo("node-doctor-main/nodedoctor/..evil/x.py")
        bad.size = 1
        with self.assertRaises(ValueError):
            su.install(self.data, "0.3.3", lambda: self.tarball("0.4.0", [bad]))
        link = tarfile.TarInfo("node-doctor-main/nodedoctor/passwd")
        link.type, link.linkname, link.size = tarfile.SYMTYPE, "/etc/passwd", 0
        su.install(self.data, "0.3.3", lambda: self.tarball("0.4.0", [link]))
        self.assertFalse((Path(su.current(self.data)) / "nodedoctor" / "passwd").exists())
        with self.assertRaises(Exception):
            su.install(self.data, "0.3.3", lambda: b"not a tarball")
        self.assertEqual(os.listdir(os.path.join(self.data, "app")).count("incoming"), 0)

    def test_launcher_picks_newest_valid_tree(self):
        from nodedoctor import launch, selfupdate as su
        image = Path(self.data) / "image"
        (image / "nodedoctor").mkdir(parents=True)
        (image / "nodedoctor" / "server.py").write_text('VERSION = "0.3.3"\n')
        self.assertEqual(launch.choose(self.data, str(image)), str(image))
        su.install(self.data, "0.3.3", lambda: self.tarball("0.4.0"))
        self.assertTrue(launch.choose(self.data, str(image), check=lambda r: True).endswith("v0.4.0"))
        # A broken download falls back to the image and says so.
        self.assertEqual(launch.choose(self.data, str(image), check=lambda r: False), str(image))
        self.assertEqual(su.status(self.data)["state"], "failed")
        # A newer image wins over an older download.
        (image / "nodedoctor" / "server.py").write_text('VERSION = "0.5.0"\n')
        self.assertEqual(launch.choose(self.data, str(image), check=lambda r: True), str(image))

    def test_button_updates_this_copy_then_restarts(self):
        cfg = dict(CFG, interval=60, ai_base_url="", ai_model="", data_dir=self.data)
        app = server.App(cfg, Store(str(Path(self.data) / "s.db")), fake_fetch(), up)
        app.update_unit = str(Path(self.data) / "none")
        app.latest_fetch = lambda: "9.9.9"
        app.self_fetch = lambda: self.tarball("9.9.9")
        restarted = threading.Event()
        app.restart = restarted.set
        self.assertFalse(app.update_info()["self_update"])      # not started by the launcher
        with unittest.mock.patch.dict(os.environ, {"NODE_DOCTOR_SELF_UPDATE": "1"}):
            self.assertTrue(app.update_info()["self_update"])
            app.request_update()
            self.assertTrue(restarted.wait(5))
            from nodedoctor import selfupdate as su
            self.assertTrue(su.current(self.data).endswith("v9.9.9"))
            # Offline: reported, no restart, still running the old code.
            restarted.clear()
            app.self_fetch = unittest.mock.Mock(side_effect=OSError("offline"))
            app.request_update()
            for _ in range(50):
                if not app._self_busy:
                    break
                time.sleep(0.05)
            self.assertFalse(restarted.is_set())
            self.assertEqual(app.update_info()["self_status"]["state"], "failed")


import unittest.mock  # noqa: E402

if __name__ == "__main__":
    unittest.main()


class SettingsTest(unittest.TestCase):
    def setUp(self):
        from nodedoctor import settings as st
        self.st = st
        self.tmp = tempfile.TemporaryDirectory()
        cfg = server.load_config({"NODE_HOST": "node", "DATA_DIR": self.tmp.name, "PUBLIC_HORIZON_URL": "https://public"})
        cfg.update(port_scan=False, timeout=1)
        self.app = server.App(cfg, Store(str(Path(self.tmp.name) / "s.db")), fake_fetch(), up)
        self.srv = server.ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(self.app))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def tearDown(self):
        self.srv.shutdown()
        self.tmp.cleanup()

    def post(self, body, headers=None):
        h = {"Content-Type": "application/json", "X-Node-Doctor": "settings"}
        h.update(headers or {})
        req = urllib.request.Request(self.base + "/api/settings", data=json.dumps(body).encode(), headers=h, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_validation(self):
        v = self.st.validate
        self.assertEqual(v({"NODE_HOST": " 192.168.1.20 "}, {})["NODE_HOST"], "192.168.1.20")
        for bad in ({"NODE_HOST": "a b"}, {"AGENT_URL": "ftp://x"}, {"AGENT_URL": "http://x/path"},
                    {"ALERT_WEBHOOK_URL": "http://x"}, {"CHECK_INTERVAL": "5"}, {"DISK_WARN": "99"},
                    {"CONTAINER_NAME": "a;rm -rf"}, {"NODE_NAME": "x" * 41}):
            with self.assertRaises(ValueError, msg=bad):
                v(bad, {})

    def test_secret_kept_when_empty_and_cleared_with_dash(self):
        v = self.st.validate
        old = {"REMOTE_AGENT_TOKEN": "abc"}
        self.assertEqual(v({"REMOTE_AGENT_TOKEN": ""}, old)["REMOTE_AGENT_TOKEN"], "abc")
        self.assertNotIn("REMOTE_AGENT_TOKEN", v({"REMOTE_AGENT_TOKEN": "-"}, old))

    def test_save_applies_live_and_hides_secrets(self):
        code, view = self.post({"NODE_NAME": "Pi Linux", "NODE_HOST": "10.1.2.3", "CHECK_INTERVAL": "300",
                                "ALERT_WEBHOOK_URL": "https://ntfy.sh/x", "DISK_WARN": "80"})
        self.assertEqual(code, 200)
        self.assertEqual(self.app.cfg["peer_host"], "10.1.2.3")
        self.assertEqual(self.app.cfg["horizon_url"], "http://10.1.2.3:31401")
        self.assertEqual(self.app.cfg["interval"], 300)
        self.assertEqual(self.app.cfg["disk_warn"], 80.0)
        self.assertTrue(view["ALERT_WEBHOOK_URL_set"])
        self.assertNotIn("ntfy.sh", json.dumps(view))
        saved = Path(self.tmp.name, "settings.json")
        self.assertEqual(saved.stat().st_mode & 0o777, 0o600)
        with urllib.request.urlopen(self.base + "/api/settings", timeout=5) as r:
            self.assertNotIn("ntfy.sh", r.read().decode())

    def test_cross_site_requests_refused(self):
        self.assertEqual(self.post({"NODE_NAME": "x"}, {"X-Node-Doctor": ""})[0], 403)
        self.assertEqual(self.post({"NODE_NAME": "x"}, {"Content-Type": "text/plain"})[0], 403)
        self.assertEqual(self.post({"NODE_NAME": "x"}, {"Origin": "http://evil.example"})[0], 403)
        self.assertEqual(self.post({"NODE_HOST": "bad host"})[0], 400)

    def test_history_cleared_only_when_target_changes(self):
        self.app.check_once()
        self.assertEqual(len(self.app.store.history()), 1)
        self.post({"NODE_NAME": "renamed"})
        self.assertEqual(len(self.app.store.history()), 1, "a name change keeps history")
        self.post({"NODE_HOST": "10.9.9.9"})
        self.assertEqual(self.app.store.history(), [], "a new node starts with clean history")

    def test_server_error_answers_500_not_dropped(self):
        """A failing request must not look like a dead app ("connection lost") in the browser."""
        with unittest.mock.patch.object(self.app, "status", side_effect=RuntimeError("boom")):
            with self.assertRaises(urllib.error.HTTPError) as cm:
                urllib.request.urlopen(self.base + "/api/status", timeout=5)
        self.assertEqual(cm.exception.code, 500)
        self.assertIn("boom", json.loads(cm.exception.read())["error"])

    def test_agent_protocol_error_is_reported(self):
        import http.client
        self.app.cfg.update(agent_url="http://10.0.0.5:18432", remote_token="t")
        self.app.agent_fetch = unittest.mock.Mock(side_effect=http.client.IncompleteRead(b""))
        self.assertIn("Can't reach the Linux node agent", self.app._remote()["error"])

    def test_ssh_target(self):
        v = self.st.validate
        self.assertEqual(v({"SSH_TARGET": " kenneth@10.0.0.5 "}, {})["SSH_TARGET"], "kenneth@10.0.0.5")
        self.assertEqual(v({"SSH_TARGET": "vm110"}, {})["SSH_TARGET"], "vm110")
        for bad in ("-oProxyCommand=x", "a b@host", "u@-x", "u@host;rm"):
            with self.assertRaises(ValueError, msg=bad):
                v({"SSH_TARGET": bad}, {})
        self.assertEqual(self.app.ssh_target(), {"target": "node", "set": False})
        self.post({"SSH_TARGET": "me@10.0.0.5"})
        self.assertEqual(self.app.ssh_target(), {"target": "me@10.0.0.5", "set": True})

    def test_theme_saved_and_validated(self):
        self.assertEqual(self.app.status()["theme"], "default")
        self.assertEqual(self.post({"THEME": "dracula"})[1]["THEME"], "dracula")
        self.assertEqual(self.app.status()["theme"], "dracula")
        self.assertEqual(self.post({"THEME": "<script>"})[0], 400)
        self.assertEqual(self.app.status()["theme"], "dracula")
        css = (Path(__file__).parent.parent / "nodedoctor" / "static" / "style.css").read_text()
        html = (Path(__file__).parent.parent / "nodedoctor" / "static" / "index.html").read_text()
        for t in self.st.THEMES:
            self.assertIn(f'value="{t}"', html)
            if t != "default":
                self.assertIn(f':root[data-theme="{t}"]', css)
        self.assertEqual(server.load_config({"THEME": "nope"})["theme"], "default")

    def test_token_tail_only(self):
        tok = "x" * 28 + "ab12"
        self.post({"AGENT_URL": "http://10.0.0.5:18432", "REMOTE_AGENT_TOKEN": tok})
        view = self.app.settings_view()
        self.assertEqual(view["REMOTE_AGENT_TOKEN_end"], "ab12")
        self.assertNotIn(tok, json.dumps(view))

    def test_version_file_matches(self):
        self.assertEqual((Path(__file__).parent.parent / "VERSION").read_text().strip(), server.VERSION)

    def test_update_info_and_request(self):
        self.app.latest_fetch = lambda: "9.9.9"
        self.app.update_unit = str(Path(self.tmp.name) / "no-such-unit")
        u = self.app.update_info()
        self.assertTrue(u["newer"])
        self.assertFalse(u["can_update"])
        with self.assertRaises(PermissionError):
            self.app.request_update()
        unit = Path(self.tmp.name) / "node-doctor-update.path"
        unit.write_text("")
        self.app.update_unit = str(unit)
        # Same-origin header required, like Settings.
        req = urllib.request.Request(self.base + "/api/update", data=b"{}", method="POST",
                                     headers={"Content-Type": "application/json"})
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(cm.exception.code, 403)
        req.add_header("X-Node-Doctor", "settings")
        with urllib.request.urlopen(req, timeout=5) as r:
            self.assertTrue(json.loads(r.read())["pending"])
        self.assertTrue((Path(self.tmp.name) / "update-request").exists())

    def test_latest_check_cached_and_offline_safe(self):
        calls = []
        self.app.latest_fetch = lambda: calls.append(1) or (_ for _ in ()).throw(OSError("offline"))
        self.assertEqual(self.app.latest_version(), "")
        self.assertEqual(self.app.latest_version(), "")
        self.assertEqual(len(calls), 1)
        self.assertFalse(self.app.update_info()["newer"])

    def test_check_now_skips_the_cache(self):
        calls = []
        self.app.latest_fetch = lambda: calls.append(1) or "1.0.0"
        self.app.latest_version()
        self.app.latest_version()
        self.assertEqual(len(calls), 1)
        self.app._latest = (self.app._latest[0] - 60, "1.0.0")
        self.app.latest_version()
        self.assertEqual(len(calls), 1)            # still cached for a normal read
        with urllib.request.urlopen(self.base + "/api/update?check=1", timeout=5) as r:
            json.loads(r.read())
        self.assertEqual(len(calls), 2)            # the button asks GitHub now
        self.app.latest_version(force=True)
        self.assertEqual(len(calls), 2)            # but not more than every 20 s

    def test_agent_address_shortcuts(self):
        a = self.st.agent_url
        self.assertEqual(a("192.168.1.99"), "http://192.168.1.99:18432")
        self.assertEqual(a("192.168.1.99:9000"), "http://192.168.1.99:9000")
        self.assertEqual(a("http://node.lan/"), "http://node.lan:18432")
        self.assertEqual(a("fd00::5"), "http://[fd00::5]:18432")
        for bad in ("ftp://x", "http://x/path", "x:notaport", "a b"):
            with self.assertRaises(ValueError, msg=bad):
                a(bad)
        cfg = server.load_config({"NODE_HOST": "192.168.1.99", "REMOTE_AGENT_TOKEN": "t" * 32})
        self.assertEqual(cfg["agent_url"], "http://192.168.1.99:18432")
        self.assertEqual(server.load_config({"NODE_HOST": "192.168.1.99"})["agent_url"], "")
        self.assertEqual(server.load_config({"REMOTE_AGENT_TOKEN": "t" * 32})["agent_url"], "")

    def test_token_without_agent_address_is_refused(self):
        code, body = self.post({"REMOTE_AGENT_TOKEN": "x" * 32})
        self.assertEqual(code, 400)
        self.assertIn("Node address", body["error"])
        code, _ = self.post({"REMOTE_AGENT_TOKEN": "x" * 32, "AGENT_URL": "http://10.0.0.5:18432"})
        self.assertEqual(code, 200)

    def test_settings_survive_restart(self):
        self.post({"NODE_HOST": "10.9.9.9"})
        saved = self.st.load(self.tmp.name)
        cfg = server.load_config({"NODE_HOST": "node", **saved})
        self.assertEqual(cfg["peer_host"], "10.9.9.9")

    def test_agent_url_gives_node_host(self):
        cfg = server.load_config({"AGENT_URL": "http://192.168.7.8:18432"})
        self.assertEqual(cfg["peer_host"], "192.168.7.8")
        cfg = server.load_config({"AGENT_URL": "http://192.168.7.8:18432", "NODE_HOST": "10.0.0.1"})
        self.assertEqual(cfg["peer_host"], "10.0.0.1")

    def test_inbound_not_expected(self):
        f = facts(container={"name": "m", "state": "running", "peers_in": 0, "peers_out": 7})
        c = {x.id: x for x in system.system_checks(f, expect_inbound=False)}
        self.assertEqual(c["peers"].status, "ok")


class NetworkViewTest(unittest.TestCase):
    def ledgers(self, n=4):
        recs = [{"sequence": 100 - k, "closed_at": f"2026-12-20T07:42:{44 - 5 * k:02d}Z",
                 "successful_transaction_count": k, "failed_transaction_count": 1 if k == 1 else 0,
                 "operation_count": 10 * k, "base_fee_in_stroops": 100000, "base_reserve_in_stroops": 4900000,
                 "protocol_version": 28, "max_tx_set_size": 1000, "hash": "deadbeef", "header_xdr": "AAAA"}
                for k in range(n)]
        return {"_embedded": {"records": recs}}

    def test_counts_only(self):
        v = checks.network_view(self.ledgers(), {"ledger_capacity_usage": "0.04"},
                                {"at": 5, "quorum": {"agree": 3}, "peers_in": 9, "versions": [["v1", 2]]})
        self.assertEqual([r[0] for r in v["ledgers"]], [97, 98, 99, 100])
        self.assertEqual(v["ledgers"][-1][2:], [0, 0, 0])
        self.assertEqual((v["interval_s"], v["tx_per_ledger"], v["ops_per_ledger"], v["failed"]), (5.0, 1.0, 10.0, 1))
        self.assertEqual((v["base_fee"], v["base_reserve"], v["capacity"], v["protocol"]), (0.01, 0.49, 0.04, 28))
        self.assertEqual(v["core"], {"at": 5, "quorum": {"agree": 3}})
        self.assertNotIn("deadbeef", json.dumps(v))

    def test_bad_input(self):
        self.assertEqual(checks.network_view(None, None), {"ledgers": []})
        self.assertEqual(checks.network_view({"_embedded": {"records": ["x", {"sequence": "a"}]}}, "x",
                                             {"error": "no"}), {"ledgers": []})

    def test_protocol_ready(self):
        ok = checks.Check("horizon", "Node API (Horizon)", "ok", "Core ledger 1")
        same = checks.protocol_ready(ok, {"core_supported_protocol_version": 28}, {"current_protocol_version": 28})
        self.assertIs(same, ok)
        late = checks.protocol_ready(ok, {"core_supported_protocol_version": 28}, {"current_protocol_version": 29})
        self.assertEqual(late.status, "fail")
        self.assertIn("protocol 29", late.detail)
        self.assertIs(checks.protocol_ready(ok, {}, {"current_protocol_version": 29}), ok)
        self.assertIs(checks.protocol_ready(ok, None, None), ok)

    def test_history_report_days_incidents_and_gaps(self):
        now = 1_800_000_000.0 - 19200  # 02:40 UTC
        with tempfile.TemporaryDirectory() as d:
            st = Store(str(Path(d) / "s.db"))
            def put(t, level, checks=()):
                st._db.execute("INSERT INTO samples (t, score, level, local_ledger, public_ledger, lag, report, stall) VALUES (?,?,?,?,?,?,?,?)",
                               (t, 0, level, 0, 0, 0, json.dumps({"checks": list(checks)}), 0))
            bad = [{"id": "sync", "label": "Sync", "status": "fail"}, {"id": "disk", "label": "Disk", "status": "ok"}]
            for i in range(600, 0, -1):            # last 10 hours, one sample a minute
                t = now - i * 60
                if 300 <= i < 360:                 # Node Doctor was off for an hour
                    continue
                if 100 < i <= 110:                 # a 10-minute outage that recovered
                    put(t, "fail", bad)
                elif 360 <= i <= 365:              # failing right before the gap
                    put(t, "fail", bad)
                else:
                    put(t, "ok" if i > 3 else "fail", bad if i <= 3 else ())   # and failing now
            r = st.report(now=now, interval=60)
            self.assertEqual(len(r["days"]), 7)
            self.assertEqual([b["n"] for b in r["days"][:5]], [0] * 5)
            self.assertIsNone(r["days"][0]["uptime"])
            # now is 02:40 UTC: 160 samples today, the other 380 yesterday
            self.assertEqual(now % 86400, 160 * 60)
            self.assertEqual([b["n"] for b in r["days"][5:]], [380, 160])
            self.assertEqual((r["days"][5]["incidents"], r["days"][6]["incidents"]), (1, 2))
            self.assertEqual(r["days"][6]["down_s"], 600 + 180)
            # 3 h west of UTC it is 23:40 the evening before: all of it is that one day
            west = st.report(now=now, interval=60, utc_offset_s=-3 * 3600)
            self.assertEqual([b["n"] for b in west["days"][5:]], [0, 540])
            last = r["day"]
            self.assertEqual((last["n"], last["fail"]), (540, 19))
            self.assertAlmostEqual(last["uptime"], round(100 * 521 / 540, 2))
            self.assertEqual(r["incident_count"], 3)
            newest, mid, old = r["incidents"]
            self.assertTrue(newest["ongoing"])
            self.assertEqual(newest["duration_s"], 180)
            self.assertEqual((mid["ongoing"], mid["cut"], mid["duration_s"]), (False, False, 600))
            self.assertEqual(mid["checks"], ["Sync"])
            self.assertTrue(old["cut"])                      # ended by the gap, not by a recovery
            self.assertEqual(old["duration_s"], 300)
            # the hour without monitoring is neither healthy nor down
            self.assertEqual(r["day"]["monitored_s"], 538 * 60)
            self.assertEqual(r["day"]["down_s"], 180 + 600 + 300)
            self.assertEqual(r["week"]["incidents"], 3)
            empty = Store(str(Path(d) / "e.db")).report(now=now)
            self.assertEqual((empty["incidents"], empty["day"]["uptime"]), ([], None))

    def test_metrics_text_is_numbers_only(self):
        from nodedoctor import metrics
        status = {"version": "0.5.1", "uptime_24h": 98.9,
                  "report": {"level": "warn", "score": 75, "checked_at": 1.0, "local_ledger": 10, "public_ledger": 12, "lag": 2,
                             "checks": [{"id": "sync", "status": "warn", "detail": "GABC secret 10.0.0.9"},
                                        {"id": 'x"}\nevil 1', "status": "odd"}]},
                  "facts": {"collected_at": 5.0, "core": {"peers_in": 18, "peers_out": 7, "upgrade_pending": False,
                                                           "quorum": {"agree": 3, "missing": 0, "lag_ms": 63}},
                            "container": {"state": "running", "restarts": 1, "image": "private/image"},
                            "procs": {"horizon": "RUNNING", "postgresql": "FATAL"},
                            "disks": [{"path": "/", "used_pct": 51.6}], "clock": {"synced": True}}}
        text = metrics.render(status)
        for want in ('node_doctor_info{version="0.5.1"} 1', "node_doctor_healthy 1", "node_doctor_score 75",
                     'node_doctor_check_status{check="sync"} 1', 'node_doctor_ledger{source="network"} 12',
                     "node_doctor_ledger_lag 2", 'node_doctor_peers{direction="in"} 18',
                     'node_doctor_quorum_validators{state="agree"} 3', 'node_doctor_process_running{process="postgresql"} 0',
                     'node_doctor_disk_used_percent{path="/"} 51.6', "node_doctor_upgrade_pending 0", "node_doctor_clock_synced 1"):
            self.assertIn(want, text)
        for bad in ("secret", "10.0.0.9", "private/image", "evil 1", "disagree"):
            self.assertNotIn(bad, text)
        self.assertIn('check="x___evil_1"} 3', text)
        for line in text.splitlines():           # every sample line is: name{labels} number
            if not line.startswith("#"):
                self.assertRegex(line, r'^node_doctor_[a-z0-9_]+(\{[a-z_]+="[a-z0-9_/.-]*"(,[a-z_]+="[a-z0-9_/.-]*")*\})? -?[0-9.]+$')
        empty = metrics.render({"version": "0.5.1"})
        self.assertEqual(empty.count("\n"), 3)

    def test_network_stall_labels_incidents_and_is_not_downtime(self):
        now = 1_800_000_000.0
        with tempfile.TemporaryDirectory() as d:
            st = Store(str(Path(d) / "s.db"))
            def put(t, level, stall=0):
                st._db.execute("INSERT INTO samples (t, score, level, local_ledger, public_ledger, lag, report, stall) VALUES (?,?,?,?,?,?,?,?)", (t, 0, level, 0, 0, 0, "{}", stall))
            for i in range(120, 0, -1):
                t = now - i * 60
                if 90 < i <= 100:      # node failed while the whole network had stopped
                    put(t, "fail", 1 if i <= 98 else 0)
                elif 40 < i <= 50:     # network stall alone: node fine, nothing to blame
                    put(t, "warn", 1)
                elif 10 < i <= 15:     # node's own failure
                    put(t, "fail")
                else:
                    put(t, "ok")
            r = st.report(now=now, interval=60)
            causes = [(i["cause"], bool(i.get("stall_only"))) for i in r["incidents"]]
            self.assertEqual(causes, [("node", False), ("network", True), ("network", False)])
            self.assertEqual(r["day"]["incidents"], 1)          # only the node's own failure
            self.assertEqual(r["day"]["down_s"], 300)
            self.assertEqual(r["day"]["stalls"], 2)

    def test_network_stall_needs_old_ledger_and_no_progress(self):
        from datetime import datetime, timezone
        now = 1_800_000_000.0
        def root(age, led):
            ts = datetime.fromtimestamp(now - age, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            return {"history_latest_ledger": led, "history_latest_ledger_closed_at": ts}
        self.assertIsNone(checks.network_stall(root(10, 5), None, now))
        self.assertIsNone(checks.network_stall(root(300, 5), None, now))   # first look: nothing to compare with
        self.assertEqual(checks.network_stall(root(300, 5), 5, now), 300)
        self.assertEqual(checks.network_stall(root(300, 5), 5, now, same_s=75), 300)
        # Watched standing still for only 9 s (fast checks, cached answer): not a stall yet.
        self.assertIsNone(checks.network_stall(root(300, 5), 5, now, same_s=9))
        self.assertIsNone(checks.network_stall(root(300, 6), 5, now))   # it moved: this clock is wrong, not the network
        self.assertIsNone(checks.network_stall(None, 5, now))

    def test_disk_forecast(self):
        with tempfile.TemporaryDirectory() as d:
            st = Store(str(Path(d) / "s.db"))
            t0 = 1_800_000_000.0
            for h in range(0, 48):                       # 2 days, 2 GB used per day
                st.add_disks([{"path": "/data", "free": 40e9 - h * (2e9 / 24), "total": 100e9},
                              {"path": "/", "free": 50e9, "total": 60e9}], now=t0 + h * 3600)
            st.add_disks([{"path": "/data", "free": 1, "total": 2}], now=t0 + 47 * 3600 + 10)   # throttled
            tr = st.disk_trend(now=t0 + 48 * 3600)
            self.assertAlmostEqual(tr["/data"]["use_per_day"] / 1e9, 2.0, places=2)
            self.assertAlmostEqual(tr["/data"]["days_left"], 18.0, delta=0.2)   # 36.1 GB left at 2 GB a day
            self.assertIsNone(tr["/"]["days_left"])      # not shrinking
            self.assertEqual(Store(str(Path(d) / "e.db")).disk_trend(), {})
            short = Store(str(Path(d) / "x.db"))
            for h in range(6):
                short.add_disks([{"path": "/", "free": 9e9 - h * 1e9}], now=t0 + h * 3600)
            self.assertEqual(short.disk_trend(now=t0 + 6 * 3600), {})   # under 12 h: no guess
        facts = {"disks": [{"path": "/data", "used_pct": 60.0, "free": 40e9}]}
        def disk(trend):
            return [c for c in system.system_checks(facts, disk_trend=trend) if c.id == "disk"][0]
        self.assertEqual(disk(None).status, "ok")
        self.assertEqual(disk({"/data": {"days_left": 16.1, "use_per_day": 2e9}}).status, "warn")
        self.assertIn("full in about 16 days", disk({"/data": {"days_left": 16.1, "use_per_day": 2e9}}).detail)
        self.assertEqual(disk({"/data": {"days_left": 3, "use_per_day": 9e9}}).status, "fail")
        self.assertEqual(disk({"/data": {"days_left": 90, "use_per_day": 1e8}}).status, "ok")
        # 0.9.3: under three days of readings the forecast is an early estimate. It never fails
        # the check, and warns only when the estimate is under a week.
        early = disk({"/data": {"days_left": 16.1, "use_per_day": 2e9, "span_s": 14 * 3600}})
        self.assertEqual(early.status, "ok")
        self.assertIn("Early estimate from 14 h of readings", early.detail)
        self.assertIn("full in about 16 days", early.detail)
        soon = disk({"/data": {"days_left": 3, "use_per_day": 9e9, "span_s": 14 * 3600}})
        self.assertEqual(soon.status, "warn")
        self.assertIn("firms up after 3 days", soon.detail)
        firm = disk({"/data": {"days_left": 16.1, "use_per_day": 2e9, "span_s": 4 * 86400}})
        self.assertEqual(firm.status, "warn")
        self.assertEqual(disk({"/data": {"days_left": 3, "use_per_day": 9e9, "span_s": 4 * 86400}}).status, "fail")

    def test_old_history_file_is_upgraded(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as d:
            path = str(Path(d) / "old.db")
            db = sqlite3.connect(path)
            db.execute("CREATE TABLE samples (t REAL PRIMARY KEY, score INTEGER, level TEXT,"
                       " local_ledger INTEGER, public_ledger INTEGER, lag INTEGER, report TEXT)")
            db.execute("INSERT INTO samples VALUES (1e9, 100, 'ok', 1, 1, 0, '{}')")
            db.commit(); db.close()
            st = Store(path)
            st.add({"checked_at": 2e9, "score": 50, "level": "warn", "local_ledger": 1, "public_ledger": 1, "lag": 0,
                    "info": {"network_stall_s": 120}})
            self.assertEqual(st._db.execute("SELECT stall FROM samples WHERE t = 2e9").fetchone()[0], 1)

    def test_remote_history_comes_from_agent_with_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = dict(server.load_config({"DATA_DIR": d, "AGENT_URL": "http://10.0.0.5:18432",
                                           "REMOTE_AGENT_TOKEN": "tok"}), port_scan=False)
            seen = []
            def agent(url, token, timeout, method="GET"):
                seen.append((url, token))
                return {"days": [], "incidents": [], "day": {}, "week": {}, "node_name": "n"}
            app = server.App(cfg, Store(str(Path(d) / "s.db")), lambda u, t: {}, up, agent_fetch=agent)
            out = app.history_report(-420)
            self.assertEqual(out["source"], "node")
            self.assertEqual(seen, [("http://10.0.0.5:18432/api/agent/report?tz=-420", "tok")])
            def old_agent(url, token, timeout, method="GET"):
                raise urllib.error.HTTPError(url, 404, "not found", {}, None)
            app.agent_fetch = old_agent
            self.assertEqual(app.history_report(0)["source"], "this copy")

    def test_history_report_endpoint_shape(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = dict(server.load_config({"DATA_DIR": d, "NODE_HOST": "node", "NODE_NAME": "n1"}), port_scan=False)
            app = server.App(cfg, Store(str(Path(d) / "s.db")), lambda u, t: {}, up)
            out = app.history_report()
            self.assertEqual((out["version"], out["node_name"], out["demo"]), (server.VERSION, "n1", False))
            self.assertEqual(set(out) >= {"days", "day", "week", "incidents", "incident_count", "now"}, True)

    def test_app_network_endpoint(self):
        calls = []

        def fetch(url, timeout):
            calls.append(url)
            if "/ledgers" in url:
                return self.ledgers()
            if "/fee_stats" in url:
                raise urllib.error.URLError("no fee stats")
            raise AssertionError(url)
        with tempfile.TemporaryDirectory() as d:
            cfg = dict(server.load_config({"DATA_DIR": d, "NODE_HOST": "node"}), port_scan=False)
            app = server.App(cfg, Store(str(Path(d) / "s.json")), fetch, up)
            v = app.network()
            self.assertEqual(len(v["ledgers"]), 4)
            self.assertNotIn("capacity", v)
            self.assertIs(app.network(), v)          # cached
            self.assertEqual(calls, ["http://node:31401/ledgers?order=desc&limit=60", "http://node:31401/fee_stats"])
            app2 = server.App(dict(cfg, horizon_url=""), Store(str(Path(d) / "t.json")), fetch, up)
            self.assertIn("error", app2.network())

            def dead(url, timeout):
                raise urllib.error.URLError("refused")
            app3 = server.App(cfg, Store(str(Path(d) / "u.json")), dead, up)
            self.assertIn("did not answer", app3.network()["error"])


class FeedbackTest(unittest.TestCase):
    def test_platform_info_has_no_host_name(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "os-release"
            p.write_text('NAME="Debian"\nPRETTY_NAME="Debian GNU/Linux 13 (trixie)"\n')
            info = system.platform_info(str(p))
            self.assertEqual(info["os"], "Debian GNU/Linux 13 (trixie)")
            self.assertEqual(set(info), {"os", "python", "arch"})
            self.assertNotIn("os", system.platform_info(str(Path(d) / "missing")))

    def test_issue_forms_exist_and_match_the_app(self):
        root = Path(__file__).resolve().parent.parent
        js = (root / "nodedoctor" / "static" / "app.js").read_text()
        for name in ("bug.yml", "install-problem.yml", "idea.yml"):
            text = (root / ".github" / "ISSUE_TEMPLATE" / name).read_text()
            self.assertIn(f"template={name}", js)
            if name != "idea.yml":
                self.assertIn("id: report", text)


class WeeklySummaryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        cfg = dict(CFG, interval=60, ai_base_url="", ai_model="", port_scan=False, data_dir=self.tmp.name,
                   alert_url="https://ntfy.sh/t", weekly=True, node_name="N")
        self.app = server.App(cfg, Store(str(Path(self.tmp.name) / "w.db")), fake_fetch(), up)
        self.sent = []
        self.app.alerter.sender = lambda u, title, text, level: self.sent.append(title) or True

    def _local(self, y, mo, d, h):
        return time.mktime((y, mo, d, h, 5, 0, 0, 0, -1))

    def test_sent_once_on_monday_morning(self):
        mon = self._local(2026, 12, 21, 9)   # a Monday
        self.assertFalse(self.app.maybe_weekly(self._local(2026, 12, 21, 8)))
        self.assertFalse(self.app.maybe_weekly(self._local(2026, 12, 22, 10)))   # Tuesday
        self.assertTrue(self.app.maybe_weekly(mon))
        self.assertFalse(self.app.maybe_weekly(mon + 3600))                      # already sent this week
        self.assertEqual(self.sent, ["N: weekly summary"])
        self.assertTrue(self.app.maybe_weekly(self._local(2026, 12, 28, 9)))     # next Monday

    def test_off_sends_nothing(self):
        self.app.cfg["weekly"] = False
        self.assertFalse(self.app.maybe_weekly(self._local(2026, 12, 21, 9)))

    def test_test_alert(self):
        self.assertTrue(self.app.test_alert()["ok"])
        self.assertEqual(self.sent, ["N: test alert"])
        self.app.cfg["alert_url"] = ""
        self.assertIn("Save an alert link", self.app.test_alert()["message"])

    def test_telegram_link_needs_chat_id(self):
        with self.assertRaises(ValueError):
            settings.validate({"ALERT_WEBHOOK_URL": "https://api.telegram.org/bot1:A/sendMessage"}, {})
        out = settings.validate({"ALERT_WEBHOOK_URL": "https://api.telegram.org/bot1:A/sendMessage?chat_id=5",
                                 "WEEKLY_SUMMARY": "on"}, {})
        self.assertEqual(out["WEEKLY_SUMMARY"], "on")


class ProtocolWatchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        cfg = dict(CFG, interval=60, ai_base_url="", ai_model="", port_scan=False, data_dir=self.tmp.name,
                   alert_url="https://ntfy.sh/t", node_name="N")
        self.app = server.App(cfg, Store(str(Path(self.tmp.name) / "p.db")), fake_fetch(), up)
        self.sent = []
        self.app.alerter.sender = lambda u, title, text, level: self.sent.append((title, level)) or True

    def rep(self, net, sup):
        return {"info": {"network_protocol": net, "supported_protocol": sup}}

    def test_alert_once_when_network_moves_up(self):
        self.assertIsNone(self.app._protocol_watch(self.rep(28, 29), self.rep(28, 29)))
        self.assertIn("supports it", self.app._protocol_watch(self.rep(28, 29), self.rep(29, 29)))
        self.assertEqual(self.sent, [("N: network now on protocol 29", "info")])

    def test_problem_when_node_cannot_follow(self):
        self.assertIn("Update the node now", self.app._protocol_watch(self.rep(28, 28), self.rep(29, 28)))
        self.assertEqual(self.sent[-1][1], "problem")

    def test_no_alert_without_previous_value(self):
        self.assertIsNone(self.app._protocol_watch(None, self.rep(29, 29)))
        self.assertIsNone(self.app._protocol_watch(self.rep(None, 29), self.rep(29, 29)))

    def test_protocol_metrics(self):
        from nodedoctor import metrics
        text = metrics.render({"version": "0.7.0", "report": {"info": {"network_protocol": 28, "protocol": 28,
                                                                        "supported_protocol": 29}}})
        self.assertIn('node_doctor_protocol{source="network"} 28', text)
        self.assertIn('node_doctor_protocol{source="node_supported"} 29', text)
