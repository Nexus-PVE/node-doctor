"""Read-only system helper for the native Linux install.

Runs as root from a systemd timer (node-doctor-collect.timer) because the Docker
socket and the firewall need root. It only runs a fixed list of read-only commands
and writes one JSON file the web app (running as its own user) can read:

    python3 -m nodedoctor.collect --out /var/lib/node-doctor/facts.json

What it never does: start/stop/exec into containers, change firewall rules, read
files inside the node's data folder, or keep log lines. Container logs are only
counted (lines that look like errors in the last 10 minutes); the text is dropped.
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
from typing import Callable

Runner = Callable[[list[str]], str]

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
    except OSError:
        return {"synced": None}
    kv = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
    return {"synced": kv.get("NTPSynchronized") == "yes", "ntp": kv.get("NTP") == "yes"}


def firewall_facts(runner: Runner) -> dict:
    """Only ufw is understood. Anything else is reported as not checked."""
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


def collect(runner: Runner = run, container: str = "", now: float | None = None) -> dict:
    c = container_facts(runner, container)
    return {
        "format": FORMAT_VERSION,
        "collected_at": now if now is not None else time.time(),
        "container": c,
        "disks": disk_facts(["/"] + c.get("data_mounts", [])),
        "clock": clock_facts(runner),
        "firewall": firewall_facts(runner),
    }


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
    a = ap.parse_args()
    write_atomic(a.out, collect(container=a.container))


if __name__ == "__main__":
    main()
