"""Prometheus text output of what the dashboard already shows.

Numbers and states only: no addresses, node ids, tokens or log text. Label values
come from fixed names in this code (check ids, process names), never from the network.
"""

from __future__ import annotations

import re

LEVELS = {"ok": 0, "warn": 1, "fail": 2}
_NAME = re.compile(r"[^a-z0-9_/.-]")


def _label(v) -> str:
    return _NAME.sub("_", str(v).lower())[:40]


def _num(v):
    if isinstance(v, bool):
        return 1 if v else 0
    return v if isinstance(v, (int, float)) else None


def render(status: dict) -> str:
    out: list[str] = []

    def metric(name: str, help_: str, samples: list, kind: str = "gauge") -> None:
        rows = [(lab, _num(val)) for lab, val in samples]
        rows = [(lab, val) for lab, val in rows if val is not None]
        if not rows:
            return
        out.append(f"# HELP node_doctor_{name} {help_}")
        out.append(f"# TYPE node_doctor_{name} {kind}")
        for lab, val in rows:
            ls = ",".join(f'{k}="{_label(v)}"' for k, v in lab.items())
            out.append(f"node_doctor_{name}{{{ls}}} {val}" if ls else f"node_doctor_{name} {val}")

    r = status.get("report") or {}
    facts = status.get("facts") or {}
    core = facts.get("core") or {}
    con = facts.get("container") or {}
    q = core.get("quorum") or {}
    ver = re.sub(r"[^0-9.]", "", str(status.get("version", "")))[:16]
    out += ["# HELP node_doctor_info Linux Node Doctor version.", "# TYPE node_doctor_info gauge",
            f'node_doctor_info{{version="{ver}"}} 1']
    metric("healthy", "1 when no check is failing, 0 when at least one fails.",
           [({}, r.get("level") in ("ok", "warn") if r.get("level") else None)])
    metric("score", "Health score, 0 to 100.", [({}, r.get("score"))])
    metric("check_status", "Result per check: 0 ok, 1 warning, 2 failing, 3 unknown.",
           [({"check": c.get("id", "")}, LEVELS.get(c.get("status"), 3)) for c in r.get("checks") or [] if isinstance(c, dict)])
    metric("last_check_timestamp_seconds", "When the checks last ran (Unix time).", [({}, r.get("checked_at"))])
    metric("ledger", "Latest ledger number seen by this node and by the public network.",
           [({"source": "node"}, r.get("local_ledger")), ({"source": "network"}, r.get("public_ledger"))])
    info = r.get("info") or {}
    metric("protocol", "Protocol version: what the network runs, what this node runs, the highest it supports.",
           [({"source": "network"}, info.get("network_protocol")), ({"source": "node"}, info.get("protocol")),
            ({"source": "node_supported"}, info.get("supported_protocol"))])
    metric("maintenance", "1 while maintenance mode is on (alerts paused).",
           [({}, (1 if status["maintenance"].get("on") else 0) if isinstance(status.get("maintenance"), dict) else None)])
    metric("ledger_lag", "Ledgers this node is behind the network.", [({}, r.get("lag"))])
    metric("uptime_24h_percent", "Share of checks without a failure in the last 24 hours.", [({}, status.get("uptime_24h"))])
    metric("peers", "Peer connections of the node.",
           [({"direction": "in"}, core.get("peers_in", con.get("peers_in"))),
            ({"direction": "out"}, core.get("peers_out", con.get("peers_out")))])
    metric("quorum_validators", "Validators in this node's quorum set, by state.",
           [({"state": k}, q.get(k)) for k in ("agree", "missing", "disagree", "delayed")])
    metric("quorum_lag_milliseconds", "How far this node is behind its quorum.", [({}, q.get("lag_ms"))])
    metric("ledger_apply_milliseconds", "Median time the node takes to apply a ledger.", [({}, core.get("apply_ms"))])
    metric("history_publish_failures", "History archive publish failures since the node started.", [({}, core.get("publish_fail"))])
    metric("history_archive_lag_ledgers", "Ledgers the history archive's last checkpoint is behind the node (a checkpoint is 64 ledgers).",
           [({}, info.get("archive_behind"))])
    metric("upgrade_pending", "1 when this node has a protocol upgrade scheduled.", [({}, core.get("upgrade_pending"))])
    metric("process_running", "1 when the process inside the node container is running.",
           [({"process": k}, v == "RUNNING") for k, v in sorted((facts.get("procs") or {}).items())][:12])
    metric("container_running", "1 when the node container is running.",
           [({}, con.get("state") == "running" if con.get("state") else None)])
    metric("container_restarts", "Restart count of the node container.", [({}, con.get("restarts"))])
    metric("container_cpu_percent", "CPU use of the node container.", [({}, con.get("cpu_pct"))])
    metric("container_memory_percent", "Memory use of the node container.", [({}, con.get("mem_pct"))])
    metric("disk_used_percent", "Disk use of the folders the dashboard watches.",
           [({"path": d.get("path", "")}, d.get("used_pct")) for d in (facts.get("disks") or [])[:8] if isinstance(d, dict)])
    metric("clock_synced", "1 when the system clock is synchronised.", [({}, (facts.get("clock") or {}).get("synced"))])
    metric("helper_timestamp_seconds", "When the helper last collected system facts (Unix time).", [({}, facts.get("collected_at"))])
    return "\n".join(out) + "\n"
