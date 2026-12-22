"""DEMO=on: synthetic data for screenshots and UI work. Never talks to a real node.

The dashboard shows a "DEMO DATA" tag in this mode so it can't be mistaken for a
real reading.
"""

from __future__ import annotations

import json
import math
import os
import tempfile
import time

from .server import App
from .store import Store

T0 = 1_766_000_000  # fixed epoch so the demo ledger is stable between runs


def _ledger(t: float) -> int:
    return 21_400_000 + int((t - T0) / 5)


def fetch(url: str, timeout: float):
    now = time.time()
    tip = _ledger(now)
    closed = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 3))
    if ":31401" in url and "/ledgers" in url:
        recs = []
        for k in range(60):
            seq = tip - 1 - k
            busy = (seq * 7919) % 11
            tx = 0 if busy == 0 else 1 + busy % 5
            recs.append({"sequence": seq, "closed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 3 - 5 * k)),
                         "successful_transaction_count": tx, "failed_transaction_count": 0,
                         "operation_count": tx * (1 + (seq * 31) % 13), "base_fee_in_stroops": 100000,
                         "base_reserve_in_stroops": 4900000, "protocol_version": 28, "max_tx_set_size": 1000})
        return {"_embedded": {"records": recs}}
    if ":31401" in url and "/fee_stats" in url:
        return {"ledger_capacity_usage": "0.04"}
    if ":31401" in url:
        return {"core_latest_ledger": tip - 1, "history_latest_ledger": tip - 1,
                "ingest_latest_ledger": tip - 1, "history_latest_ledger_closed_at": closed,
                "core_version": "v28.0.1", "horizon_version": "2.32.0",
                "current_protocol_version": 28, "core_supported_protocol_version": 28}
    if ":31403" in url:
        return {"currentLedger": (tip // 64) * 64 - 1}
    return {"history_latest_ledger": tip, "core_latest_ledger": tip, "current_protocol_version": 28}


def probe(host: str, port: int, timeout: float) -> bool:
    return port in (31401, 31402, 31403)


def facts(now: float) -> dict:
    return {
        "format": 1, "collected_at": now - 20,
        "container": {"name": "mainnet", "image": "pinetwork/pi-node-docker:organization-mainnet-v1.0-p28.0.1",
                      "state": "running", "restarts": 1, "started_at": "2026-12-17T02:10:00Z",
                      "cpu_pct": 18.4, "mem_pct": 67.9, "mem_usage": "10.6GiB / 15.6GiB",
                      "errors_10m": 0, "peers_in": 21, "peers_out": 7},
        "disks": [{"path": "/", "total": 64e9, "free": 31e9, "used_pct": 51.6},
                  {"path": "/var/lib/docker/volumes/mainnet", "total": 512e9, "free": 201e9, "used_pct": 60.7}],
        "clock": {"synced": True, "ntp": True},
        "firewall": {"tool": "ufw", "active": True, "node_ports_allowed": True},
        "core": {"at": now - 95, "state": "Synced!", "peers_in": 18, "peers_out": 7, "pending": 4,
                 "versions": [["v28.0.1", 23], ["v28.0.0", 2]], "longest_s": 367200, "latency_ms": 184,
                 "quorum": {"agree": 3, "missing": 0, "disagree": 0, "delayed": 0, "fail_at": 2,
                            "lag_ms": 63, "phase": "EXTERNALIZE"},
                 "network": {"nodes": 8, "intersection": True}, "protocol": 28, "contract_tx_max": 1,
                 "apply_ms": 10.8, "apply_p99_ms": 21.5, "publish_ok": 3448, "publish_fail": 0,
                 "bytes_in_s": 105234, "bytes_out_s": 102298, "upgrade_pending": False},
        "procs": {"horizon": "RUNNING", "postgresql": "RUNNING", "stellar-core": "RUNNING"},
        "pinode": {"at": now - 140, "peers_in": 18, "peers_out": 7, "pending_in": 0, "pending_out": 4,
                   "text": PINODE_SAMPLE.format(ledger=_ledger(now - 140))},
    }


PINODE_SAMPLE = """Container Status
==================
Container: mainnet (Running)
   CPU: 18.40% | RAM: 10.6GiB / 15.6GiB (67.9%)
   Protocol: Synced!

Protocol Status
=================
State: Synced!
Block: {ledger}

API Status (Horizon)
======================
Status: Running
State: Synced
Core Latest Block: {ledger}
Protocol Version: 28
URL: http://localhost:31401

Peer Connections
==================
Authenticated: 18 incoming, 7 outgoing
Pending: 0 incoming, 4 outgoing
(demo data)"""


def seed_history(store: Store, now: float) -> None:
    if store.latest():
        return
    # Six older days at 5-minute steps, with one outage three days ago and a day with a gap.
    for i in range(7 * 288, 288, -1):
        t = now - i * 300
        if 4 * 288 < i < 4 * 288 + 60:  # Node Doctor itself was off for five hours
            continue
        down = 3 * 288 + 20 < i < 3 * 288 + 29
        store.add({"checked_at": t, "score": 25 if down else 100, "level": "fail" if down else "ok",
                   "local_ledger": _ledger(t) - (400 if down else 1), "public_ledger": _ledger(t),
                   "lag": 400 if down else 1,
                   "checks": [{"id": "sync", "label": "Sync", "status": "fail"},
                              {"id": "container", "label": "Node container", "status": "fail"}] if down else []})
    # A short stall of the whole network two days ago: not the node's fault.
    for i in range(2 * 288 + 40, 2 * 288 + 36, -1):
        t = now - i * 300
        store.add({"checked_at": t, "score": 90, "level": "warn", "local_ledger": _ledger(t), "public_ledger": _ledger(t),
                   "lag": 0, "info": {"network_stall_s": 240}, "checks": []})
    # Disk use of the data folder grows about 1.8 GB a day.
    for h in range(7 * 24, 0, -1):
        store.add_disks([{"path": "/var/lib/docker/volumes/mainnet", "total": 512e9, "free": 201e9 + h * 0.075e9},
                         {"path": "/", "total": 64e9, "free": 31e9}], now=now - h * 3600)
    # Resource readings: a daily rhythm, memory creeping up a little each day. One write for all.
    rows = []
    for i in range(7 * 288, 0, -1):
        day = math.sin(i / 288 * 2 * math.pi)
        rows.append((now - i * 300, round(0.9 + 0.5 * day + 0.3 * abs(math.sin(i / 11)), 2),
                     round(71.3 - i * 0.004 + 2 * day, 1), round(27.9 - i * 0.002, 1),
                     round(22 + 9 * day + 6 * abs(math.sin(i / 7)), 1), round(67.9 - i * 0.003, 1)))
    with store._lock:
        store._db.executemany("INSERT OR REPLACE INTO resources VALUES (?,?,?,?,?,?)", rows)
        store._db.commit()
    for i in range(24 * 60, 0, -1):
        t = now - i * 60
        lag = 1 + int(2 * abs(math.sin(i / 37)))
        if 600 < i < 640:  # a short stall about ten hours ago
            lag = 14 + (i - 600) * 2
        level = "ok" if lag <= 10 else "warn" if lag <= 60 else "fail"
        store.add({"checked_at": t, "score": 100 if level == "ok" else 75 if level == "warn" else 25,
                   "level": level, "local_ledger": _ledger(t) - lag, "public_ledger": _ledger(t), "lag": lag,
                   "checks": [] if level == "ok" else [{"id": "sync", "label": "Sync", "status": level}]})


class DemoApp(App):
    def status(self) -> dict:
        s = super().status()
        s["demo"] = True
        s["mode"] = "native"
        s["host"] = {"hostname": "pi-node-01", "os": "Debian 13", "kernel": "6.12.48+deb13-amd64", "cpus": 4, "load": [0.82, 0.74, 0.69], "uptime_s": 3 * 86400 + 7 * 3600,
                     "mem_total": 16.7e9, "mem_used_pct": 71.3, "swap_total": 4.3e9, "swap_used_pct": 27.9}
        return s

    def resources_view(self, hours: int = 24, local_only: bool = False) -> dict:
        v = super().resources_view(hours, local_only)
        v["cpus"] = 4
        return v

    def quorum_view(self, local_only: bool = False) -> dict:
        now = time.time()
        return {"since": now - 6 * 86400, "events": [{"t": now - 2 * 86400 - 5400, "kind": "nodes", "old": 7, "new": 8}]}

    def nodes_view(self) -> dict:
        v = super().nodes_view()
        now = v["now"]
        v["nodes"] += [
            {"name": "backup-node", "url": "http://192.168.1.51:18432", "ok": True, "version": "0.7.0", "checked_at": now - 20,
             "score": 85, "level": "warn", "lag": 2, "local_ledger": None, "uptime_24h": 99.6, "failing": [],
             "warning": ["Peer port"], "protocol": 28, "supported_protocol": 28, "network_protocol": 28, "peers_in": 0, "peers_out": 8},
            {"name": "office-pi", "url": "http://192.168.1.52:18432", "ok": True, "version": "0.6.4", "checked_at": now - 45,
             "score": 40, "level": "fail", "lag": 812, "local_ledger": None, "uptime_24h": 71.2, "failing": ["Sync"],
             "warning": [], "protocol": 28, "supported_protocol": 28, "network_protocol": 28, "peers_in": 3, "peers_out": 8},
            {"name": "vps-node", "url": "http://10.0.0.7:18432", "ok": False, "error": "Can't reach it (TimeoutError)."},
        ]
        return v


def make_app(cfg: dict, store: Store) -> App:
    fd, path = tempfile.mkstemp(prefix="nd-demo-facts-", suffix=".json")
    with os.fdopen(fd, "w") as f:
        json.dump(facts(time.time()), f)
    cfg = dict(cfg, node_host="192.168.1.50", horizon_url="http://192.168.1.50:31401",
               history_url="http://192.168.1.50:31403/.well-known/stellar-history.json",
               peer_host="192.168.1.50", public_url="https://demo.invalid", facts_file=path,
               alert_url="", ai_base_url="", ai_model="")
    seed_history(store, time.time())
    app = DemoApp(cfg, store, fetch, probe)
    orig = app.facts
    app.facts = lambda: (json.dump(facts(time.time()), open(path, "w")), orig())[1]  # keep it fresh
    return app
