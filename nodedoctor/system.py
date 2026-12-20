"""Host and container facts for the native Linux install.

The web app runs as an unprivileged user. It reads two things here:
- /proc (load, memory, swap, uptime), which any user may read;
- the JSON file written by the root helper (nodedoctor.collect) for Docker, disk,
  clock and firewall facts.

In the Docker / Pi Desktop image both are switched off (HOST_STATS=off, no facts
file), and the dashboard says these panels are not available there.
"""

from __future__ import annotations

import json
import os
import time

from .checks import FAIL, OK, UNKNOWN, WARN, Check

STALE_SECONDS = 300
DISK_WARN, DISK_FAIL = 85.0, 95.0


def read_meminfo(path: str = "/proc/meminfo") -> dict:
    out = {}
    try:
        with open(path) as f:
            for line in f:
                k, _, rest = line.partition(":")
                v = rest.split()
                if v:
                    out[k] = int(v[0]) * 1024
    except (OSError, ValueError):
        return {}
    return out


def host_stats(proc: str = "/proc") -> dict:
    stats: dict = {"cpus": os.cpu_count() or 1}
    try:
        with open(f"{proc}/loadavg") as f:
            a = f.read().split()
        stats["load"] = [float(a[0]), float(a[1]), float(a[2])]
    except (OSError, ValueError, IndexError):
        pass
    try:
        with open(f"{proc}/uptime") as f:
            stats["uptime_s"] = int(float(f.read().split()[0]))
    except (OSError, ValueError, IndexError):
        pass
    m = read_meminfo(f"{proc}/meminfo")
    if m.get("MemTotal"):
        avail = m.get("MemAvailable", m.get("MemFree", 0))
        stats["mem_total"] = m["MemTotal"]
        stats["mem_used_pct"] = round(100 * (m["MemTotal"] - avail) / m["MemTotal"], 1)
    if m.get("SwapTotal"):
        stats["swap_total"] = m["SwapTotal"]
        stats["swap_used_pct"] = round(100 * (m["SwapTotal"] - m.get("SwapFree", 0)) / m["SwapTotal"], 1)
    try:
        stats["hostname"] = os.uname().nodename
    except OSError:
        pass
    return stats


def load_facts(path: str, now: float | None = None) -> dict | None:
    """The helper's JSON, with 'stale': True when it is older than 5 minutes."""
    if not path:
        return None
    try:
        with open(path) as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    t = now if now is not None else time.time()
    age = t - float(data.get("collected_at") or 0)
    data["age_s"] = max(0, round(age))
    data["stale"] = age > STALE_SECONDS
    return data


def peer_counts(facts: dict) -> dict | None:
    """Peer counts: Pi's own authenticated numbers from `pi-node status` when recent,
    otherwise the open TCP connections the helper counted (these include peers still
    connecting, so they run higher)."""
    pn = facts.get("pinode") or {}
    collected = float(facts.get("collected_at") or 0)
    if "peers_in" in pn and collected - float(pn.get("at") or 0) < 900:
        keys = ("peers_in", "peers_out", "pending_in", "pending_out")
        return dict({k: int(pn[k]) for k in keys if k in pn}, source="pi-node")
    c = facts.get("container") or {}
    if "peers_in" in c:
        return {"peers_in": c.get("peers_in", 0), "peers_out": c.get("peers_out", 0), "source": "tcp"}
    return None


def system_checks(facts: dict | None, disk_warn: float = DISK_WARN, expect_inbound: bool = True) -> list[Check]:
    """Container, disk and clock checks from the helper's facts. Empty in container mode."""
    if facts is None:
        return []
    if facts.get("stale"):
        msg = f"Helper data is {facts.get('age_s', 0) // 60} min old. Is node-doctor-collect.timer running?"
        return [Check("container", "Node container", UNKNOWN, msg)]
    out: list[Check] = []
    c = facts.get("container") or {}
    if c.get("error"):
        out.append(Check("container", "Node container", UNKNOWN, c["error"]))
    elif c.get("state") != "running":
        out.append(Check("container", "Node container", FAIL,
                         f"Container {c.get('name', '')} is {c.get('state', 'unknown')}"
                         f"{' (killed: out of memory)' if c.get('oom_killed') else ''}.", c.get("state")))
    elif c.get("health") == "unhealthy":
        out.append(Check("container", "Node container", WARN,
                         f"Container {c.get('name', '')} is running but reports unhealthy.", "unhealthy"))
    else:
        detail = f"{c.get('name', '')} running"
        r = c.get("restarts", 0)
        st = WARN if r and r >= 3 else OK
        if r:
            detail += f", restarted {r} {'time' if r == 1 else 'times'}"
        e = c.get("errors_10m")
        if e:
            detail += f", {e} error {'line' if e == 1 else 'lines'} in 10 min"
        out.append(Check("container", "Node container", st, detail + ".", "running"))

    counts = peer_counts(facts)
    if c.get("state") == "running" and counts:
        pin, pout = counts["peers_in"], counts["peers_out"]
        if pin + pout == 0:
            out.append(Check("peers", "Peer connections", WARN,
                             "No peer connections. The node cannot talk to the network.", 0))
        elif pin == 0 and not expect_inbound:
            out.append(Check("peers", "Peer connections", OK,
                             f"{pout} outgoing. Incoming not expected (set in Settings).", pout))
        elif pin == 0:
            out.append(Check("peers", "Peer connections", WARN,
                             f"{pout} outgoing, no incoming. Other nodes can't reach you: forward TCP "
                             "31400-31409 on your router to this machine.", pout))
        else:
            pend = counts.get("pending_out", 0) + counts.get("pending_in", 0)
            extra = f" ({pend} more connecting)" if pend else ""
            out.append(Check("peers", "Peer connections", OK, f"{pin} incoming, {pout} outgoing{extra}.", pin + pout))

    disks = facts.get("disks") or []
    if disks:
        worst = max(disks, key=lambda d: d.get("used_pct", 0))
        pct = worst.get("used_pct", 0)
        st = FAIL if pct >= max(DISK_FAIL, disk_warn + 1) else WARN if pct >= disk_warn else OK
        free_gb = worst.get("free", 0) / 1e9
        out.append(Check("disk", "Disk space", st,
                         f"{pct:.0f}% used on {worst.get('path')}, {free_gb:,.0f} GB free.", pct))

    clk = facts.get("clock") or {}
    if clk.get("synced") is True:
        out.append(Check("clock", "Clock sync", OK, "System clock is synced (NTP).", True))
    elif clk.get("synced") is False:
        out.append(Check("clock", "Clock sync", WARN,
                         "System clock is not synced. A drifting clock can stop the node from "
                         "agreeing with the network; enable NTP (timedatectl set-ntp true).", False))
    return out
