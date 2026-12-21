"""Read-only system helper for the native Linux install.

Runs as root from a systemd timer (node-doctor-collect.timer) because the Docker
socket and the firewall need root. It only runs a fixed list of read-only commands
and writes one JSON file the web app (running as its own user) can read:

    python3 -m nodedoctor.collect --out /var/lib/node-doctor/facts.json

What it never does: start/stop/exec into containers, change firewall rules, read
files inside the node's data folder, or keep log lines. Container logs are only
counted (lines that look like errors in the last 10 minutes); the text is dropped.

If Pi's own `pi-node` command is installed, its read-only `pi-node status` report is
kept (at most every 5 minutes, colours removed, any line mentioning a seed, secret,
private key or passphrase dropped) so the dashboard can show it. PINODE_STATUS=off
in /etc/node-doctor/node-doctor.env turns this off.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from typing import Callable, List

Runner = Callable[[List[str]], str]

PORT_RANGE = (31400, 31409)
ERROR_RE = re.compile(r"\b(error|fatal|panic)\b", re.IGNORECASE)
NODE_IMAGE_HINT = "pi-node"
FORMAT_VERSION = 1
# stellar-core's peer port: 31402 as Pi publishes it, 11625 as stellar-core's default inside.
PEER_PORTS = (31402, 11625)
TCP_ESTABLISHED = "01"


def peer_connections(pid: int, proc: str = "/proc", peer_ports=PEER_PORTS) -> dict:
    """Count established TCP connections in the container's network namespace by reading
    /proc/<pid>/net/tcp and tcp6 (no exec into the container). Incoming = our side is the
    peer port; outgoing = the far side is a peer port. Addresses are never kept."""
    inc = out = 0
    found = False
    for name in ("tcp", "tcp6"):
        try:
            with open(f"{proc}/{pid}/net/{name}") as f:
                lines = f.readlines()[1:]
        except OSError:
            continue
        found = True
        for line in lines:
            parts = line.split()
            if len(parts) < 4 or parts[3] != TCP_ESTABLISHED:
                continue
            try:
                lport = int(parts[1].rsplit(":", 1)[1], 16)
                rport = int(parts[2].rsplit(":", 1)[1], 16)
            except (IndexError, ValueError):
                continue
            if lport in peer_ports:
                inc += 1
            elif rport in peer_ports:
                out += 1
    return {"peers_in": inc, "peers_out": out} if found else {}


PINODE_EVERY = 300
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07")
SECRET_RE = re.compile(r"seed|secret|private|mnemonic|passphrase|password", re.IGNORECASE)
AUTH_RE = re.compile(r"Authenticated:\s*(\d+)\s*incoming,\s*(\d+)\s*outgoing", re.IGNORECASE)
PENDING_RE = re.compile(r"Pending:\s*(\d+)\s*incoming,\s*(\d+)\s*outgoing", re.IGNORECASE)


def clean_status(raw: str) -> str:
    """pi-node status text, safe to show and send to the Pi Desktop app."""
    lines = []
    for ln in ANSI_RE.sub("", raw).replace("\r", "").splitlines():
        if SECRET_RE.search(ln):
            lines.append("[line hidden by Node Doctor]")
            continue
        lines.append(ln.rstrip())
    return "\n".join(lines[:150]).strip()[:8000]


def pinode_facts(prev: dict | None, now: float, which=shutil.which, runner=None) -> dict | None:
    """Pi's own `pi-node status` report, refreshed every 5 minutes; None when not installed."""
    if os.environ.get("PINODE_STATUS", "on").strip().lower() == "off":
        return None
    if prev and isinstance(prev.get("at"), (int, float)) and now - prev["at"] < PINODE_EVERY:
        return prev
    exe = which("pi-node")
    if not exe:
        return None
    env = dict(os.environ, NO_COLOR="1", TERM="dumb", CLICOLOR="0")
    try:
        if runner:
            raw = runner([exe, "status"])
        else:
            p = subprocess.run([exe, "status"], capture_output=True, text=True, timeout=30,
                               check=False, env=env, stdin=subprocess.DEVNULL)
            raw = p.stdout + (("\n" + p.stderr) if p.returncode and p.stderr else "")
    except (OSError, subprocess.TimeoutExpired) as e:
        return {"at": now, "error": f"pi-node status did not finish ({type(e).__name__})."}
    text = clean_status(raw)
    out: dict = {"at": now, "text": text or "(pi-node status printed nothing)"}
    m, pm = AUTH_RE.search(text), PENDING_RE.search(text)
    if m:
        out["peers_in"], out["peers_out"] = int(m.group(1)), int(m.group(2))
    if pm:
        out["pending_in"], out["pending_out"] = int(pm.group(1)), int(pm.group(2))
    return out


