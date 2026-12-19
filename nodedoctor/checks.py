"""Health checks for a Pi Node, using only what the node serves on the network.

Node Doctor runs in a sealed SoloHost container: it has no access to the host's
files, devices or Docker socket. Every check here is a read-only network call.
The app never asks for, reads or stores a node seed, passphrase or wallet key.
"""

from __future__ import annotations

import json
import socket
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field, asdict
from typing import Any, Callable
from urllib.parse import urlparse

# Status levels, ordered by severity.
OK = "ok"
WARN = "warn"
FAIL = "fail"
UNKNOWN = "unknown"

_SEVERITY = {OK: 0, UNKNOWN: 1, WARN: 2, FAIL: 3}

# Ledger lag thresholds (Pi closes a ledger roughly every 5 seconds).
LAG_WARN = 10
LAG_FAIL = 60

USER_AGENT = "NodeDoctor/0.1"


@dataclass
class Check:
    id: str
    label: str
    status: str
    detail: str
    value: Any = None


@dataclass
class Report:
    checked_at: float
    score: int
    level: str
    local_ledger: int | None
    public_ledger: int | None
    lag: int | None
    checks: list[Check] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["checks"] = [asdict(c) for c in self.checks]
        return d


Fetch = Callable[[str, float], Any]
Probe = Callable[[str, int, float], bool]


def fetch_json(url: str, timeout: float = 4.0) -> Any:
    """GET a URL and parse JSON. Raises on network or parse errors."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (operator-configured URL)
        raw = resp.read(1_000_000)
    return json.loads(raw.decode("utf-8"))


def tcp_open(host: str, port: int, timeout: float = 3.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _int(v: Any) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def check_horizon(base: str, fetch: Fetch, timeout: float) -> tuple[Check, int | None]:
    """Local Horizon root: core_latest_ledger and history_latest_ledger."""
    if not base:
        return Check("horizon", "Node API (Horizon)", UNKNOWN, "Not configured."), None
    try:
        root = fetch(base.rstrip("/") + "/", timeout)
    except (urllib.error.URLError, OSError, ValueError) as e:
        return Check("horizon", "Node API (Horizon)", WARN,
                     f"Not reachable ({type(e).__name__}). Horizon is optional in Pi Desktop; "
                     "enable it for the most accurate sync check."), None
    core = _int(root.get("core_latest_ledger"))
    hist = _int(root.get("history_latest_ledger"))
    if core is None:
        return Check("horizon", "Node API (Horizon)", WARN, "Answered, but reported no ledger."), None
    detail = f"Core ledger {core:,}"
    if hist is not None:
        detail += f", ingested {hist:,}"
    return Check("horizon", "Node API (Horizon)", OK, detail, core), core


def check_history(url: str, fetch: Fetch, timeout: float) -> tuple[Check, int | None]:
    """Local history archive: currentLedger from stellar-history.json (moves every 64 ledgers)."""
    if not url:
        return Check("history", "History archive", UNKNOWN, "Not configured."), None
    try:
        doc = fetch(url, timeout)
    except (urllib.error.URLError, OSError, ValueError) as e:
        return Check("history", "History archive", WARN, f"Not reachable ({type(e).__name__})."), None
    cur = _int(doc.get("currentLedger"))
    if cur is None:
        return Check("history", "History archive", WARN, "Answered, but reported no ledger."), None
    return Check("history", "History archive", OK, f"Last checkpoint {cur:,}", cur), cur


def check_peer_port(host: str, port: int, probe: Probe, timeout: float) -> Check:
    if not host:
        return Check("peer", "Peer port", UNKNOWN, "Not configured.")
    if probe(host, port, timeout):
        return Check("peer", "Peer port", OK, f"Port {port} is accepting connections.", port)
    return Check("peer", "Peer port", FAIL,
                 f"Port {port} is closed. The node cannot talk to other nodes; "
                 "check that the node is running and the port is open on your router.", port)


def check_public(base: str, fetch: Fetch, timeout: float) -> tuple[Check, int | None]:
    """Public Pi mainnet ledger, the reference the node is compared against."""
    if not base:
        return Check("public", "Pi mainnet", UNKNOWN, "Not configured."), None
    try:
        root = fetch(base.rstrip("/") + "/", timeout)
    except (urllib.error.URLError, OSError, ValueError) as e:
        return Check("public", "Pi mainnet", UNKNOWN,
                     f"Could not reach the public network API ({type(e).__name__}); "
                     "sync lag cannot be measured right now."), None
    led = _int(root.get("history_latest_ledger")) or _int(root.get("core_latest_ledger"))
    if led is None:
        return Check("public", "Pi mainnet", UNKNOWN, "Public API reported no ledger."), None
    return Check("public", "Pi mainnet", OK, f"Network ledger {led:,}", led), led


def check_sync(local: int | None, public: int | None, local_is_checkpoint: bool) -> tuple[Check, int | None]:
    if local is None:
        return Check("sync", "Sync", FAIL if public is not None else UNKNOWN,
                     "The node reported no ledger, so it is offline or still starting."), None
    if public is None:
        return Check("sync", "Sync", UNKNOWN, "No public reference to compare with."), None
    lag = max(0, public - local)
    # A history checkpoint trails the tip by up to 64 ledgers by design.
    warn, fail = (LAG_WARN, LAG_FAIL) if not local_is_checkpoint else (128, 640)
    if lag <= warn:
        return Check("sync", "Sync", OK, f"In sync ({lag} ledgers behind).", lag), lag
    if lag <= fail:
        return Check("sync", "Sync", WARN, f"Falling behind: {lag:,} ledgers.", lag), lag
    return Check("sync", "Sync", FAIL, f"Out of sync: {lag:,} ledgers behind.", lag), lag


def score_checks(checks: list[Check]) -> tuple[int, str]:
    """0-100 score and an overall level. Unknown checks neither help nor hurt."""
    weights = {"sync": 50, "peer": 25, "horizon": 15, "history": 10}
    got = total = 0.0
    worst = OK
    for c in checks:
        w = weights.get(c.id)
        if w is None or c.status == UNKNOWN:
            continue
        total += w
        got += w * {OK: 1.0, WARN: 0.5, FAIL: 0.0}[c.status]
        if c.id in ("sync", "peer") and _SEVERITY[c.status] > _SEVERITY[worst]:
            worst = c.status
    if total == 0:
        return 0, UNKNOWN
    score = round(100 * got / total)
    level = worst if worst != OK else (OK if score >= 80 else WARN)
    return score, level


def run_checks(cfg: dict, fetch: Fetch = fetch_json, probe: Probe = tcp_open, now: float | None = None) -> Report:
    timeout = float(cfg.get("timeout", 4.0))
    h_check, h_ledger = check_horizon(cfg.get("horizon_url", ""), fetch, timeout)
    a_check, a_ledger = check_history(cfg.get("history_url", ""), fetch, timeout)
    peer_host = cfg.get("peer_host") or (urlparse(cfg.get("horizon_url", "")).hostname or "")
    p_check = check_peer_port(peer_host, int(cfg.get("peer_port", 31402)), probe, timeout)
    pub_check, pub_ledger = check_public(cfg.get("public_url", ""), fetch, timeout)

    local = h_ledger if h_ledger is not None else a_ledger
    s_check, lag = check_sync(local, pub_ledger, local_is_checkpoint=h_ledger is None)
    checks = [s_check, p_check, h_check, a_check, pub_check]
    score, level = score_checks(checks)
    return Report(now if now is not None else time.time(), score, level, local, pub_ledger, lag, checks)
