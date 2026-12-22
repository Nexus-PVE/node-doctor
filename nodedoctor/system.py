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
FORECAST_FIRM_S = 3 * 86400   # the disk forecast changes the health level only after this much data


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
    if not os.path.exists("/.dockerenv"):   # inside a container these describe the image, not the machine
        stats.update(os_info())
    return stats


def os_info(os_release: str = "/etc/os-release") -> dict:
    """Short OS name ("Debian 13", "Ubuntu 24.04") and kernel release of this machine."""
    rel: dict = {}
    try:
        with open(os_release) as f:
            for line in f:
                k, sep, v = line.strip().partition("=")
                if sep:
                    rel[k] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    name = (rel.get("NAME") or "").replace(" GNU/Linux", "").strip()
    ver = rel.get("VERSION_ID", "").strip()
    out = {}
    if name:
        out["os"] = (f"{name} {ver}" if ver and ver not in name else name)[:40]
    elif rel.get("PRETTY_NAME"):
        out["os"] = rel["PRETTY_NAME"][:40]
    try:
        out["kernel"] = os.uname().release[:40]
    except OSError:
        pass
    return out


def platform_info(os_release: str = "/etc/os-release") -> dict:
    """What this copy runs on, for the user's own feedback report. No host name, no addresses."""
    import platform
    out = {"python": platform.python_version(), "arch": platform.machine()}
    try:
        with open(os_release) as f:
            for line in f:
                if line.startswith("PRETTY_NAME="):
                    out["os"] = line.split("=", 1)[1].strip().strip('"')[:60]
    except OSError:
        pass
    return out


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


PROC_NAMES = {"postgresql": "database", "stellar-core": "core", "horizon": "node API"}


def consensus_check(core: dict) -> Check | None:
    """Do the validators this node listens to agree? From stellar-core's own quorum report."""
    q = core.get("quorum")
    if not isinstance(q, dict) or "agree" not in q:
        return None
    agree, missing = q.get("agree", 0), q.get("missing", 0)
    delayed, disagree = q.get("delayed", 0), q.get("disagree", 0)
    total = agree + missing + delayed + disagree
    fail_at = q.get("fail_at")
    lag = f", {q['lag_ms']} ms behind" if "lag_ms" in q else ""
    if total == 0:
        return Check("consensus", "Consensus", WARN, "The node hears no validators yet.", 0)
    bad = missing + disagree
    if (isinstance(fail_at, int) and bad >= fail_at) or agree == 0:
        return Check("consensus", "Consensus", FAIL,
                     f"Only {agree} of {total} validators agree. The network cannot close ledgers as "
                     "this node sees it; if the public network is moving, check this node's connection.", agree)
    if bad or delayed:
        parts = [f"{n} {w}" for n, w in ((missing, "missing"), (delayed, "delayed"), (disagree, "disagreeing")) if n]
        return Check("consensus", "Consensus", WARN,
                     f"{agree} of {total} validators agree ({', '.join(parts)}). Ledgers still close.", agree)
    return Check("consensus", "Consensus", OK, f"{agree} of {total} validators agree{lag}.", agree)


def _gb(b: float) -> str:
    return f"{b / 1e9:,.1f} GB" if b < 1e10 else f"{b / 1e9:,.0f} GB"


def system_checks(facts: dict | None, disk_warn: float = DISK_WARN, expect_inbound: bool = True,
                  disk_trend: dict | None = None) -> list[Check]:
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
        down = sorted(PROC_NAMES.get(n, n) for n, state in (facts.get("procs") or {}).items()
                      if state != "RUNNING")
        if down:
            out.append(Check("container", "Node container", FAIL,
                             f"{c.get('name', '')} is running, but inside it the {' and '.join(down)} "
                             f"{'is' if len(down) == 1 else 'are'} not running. See the container log "
                             "(docker logs) for the reason.", "degraded"))
        else:
            if facts.get("procs"):
                detail += f"; {len(facts['procs'])} services up"
            out.append(Check("container", "Node container", st, detail + ".", "running"))

    cons = consensus_check(facts.get("core") or {})
    if c.get("state") == "running" and cons:
        out.append(cons)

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
        detail = f"{pct:.0f}% used on {worst.get('path')}, {free_gb:,.0f} GB free."
        # Forecast: the folder that fills up first, at the rate seen over the kept days.
        trends = [(t["days_left"], p, t) for p, t in (disk_trend or {}).items()
                  if isinstance(t, dict) and t.get("days_left") is not None]
        if trends:
            days, path, t = min(trends, key=lambda x: x[0])
            grow = f"{path} grows about {_gb(t['use_per_day'])} a day"
            span = t.get("span_s")
            if isinstance(span, (int, float)) and span < FORECAST_FIRM_S:
                # Under three days of readings a burst of writes looks like a trend. Say what
                # the estimate is; raise only a warning, and only when it is very short.
                early = f"Early estimate from {span / 3600:.0f} h of readings: {grow}, full in about {max(days, 0.1):.0f} days."
                if days < 7:
                    st = WARN if st == OK else st
                    detail = f"{detail} {early} Watch it; the estimate firms up after 3 days."
                else:
                    detail = f"{detail} {early}"
            elif days < 7:
                st = FAIL
                detail = f"{detail} At the current rate {path} is full in about {max(days, 0.1):.0f} days ({grow}). Free space now."
            elif days < 30:
                st = WARN if st == OK else st
                detail = f"{detail} At the current rate {path} is full in about {days:.0f} days ({grow})."
            else:
                detail = f"{detail} Full in about {days:.0f} days at the current rate."
        out.append(Check("disk", "Disk space", st, detail, pct))

    clk = facts.get("clock") or {}
    if clk.get("synced") is True:
        out.append(Check("clock", "Clock sync", OK, "System clock is synced (NTP).", True))
    elif clk.get("synced") is False:
        out.append(Check("clock", "Clock sync", WARN,
                         "System clock is not synced. A drifting clock can stop the node from "
                         "agreeing with the network; enable NTP (timedatectl set-ntp true).", False))
    return out