CORE_ADMIN = "http://127.0.0.1:11626"      # stellar-core's admin port, inside the container only
CORE_EVERY = 60
CORE_PATHS = ("info", "peers", "upgrades?mode=get", "metrics")
PROC_RE = re.compile(r"^([A-Za-z0-9_.-]{1,40})\s+([A-Z]{3,12})\b")
VER_RE = re.compile(r"v?\d+\.\d+\.\d+")


def _peer_list(v) -> list:
    return [p for p in v if isinstance(p, dict)] if isinstance(v, list) else []


def summarise_core(info: dict, peers: dict) -> dict:
    """Numbers only. Peer addresses and node ids are counted and dropped, never kept."""
    out: dict = {}
    i = info.get("info") if isinstance(info.get("info"), dict) else {}
    if isinstance(i.get("state"), str):
        out["state"] = i["state"][:40]
    q = (i.get("quorum") or {}).get("qset") if isinstance(i.get("quorum"), dict) else None
    if isinstance(q, dict):
        out["quorum"] = {k: q[k] for k in ("agree", "missing", "disagree", "delayed", "fail_at", "lag_ms")
                         if isinstance(q.get(k), int) and not isinstance(q.get(k), bool)}
        if isinstance(q.get("phase"), str):
            out["quorum"]["phase"] = q["phase"][:20]
        # Short hash of the quorum set as stellar-core prints it: says "the set changed" without
        # saying who is in it.
        if isinstance(q.get("hash"), str) and re.fullmatch(r"[0-9a-fA-F]{4,64}", q["hash"]):
            out["quorum"]["hash"] = q["hash"].lower()[:16]
    tr = (i.get("quorum") or {}).get("transitive") if isinstance(i.get("quorum"), dict) else None
    if isinstance(tr, dict):
        out["network"] = {}
        if isinstance(tr.get("node_count"), int) and not isinstance(tr.get("node_count"), bool):
            out["network"]["nodes"] = tr["node_count"]
        if isinstance(tr.get("intersection"), bool):
            out["network"]["intersection"] = tr["intersection"]
    if isinstance(i.get("protocol_version"), int) and not isinstance(i.get("protocol_version"), bool):
        out["protocol"] = i["protocol_version"]
    led = i.get("ledger") if isinstance(i.get("ledger"), dict) else {}
    if isinstance(led.get("version"), int) and not isinstance(led.get("version"), bool):
        out["ledger_protocol"] = led["version"]
    if isinstance(led.get("maxSorobanTxSetSize"), int) and not isinstance(led.get("maxSorobanTxSetSize"), bool):
        out["contract_tx_max"] = led["maxSorobanTxSetSize"]
    ap = peers.get("authenticated_peers") if isinstance(peers.get("authenticated_peers"), dict) else {}
    pp = peers.get("pending_peers") if isinstance(peers.get("pending_peers"), dict) else {}
    inb, outb = _peer_list(ap.get("inbound")), _peer_list(ap.get("outbound"))
    out["peers_in"], out["peers_out"] = len(inb), len(outb)
    out["pending"] = len(_peer_list(pp.get("inbound"))) + len(_peer_list(pp.get("outbound")))
    vers: dict = {}
    longest, lat = 0, []
    for p in inb + outb:
        m = VER_RE.search(str(p.get("ver", "")))
        v = ("v" + m.group(0).lstrip("v")) if m else "other"
        vers[v] = vers.get(v, 0) + 1
        if isinstance(p.get("elapsed"), (int, float)) and not isinstance(p.get("elapsed"), bool):
            longest = max(longest, int(p["elapsed"]))
        if isinstance(p.get("latency"), (int, float)) and not isinstance(p.get("latency"), bool):
            lat.append(float(p["latency"]))
    top = sorted(vers.items(), key=lambda kv: (-kv[1], kv[0]))
    out["versions"] = [[v, n] for v, n in top[:4]]
    if len(top) > 4:
        out["versions"].append(["other", sum(n for _, n in top[4:])])
    if longest:
        out["longest_s"] = longest
    if lat:
        lat.sort()
        out["latency_ms"] = round(lat[len(lat) // 2])
    return out


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def summarise_extra(upgrades, metrics) -> dict:
    """Numbers from /upgrades?mode=get and /metrics. Nothing else is kept."""
    out: dict = {}
    if isinstance(upgrades, dict):
        vals = [v for v in upgrades.values() if isinstance(v, dict)]
        if vals:
            out["upgrade_pending"] = any(v.get("nullopt") is not True for v in vals)
    m = metrics.get("metrics") if isinstance(metrics, dict) else None
    if isinstance(m, dict):
        def get(name, field):
            return _num(m[name].get(field)) if isinstance(m.get(name), dict) else None
        for key, name, field in (("apply_ms", "ledger.ledger.close", "median"),
                                 ("apply_p99_ms", "ledger.ledger.close", "99%"),
                                 ("publish_ok", "history.publish.success", "count"),
                                 ("publish_fail", "history.publish.failure", "count"),
                                 ("bytes_in_s", "overlay.byte.read", "1_min_rate"),
                                 ("bytes_out_s", "overlay.byte.write", "1_min_rate")):
            v = get(name, field)
            if v is not None:
                out[key] = round(v, 1) if key.endswith("_ms") else int(v)
    return out


def proc_facts(runner: "Runner", cname: str) -> dict | None:
    """State of the programs inside the node's container (database, core, Horizon), from
    `supervisorctl status`. Names and states only."""
    if not cname:
        return None
    try:
        text = runner(["docker", "exec", cname, "supervisorctl", "status"])
    except (OSError, subprocess.SubprocessError):
        return None
    out = {}
    for line in text.splitlines()[:12]:
        m = PROC_RE.match(line.strip())
        if m:
            out[m.group(1)] = m.group(2)
    return out or None


def core_facts(runner: "Runner", cname: str, prev: dict | None, now: float) -> dict | None:
    """Consensus and peer details from stellar-core's admin port, read from inside the node's
    own container so the port never has to be opened. Only GET /info, /peers,
    /upgrades?mode=get and /metrics. CORE_PEERS=off disables."""
    if not cname or os.environ.get("CORE_PEERS", "on").strip().lower() == "off":
        return None
    if prev and isinstance(prev.get("at"), (int, float)) and now - prev["at"] < CORE_EVERY:
        return prev
    try:
        got = [json.loads(runner(["docker", "exec", cname, "curl", "-s", "-m", "3", f"{CORE_ADMIN}/{path}"]))
               for path in CORE_PATHS[:2]]
        if not all(isinstance(g, dict) for g in got):
            raise ValueError("bad reply")
        out = {"at": now, **summarise_core(*got)}
    except (OSError, ValueError, subprocess.SubprocessError):
        return {"at": now, "error": "The node did not answer on its local admin port."}
    extra = []
    for path in CORE_PATHS[2:]:     # optional: older cores may not answer these
        try:
            extra.append(json.loads(runner(["docker", "exec", cname, "curl", "-s", "-m", "3",
                                            f"{CORE_ADMIN}/{path}"])))
        except (OSError, ValueError, subprocess.SubprocessError):
            extra.append(None)
    out.update(summarise_extra(*extra))
    return out


def run(argv: list[str], timeout: float = 10.0) -> str:
    """Run a fixed argv (never a shell). Returns stdout, or raises OSError."""
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, check=False)
    except (FileNotFoundError, subprocess.TimeoutExpired) as e:
        raise OSError(str(e)) from e
    if p.returncode != 0:
        raise OSError(f"{argv[0]} exited {p.returncode}")
    return p.stdout


def find_container(runner: Runner, name: str = "") -> str:
    """The node container: the configured name, else the first running container whose
    image looks like the official pi-node-docker image."""
    if name:
        return name
    out = runner(["docker", "ps", "--all", "--format", "{{.Names}}\t{{.Image}}"])
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) == 2 and NODE_IMAGE_HINT in parts[1].lower():
            return parts[0]
    return ""


