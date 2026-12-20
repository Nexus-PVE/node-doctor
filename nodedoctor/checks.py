"""Health checks for a Pi Node, using only what the node serves on the network.

Every check here is a read-only network call. Host and container checks for the
native Linux install live in system.py and come from a read-only root helper.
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

USER_AGENT = "NodeDoctor/0.2"

NOT_REACHABLE = "Not reachable"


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
    node: str = ""
    unreachable: bool = False
    info: dict = field(default_factory=dict)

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


def _iso_age(ts: Any, now: float) -> int | None:
    """Seconds since an ISO-8601 UTC time such as 2026-12-19T14:08:49Z."""
    if not isinstance(ts, str):
        return None
    try:
        from datetime import datetime
        t = datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None
    return max(0, round(now - t))


def node_info(root: Any, public_root: Any, now: float) -> dict:
    """Extra read-only facts from the Horizon root, shown as node details."""
    info: dict = {}
    if isinstance(root, dict):
        info["core_version"] = root.get("core_version")
        info["horizon_version"] = root.get("horizon_version")
        info["protocol"] = _int(root.get("current_protocol_version"))
        info["last_close_age_s"] = _iso_age(root.get("history_latest_ledger_closed_at"), now)
        core, ing = _int(root.get("core_latest_ledger")), _int(root.get("ingest_latest_ledger"))
        if ing is None:
            ing = _int(root.get("history_latest_ledger"))
        info["ingest_lag"] = None if core is None or ing is None else max(0, core - ing)
    if isinstance(public_root, dict):
        info["network_protocol"] = _int(public_root.get("current_protocol_version"))
    return {k: v for k, v in info.items() if v is not None}


def core_peers(base: str, fetch: Fetch, timeout: float) -> dict:
    """Optional, off by default: peer counts from stellar-core's admin HTTP port.

    Only two read-only GET paths are ever called: /info and /peers. Peer addresses
    are counted and discarded, never stored or shown. Returns {} when not configured.
    """
    if not base:
        return {}
    base = base.rstrip("/")
    out: dict = {}
    try:
        info = fetch(base + "/info", timeout).get("info", {})
        out["core_state"] = info.get("state")
        peers = info.get("peers") or {}
        out["peers_authenticated"] = _int(peers.get("authenticated_count"))
        out["peers_pending"] = _int(peers.get("pending_count"))
    except (urllib.error.URLError, OSError, ValueError, AttributeError):
        return {"peers_error": "Core admin port not reachable"}
    try:
        ap = fetch(base + "/peers", timeout).get("authenticated_peers") or {}
        out["peers_in"] = len(ap.get("inbound") or [])
        out["peers_out"] = len(ap.get("outbound") or [])
    except (urllib.error.URLError, OSError, ValueError, AttributeError):
        pass
    return {k: v for k, v in out.items() if v is not None}


def check_horizon(base: str, fetch: Fetch, timeout: float) -> tuple[Check, int | None]:
    """Local Horizon root: core_latest_ledger and history_latest_ledger."""
    if not base:
        return Check("horizon", "Node API (Horizon)", UNKNOWN, "Not configured."), None
    try:
        root = fetch(base.rstrip("/") + "/", timeout)
    except (urllib.error.URLError, OSError, ValueError) as e:
        return Check("horizon", "Node API (Horizon)", WARN,
                     f"{NOT_REACHABLE} ({type(e).__name__}). Horizon is optional; "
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
        return Check("history", "History archive", WARN, f"{NOT_REACHABLE} ({type(e).__name__})."), None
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


def _ledgers(n: int) -> str:
    return f"{n:,} ledger" if n == 1 else f"{n:,} ledgers"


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
        return Check("sync", "Sync", OK, f"In sync ({_ledgers(lag)} behind).", lag), lag
    if lag <= fail:
        return Check("sync", "Sync", WARN, f"Falling behind: {lag:,} ledgers.", lag), lag
    return Check("sync", "Sync", FAIL, f"Out of sync: {lag:,} ledgers behind.", lag), lag


def score_checks(checks: list[Check]) -> tuple[int, str]:
    """0-100 score and an overall level. Unknown checks neither help nor hurt."""
    weights = {"sync": 50, "peer": 25, "horizon": 15, "history": 10,
               "container": 15, "disk": 10, "clock": 5, "peers": 10}
    got = total = 0.0
    worst = OK
    for c in checks:
        w = weights.get(c.id)
        if w is None or c.status == UNKNOWN:
            continue
        total += w
        got += w * {OK: 1.0, WARN: 0.5, FAIL: 0.0}[c.status]
        if c.id in ("sync", "peer", "container", "disk") and _SEVERITY[c.status] > _SEVERITY[worst]:
            worst = c.status
    if total == 0:
        return 0, UNKNOWN
    score = round(100 * got / total)
    level = worst if worst != OK else (OK if score >= 80 else WARN)
    return score, level


def scan_ports(host: str, probe: Probe, timeout: float, first: int = 31400, last: int = 31409) -> dict:
    """Which of the Pi Node port range answer a TCP connect. Probed in parallel."""
    if not host:
        return {}
    from concurrent.futures import ThreadPoolExecutor
    ports = list(range(first, last + 1))
    with ThreadPoolExecutor(max_workers=len(ports)) as ex:
        res = list(ex.map(lambda p: probe(host, p, timeout), ports))
    return {str(p): bool(r) for p, r in zip(ports, res)}


def run_checks(cfg: dict, fetch: Fetch = fetch_json, probe: Probe = tcp_open, now: float | None = None,
               extra: list[Check] | None = None) -> Report:
    timeout = float(cfg.get("timeout", 4.0))
    seen: dict[str, Any] = {}

    def remember(url: str, t: float) -> Any:
        seen[url] = fetch(url, t)
        return seen[url]

    fetch_ = remember
    h_check, h_ledger = check_horizon(cfg.get("horizon_url", ""), fetch_, timeout)
    a_check, a_ledger = check_history(cfg.get("history_url", ""), fetch_, timeout)
    peer_host = cfg.get("peer_host") or (urlparse(cfg.get("horizon_url", "")).hostname or "")
    p_check = check_peer_port(peer_host, int(cfg.get("peer_port", 31402)), probe, timeout)
    pub_check, pub_ledger = check_public(cfg.get("public_url", ""), fetch_, timeout)

    local = h_ledger if h_ledger is not None else a_ledger
    s_check, lag = check_sync(local, pub_ledger, local_is_checkpoint=h_ledger is None)
    # Nothing on the node's address answered at all: almost always a wrong address
    # or a stopped node, not a sync problem, so say that plainly.
    unreachable = (local is None and p_check.status == FAIL
                   and all(c.detail.startswith(NOT_REACHABLE) for c in (h_check, a_check)
                           if c.status != UNKNOWN))
    if unreachable:
        where = peer_host or "the configured address"
        msg = (f"Can't reach your node at {where}. Check that the node is running and that "
               "Node address in the app's settings points at the computer running it.")
        s_check = Check("sync", "Sync", FAIL, msg)
        p_check = Check("peer", "Peer port", FAIL,
                        f"No answer on port {p_check.value} at {where}.", p_check.value)
    checks = [s_check, p_check, h_check, a_check, pub_check] + list(extra or [])
    score, level = score_checks(checks)
    t = now if now is not None else time.time()
    root_url = cfg.get("horizon_url", "").rstrip("/") + "/"
    pub_url = cfg.get("public_url", "").rstrip("/") + "/"
    info = node_info(seen.get(root_url), seen.get(pub_url), time.time())
    info.update(core_peers(cfg.get("core_admin_url", ""), fetch, timeout))
    if cfg.get("port_scan", True) and not unreachable:
        info["ports"] = scan_ports(peer_host, probe, min(timeout, 1.5))
    return Report(t, score, level, local, pub_ledger, lag, checks,
                  node=peer_host, unreachable=unreachable, info=info)
