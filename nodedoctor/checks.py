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
# The network closes a ledger about every 5 s. No new ledger for this long, network-wide, is a stall.
STALL_S = 60

# Checks that decide a failing level (and so alerts and uptime), and the optional extras that
# never change the level by themselves.
CORE_CHECKS = ("sync", "peer", "container", "disk")
OPTIONAL_CHECKS = ("horizon", "history", "public")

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
        info["supported_protocol"] = (_int(root.get("core_supported_protocol_version"))
                                      or _int(root.get("supported_protocol_version")))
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


def protocol_ready(check: Check, root: Any, public_root: Any) -> Check:
    """Upgrade readiness: the network's protocol must not be newer than this node supports."""
    if check.status != OK or not isinstance(root, dict) or not isinstance(public_root, dict):
        return check
    net = _int(public_root.get("current_protocol_version"))
    sup = _int(root.get("core_supported_protocol_version")) or _int(root.get("supported_protocol_version"))
    if net is None or sup is None or net <= sup:
        return check
    return Check(check.id, check.label, FAIL,
                 f"The network runs protocol {net}, but this node only supports up to {sup}. "
                 "Update the node's container to the latest release.", check.value)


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


CHECKPOINT = 64          # stellar-core publishes one history checkpoint every 64 ledgers
ARCHIVE_STALE = 3 * CHECKPOINT


def history_fresh(check: Check, checkpoint: int | None, node_ledger: int | None) -> tuple[Check, int | None]:
    """Is the archive still publishing? Its last checkpoint is compared with the node's own
    ledger, so a node that is itself behind the network does not make the archive look stale."""
    if check.status != OK or checkpoint is None or node_ledger is None:
        return check, None
    behind = max(0, node_ledger - checkpoint)
    if behind < ARCHIVE_STALE:
        return Check(check.id, check.label, OK,
                     f"Last checkpoint {checkpoint:,}, up to date ({_ledgers(behind)} behind the node).",
                     check.value), behind
    return Check(check.id, check.label, WARN,
                 f"Not publishing: last checkpoint {checkpoint:,} is {behind:,} ledgers "
                 f"({behind // CHECKPOINT} checkpoints) behind the node.", check.value), behind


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
               "container": 15, "disk": 10, "clock": 5, "peers": 10, "consensus": 10}
    got = total = 0.0
    worst = OK
    for c in checks:
        w = weights.get(c.id)
        if w is None or c.status == UNKNOWN:
            continue
        total += w
        got += w * {OK: 1.0, WARN: 0.5, FAIL: 0.0}[c.status]
        if c.id in CORE_CHECKS and _SEVERITY[c.status] > _SEVERITY[worst]:
            worst = c.status
    if total == 0:
        return 0, UNKNOWN
    score = round(100 * got / total)
    if worst != OK:
        return score, worst
    # No core check is unhappy. Any other problem that is not one of the optional extras still
    # means "needs a look", so the headline never says healthy next to a [WARN] or [FAIL] row.
    # (A failing optional check counts too: Horizon fails only when the node can't follow the
    # network's protocol.)
    other = any(c.status == FAIL or (c.status == WARN and c.id not in OPTIONAL_CHECKS) for c in checks)
    return score, (WARN if other or score < 80 else OK)


def why(checks: list, level: str, stall: bool = False) -> str:
    """Ids of the checks behind a warn or fail level, for the events list ('' when ok)."""
    if level not in (WARN, FAIL):
        return ""
    def pick(status: str, ids=None) -> list:
        return [c["id"] for c in checks if isinstance(c, dict) and c.get("status") == status
                and (ids is None or c.get("id") in ids)
                and (status == FAIL or c.get("id") not in OPTIONAL_CHECKS)]
    got = pick(FAIL, CORE_CHECKS) if level == FAIL else (pick(WARN, CORE_CHECKS) or pick(FAIL) + pick(WARN))
    if stall and level == WARN:
        got = ["stall"]
    return ",".join(got[:4])