def _pct(v: str) -> float | None:
    try:
        return round(float(v.strip().rstrip("%")), 1)
    except ValueError:
        return None


def container_facts(runner: Runner, name: str = "") -> dict:
    try:
        cname = find_container(runner, name)
    except OSError:
        return {"error": "Docker is not available to the helper."}
    if not cname:
        return {"error": "No Pi Node container found. Set CONTAINER_NAME in /etc/node-doctor/node-doctor.env."}
    try:
        info = json.loads(runner(["docker", "inspect", "--type", "container", cname]))[0]
    except (OSError, ValueError, IndexError):
        return {"name": cname, "error": "Container not found."}
    st = info.get("State") or {}
    health = (st.get("Health") or {}).get("Status")
    out: dict = {
        "name": cname,
        "image": (info.get("Config") or {}).get("Image", ""),
        "state": st.get("Status", "unknown"),
        "health": health,
        "restarts": info.get("RestartCount", 0),
        "started_at": st.get("StartedAt"),
        "oom_killed": bool(st.get("OOMKilled")),
        "exit_code": st.get("ExitCode"),
        "data_mounts": [m.get("Source") for m in info.get("Mounts") or []
                        if m.get("Source") and m.get("Type") in ("bind", "volume")],
    }
    if out["state"] == "running":
        if isinstance(st.get("Pid"), int) and st["Pid"] > 0:
            out.update(peer_connections(st["Pid"]))
        try:
            s = json.loads(runner(["docker", "stats", "--no-stream", "--format", "{{json .}}", cname]) or "{}")
            out["cpu_pct"] = _pct(s.get("CPUPerc", ""))
            out["mem_pct"] = _pct(s.get("MemPerc", ""))
            out["mem_usage"] = s.get("MemUsage", "")
        except (OSError, ValueError):
            pass
        try:
            logs = runner(["docker", "logs", "--since", "10m", "--tail", "2000", cname])
            out["errors_10m"] = sum(1 for ln in logs.splitlines() if ERROR_RE.search(ln))
        except OSError:
            pass
    return {k: v for k, v in out.items() if v is not None}


