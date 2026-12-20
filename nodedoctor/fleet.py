"""Several nodes on one page.

Each extra node runs Linux Node Doctor in agent mode. This dashboard asks each agent for a
short summary (GET /api/agent/summary, token required) and shows them side by side. The
list of nodes is kept in the data folder, readable by the dashboard's user only; tokens are
never sent back to the browser, only their last 4 characters.
"""

from __future__ import annotations

import json
import os
import threading
from typing import Any, Callable

from . import settings

MAX_NODES = 12
FILE = "nodes.json"


def summary(report: dict | None, status: dict) -> dict:
    """The few numbers the Nodes page shows. Numbers and check names only."""
    r = report or {}
    info = r.get("info") or {}
    facts = status.get("facts") or {}
    core = (facts.get("core") or {}) if isinstance(facts, dict) else {}
    con = (facts.get("container") or {}) if isinstance(facts, dict) else {}
    out = {
        "version": status.get("version"),
        "node_name": status.get("node_name", ""),
        "checked_at": r.get("checked_at"),
        "score": r.get("score"),
        "level": r.get("level"),
        "lag": r.get("lag"),
        "local_ledger": r.get("local_ledger"),
        "uptime_24h": status.get("uptime_24h"),
        "failing": [c.get("label") for c in r.get("checks") or [] if isinstance(c, dict) and c.get("status") == "fail"][:6],
        "warning": [c.get("label") for c in r.get("checks") or [] if isinstance(c, dict) and c.get("status") == "warn"][:6],
        "protocol": info.get("protocol"),
        "supported_protocol": info.get("supported_protocol"),
        "network_protocol": info.get("network_protocol"),
        "peers_in": core.get("peers_in", con.get("peers_in")),
        "peers_out": core.get("peers_out", con.get("peers_out")),
    }
    return out


def _path(data_dir: str) -> str:
    return os.path.join(data_dir, FILE)


def load(data_dir: str) -> list[dict]:
    try:
        with open(_path(data_dir)) as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    return [n for n in data if isinstance(n, dict) and isinstance(n.get("url"), str)
            and isinstance(n.get("token"), str)][:MAX_NODES]


def save(data_dir: str, nodes: list[dict]) -> None:
    path = _path(data_dir)
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(nodes, f)
    os.replace(tmp, path)


def public(nodes: list[dict]) -> list[dict]:
    return [{"name": n.get("name", ""), "url": n["url"], "token_end": n["token"][-4:]} for n in nodes]


def change(data_dir: str, body: Any) -> list[dict]:
    """body: {"add": {"name", "address", "token"}} or {"remove": index}. Raises ValueError."""
    if not isinstance(body, dict):
        raise ValueError("Bad request")
    nodes = load(data_dir)
    if "remove" in body:
        i = body["remove"]
        if not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < len(nodes):
            raise ValueError("No such node")
        nodes.pop(i)
    elif isinstance(body.get("add"), dict):
        a = body["add"]
        if len(nodes) >= MAX_NODES:
            raise ValueError(f"Up to {MAX_NODES} nodes")
        name = settings.FIELDS["NODE_NAME"](str(a.get("name") or ""))
        url = settings.agent_url(str(a.get("address") or "").strip())
        if not url:
            raise ValueError("Enter the node's address, e.g. 192.168.1.20")
        token = str(a.get("token") or "").strip()
        if len(token) < 24 or len(token) > 200 or any(c.isspace() for c in token):
            raise ValueError("Paste the node's AGENT_TOKEN (from /etc/node-doctor/node-doctor.env on that node)")
        if any(n["url"] == url for n in nodes):
            raise ValueError("That node is already in the list")
        nodes.append({"name": name, "url": url, "token": token})
    else:
        raise ValueError("Bad request")
    save(data_dir, nodes)
    return public(nodes)


def fetch_all(nodes: list[dict], fetch: Callable, timeout: float = 5.0) -> list[dict]:
    """Ask every agent at once; one slow node does not hold up the others."""
    out: list[dict] = [{"name": n.get("name", ""), "url": n["url"], "ok": False, "error": "No answer in time."}
                       for n in nodes]

    def one(i: int, n: dict) -> None:
        base = {"name": n.get("name", ""), "url": n["url"]}
        try:
            data = fetch(n["url"] + "/api/agent/summary", n["token"], timeout)
            if not isinstance(data, dict):
                raise ValueError("bad reply")
            base.update({k: data.get(k) for k in summary(None, {}).keys()})
            base["ok"] = True
        except Exception as e:  # noqa: BLE001 - shown on the page, never raised
            code = getattr(e, "code", None)
            base.update(ok=False, error="The agent refused the token." if code == 401 else
                        "Not found: that node runs a Node Doctor older than 0.7.0." if code == 404 else
                        f"Can't reach it ({type(e).__name__}).")
        out[i] = base

    threads = [threading.Thread(target=one, args=(i, n), daemon=True) for i, n in enumerate(nodes)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout + 1)
    return out