def _iso_ts(ts: Any) -> float | None:
    if not isinstance(ts, str):
        return None
    try:
        from datetime import datetime
        return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def network_view(ledgers: Any, fee: Any, core: dict | None = None) -> dict:
    """Recent network activity from the node's own Horizon: counts and times per ledger.
    No accounts, hashes or transaction contents are read."""
    recs = ((ledgers or {}).get("_embedded") or {}).get("records") if isinstance(ledgers, dict) else None
    rows = []
    for r in (recs if isinstance(recs, list) else [])[:120]:
        if not isinstance(r, dict):
            continue
        seq, t = _int(r.get("sequence")), _iso_ts(r.get("closed_at"))
        if seq is None or t is None:
            continue
        rows.append([seq, round(t), _int(r.get("successful_transaction_count")) or 0,
                     _int(r.get("failed_transaction_count")) or 0, _int(r.get("operation_count")) or 0])
    rows.sort()
    out: dict = {"ledgers": rows}
    if len(rows) > 1:
        span = rows[-1][1] - rows[0][1]
        n = len(rows) - 1
        tx = sum(r[2] for r in rows[1:])
        out["interval_s"] = round(span / n, 2) if span > 0 else None
        out["tx_per_ledger"] = round(tx / n, 1)
        out["ops_per_ledger"] = round(sum(r[4] for r in rows[1:]) / n, 1)
        out["tx_per_s"] = round(tx / span, 2) if span > 0 else None
        out["failed"] = sum(r[3] for r in rows[1:])
    newest = next((r for r in (recs or []) if isinstance(r, dict)), {}) if isinstance(recs, list) else {}
    for key, name in (("base_fee", "base_fee_in_stroops"), ("base_reserve", "base_reserve_in_stroops")):
        v = _int(newest.get(name))
        if v is not None:
            out[key] = v / 1e7
    for key, name in (("protocol", "protocol_version"), ("max_tx_set", "max_tx_set_size")):
        v = _int(newest.get(name))
        if v is not None:
            out[key] = v
    if isinstance(fee, dict):
        try:
            out["capacity"] = float(fee.get("ledger_capacity_usage"))
        except (TypeError, ValueError):
            pass
    if core and "error" not in core:
        keep = ("quorum", "network", "apply_ms", "apply_p99_ms", "publish_ok", "publish_fail", "bytes_in_s",
                "bytes_out_s", "contract_tx_max", "upgrade_pending", "protocol", "at")
        out["core"] = {k: core[k] for k in keep if k in core}
        if isinstance(out["core"].get("quorum"), dict):    # the set's hash is only for the change watch
            out["core"]["quorum"] = {k: v for k, v in out["core"]["quorum"].items() if k != "hash"}
    return {k: v for k, v in out.items() if v is not None}


def scan_ports(host: str, probe: Probe, timeout: float, first: int = 31400, last: int = 31409) -> dict:
    """Which of the Pi Node port range answer a TCP connect. Probed in parallel."""
    if not host:
        return {}
    from concurrent.futures import ThreadPoolExecutor
    ports = list(range(first, last + 1))
    with ThreadPoolExecutor(max_workers=len(ports)) as ex:
        res = list(ex.map(lambda p: probe(host, p, timeout), ports))
    return {str(p): bool(r) for p, r in zip(ports, res)}


def network_stall(public_root: Any, prev_public: int | None, now: float,
                  same_s: float | None = None) -> int | None:
    """Seconds the whole network has gone without a new ledger, or None when it is closing them.

    Needs two signs, so a wrong clock on this computer alone can't raise it: the public API's
    latest ledger is old, and this app has itself watched that ledger number stand still for
    STALL_S seconds (`same_s`, measured here, so it does not depend on the clock being right).
    Checks that run every few seconds, or an answer served from the 10 s cache, would
    otherwise see "no progress since the previous check" all the time."""
    if not isinstance(public_root, dict):
        return None
    age = _iso_age(public_root.get("history_latest_ledger_closed_at"), now)
    led = _int(public_root.get("history_latest_ledger")) or _int(public_root.get("core_latest_ledger"))
    if age is None or age < STALL_S or led is None or prev_public is None or led != prev_public:
        return None
    if same_s is not None and same_s < STALL_S:
        return None
    return age


def run_checks(cfg: dict, fetch: Fetch = fetch_json, probe: Probe = tcp_open, now: float | None = None,
               extra: list[Check] | None = None, prev_public: int | None = None,
               public_same_s: float | None = None) -> Report:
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

    a_check, archive_behind = history_fresh(a_check, a_ledger, h_ledger)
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
    root_url = cfg.get("horizon_url", "").rstrip("/") + "/"
    pub_url = cfg.get("public_url", "").rstrip("/") + "/"
    h_check = protocol_ready(h_check, seen.get(root_url), seen.get(pub_url))
    stall = network_stall(seen.get(pub_url), prev_public, time.time(), public_same_s)
    if stall and not unreachable and s_check.status != FAIL:
        s_check = Check("sync", "Sync", WARN,
                        f"The whole Pi network has not closed a ledger for {stall // 60} min. Your node is "
                        "waiting with everyone else; this is not a problem on your side.", lag)
    checks = [s_check, p_check, h_check, a_check, pub_check] + list(extra or [])
    score, level = score_checks(checks)
    t = now if now is not None else time.time()
    info = node_info(seen.get(root_url), seen.get(pub_url), time.time())
    if stall:
        info["network_stall_s"] = stall
    if archive_behind is not None:
        info["archive_behind"] = archive_behind
    info.update(core_peers(cfg.get("core_admin_url", ""), fetch, timeout))
    if cfg.get("port_scan", True) and not unreachable:
        info["ports"] = scan_ports(peer_host, probe, min(timeout, 1.5))
    return Report(t, score, level, local, pub_ledger, lag, checks,
                  node=peer_host, unreachable=unreachable, info=info)