def disk_facts(paths: list[str], statvfs=os.statvfs) -> list[dict]:
    seen, out = set(), []
    for p in paths:
        try:
            st = statvfs(p)
        except OSError:
            continue
        key = (st.f_blocks, st.f_bavail, st.f_frsize)
        if key in seen:
            continue
        seen.add(key)
        total = st.f_blocks * st.f_frsize
        free = st.f_bavail * st.f_frsize
        if total:
            out.append({"path": p, "total": total, "free": free,
                        "used_pct": round(100 * (total - free) / total, 1)})
    return out


def clock_facts(runner: Runner) -> dict:
    try:
        out = runner(["timedatectl", "show", "-p", "NTPSynchronized", "-p", "NTP"])
        kv = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
        if "NTPSynchronized" in kv:
            return {"synced": kv.get("NTPSynchronized") == "yes", "ntp": kv.get("NTP") == "yes"}
    except OSError:
        pass
    try:  # older systemd: no "show" properties, parse the status text
        out = runner(["timedatectl", "status"])
    except OSError:
        return {"synced": None}
    m = re.search(r"(?:System clock synchronized|NTP synchronized):\s*(yes|no)", out)
    return {"synced": None if not m else m.group(1) == "yes"}


def firewalld_facts(runner: Runner) -> dict:
    try:
        state = runner(["firewall-cmd", "--state"]).strip()
    except OSError:
        return {"tool": "firewalld", "active": False}
    if state != "running":
        return {"tool": "firewalld", "active": False}
    try:
        ports = runner(["firewall-cmd", "--list-ports"]).split()
    except OSError:
        return {"tool": "firewalld", "active": True, "node_ports_allowed": None}
    ok = "31400-31409/tcp" in ports or all(f"{p}/tcp" in ports for p in (31401, 31402, 31403))
    return {"tool": "firewalld", "active": True, "node_ports_allowed": ok}


def firewall_facts(runner: Runner) -> dict:
    """ufw (Debian/Ubuntu) and firewalld (Fedora/RHEL/openSUSE) are understood."""
    if shutil.which("firewall-cmd") and not shutil.which("ufw"):
        return firewalld_facts(runner)
    if not shutil.which("ufw"):
        return {"tool": None}
    try:
        out = runner(["ufw", "status"])
    except OSError:
        return {"tool": "ufw", "active": None}
    active = "Status: active" in out
    allowed = bool(re.search(r"^31400:31409/tcp\s+ALLOW", out, re.MULTILINE)) or all(
        re.search(rf"^{p}(/tcp)?\s+ALLOW", out, re.MULTILINE) for p in (31401, 31402, 31403))
    return {"tool": "ufw", "active": active, "node_ports_allowed": allowed if active else None}


def collect(runner: Runner = run, container: str = "", now: float | None = None,
            prev: dict | None = None, pinode=pinode_facts) -> dict:
    t = now if now is not None else time.time()
    c = container_facts(runner, container)
    out = {
        "format": FORMAT_VERSION,
        "collected_at": t,
        "container": c,
        "disks": disk_facts(["/"] + c.get("data_mounts", [])),
        "clock": clock_facts(runner),
        "firewall": firewall_facts(runner),
    }
    if c.get("state") == "running":
        core = core_facts(runner, c.get("name", ""), (prev or {}).get("core"), t)
        if core:
            out["core"] = core
        procs = proc_facts(runner, c.get("name", ""))
        if procs:
            out["procs"] = procs
    pn = pinode((prev or {}).get("pinode"), t) if pinode else None
    if pn:
        out["pinode"] = pn
    return out


def write_atomic(path: str, data: dict) -> None:
    d = os.path.dirname(path) or "."
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".facts-")
    with os.fdopen(fd, "w") as f:
        json.dump(data, f)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def main() -> None:
    ap = argparse.ArgumentParser(description="Node Doctor read-only system helper")
    ap.add_argument("--out", default="/var/lib/node-doctor/facts.json")
    ap.add_argument("--container", default=os.environ.get("CONTAINER_NAME", ""))
    ap.add_argument("--settings", default="/var/lib/node-doctor/data/settings.json",
                    help="the dashboard's saved settings; CONTAINER_NAME there wins")
    a = ap.parse_args()
    try:
        with open(a.settings) as f:
            name = str(json.load(f).get("CONTAINER_NAME", "")).strip()
        if name and re.match(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$", name):
            a.container = name
    except (OSError, ValueError, AttributeError):
        pass
    try:
        with open(a.out) as f:
            prev = json.load(f)
    except (OSError, ValueError):
        prev = None
    write_atomic(a.out, collect(container=a.container, prev=prev if isinstance(prev, dict) else None))


if __name__ == "__main__":
    main()
