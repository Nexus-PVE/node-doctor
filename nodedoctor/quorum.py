"""Watch for changes in the node's quorum set and in the safety of the wider quorum.

Works only from numbers stellar-core already reports and Node Doctor already collects: how many
validators are in this node's quorum set, at how many failures it stops, the short hash of the
set, the size of the wider (transitive) quorum and whether all its groups overlap. No validator
names, node ids or addresses are read or kept.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

KEEP_EVENTS = 30
CONFIRM = 2          # a new state must be seen in this many separate readings before it counts


def _int(v):
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def state(core: dict | None) -> dict | None:
    """The part of the helper's stellar-core summary that should stay the same from day to day."""
    if not isinstance(core, dict) or "error" in core:
        return None
    q = core.get("quorum") if isinstance(core.get("quorum"), dict) else {}
    counts = [_int(q.get(k)) for k in ("agree", "missing", "disagree", "delayed")]
    if counts[0] is None:
        return None
    total = sum(c or 0 for c in counts)
    if total <= 0:
        return None
    nw = core.get("network") if isinstance(core.get("network"), dict) else {}
    h = q.get("hash")
    return {"total": total, "fail_at": _int(q.get("fail_at")),
            "hash": h if isinstance(h, str) and h else None,
            "nodes": _int(nw.get("nodes")),
            "intersection": nw.get("intersection") if isinstance(nw.get("intersection"), bool) else None}


def diff(old: dict, new: dict, now: float) -> list:
    """Events between two confirmed states. A value the node stopped reporting is not a change."""
    out = []
    o_set, n_set = (old["total"], old.get("fail_at")), (new["total"], new.get("fail_at"))
    hash_moved = bool(old.get("hash") and new.get("hash") and old["hash"] != new["hash"])
    if o_set != n_set or hash_moved:
        out.append({"t": now, "kind": "set", "old": {"total": o_set[0], "fail_at": o_set[1]},
                    "new": {"total": n_set[0], "fail_at": n_set[1]}})
    if old.get("intersection") is True and new.get("intersection") is False:
        out.append({"t": now, "kind": "split"})
    if old.get("intersection") is False and new.get("intersection") is True:
        out.append({"t": now, "kind": "joined"})
    if old.get("nodes") is not None and new.get("nodes") is not None and old["nodes"] != new["nodes"]:
        out.append({"t": now, "kind": "nodes", "old": old["nodes"], "new": new["nodes"]})
    return out


def clean_events(events) -> list:
    """Events as safe plain values, whoever sent them (also used for an agent's answer)."""
    out = []
    for e in events if isinstance(events, list) else []:
        if not isinstance(e, dict) or e.get("kind") not in ("set", "split", "joined", "nodes"):
            continue
        t = e.get("t")
        if not isinstance(t, (int, float)) or isinstance(t, bool):
            continue
        item = {"t": float(t), "kind": e["kind"]}
        if e["kind"] == "set":
            o, n = e.get("old"), e.get("new")
            if not (isinstance(o, dict) and isinstance(n, dict) and _int(o.get("total")) and _int(n.get("total"))):
                continue
            item["old"] = {"total": o["total"], "fail_at": _int(o.get("fail_at"))}
            item["new"] = {"total": n["total"], "fail_at": _int(n.get("fail_at"))}
        if e["kind"] == "nodes":
            if _int(e.get("old")) is None or _int(e.get("new")) is None:
                continue
            item["old"], item["new"] = e["old"], e["new"]
        out.append(item)
    return out[-KEEP_EVENTS:]


class Watch:
    """Remembers the last confirmed state in `path` and returns the events of each change."""

    def __init__(self, path: str | os.PathLike, confirm: int = CONFIRM, clock=time.time):
        self.path, self.confirm, self.clock = Path(path), max(1, confirm), clock
        self.data = self._load()

    def _load(self) -> dict:
        try:
            d = json.loads(self.path.read_text())
        except (OSError, ValueError):
            d = {}
        if not isinstance(d, dict) or not isinstance(d.get("state"), dict) or not _int(d["state"].get("total")):
            return {"state": None, "since": None, "pending": None, "events": []}
        since = d.get("since")
        return {"state": d["state"], "since": since if isinstance(since, (int, float)) else None,
                "pending": None, "events": clean_events(d.get("events"))}

    def _save(self) -> None:
        try:
            tmp = self.path.with_suffix(".tmp")
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as f:
                json.dump({"state": self.data["state"], "since": self.data["since"], "events": self.data["events"]}, f)
            os.replace(tmp, self.path)
        except OSError:
            pass     # a read-only data folder must not stop the checks

    def observe(self, core: dict | None) -> list:
        """Feed the newest stellar-core summary; returns the events it confirms (usually none)."""
        new = state(core)
        if new is None:
            return []
        now = self.clock()
        at = core.get("at") if isinstance(core.get("at"), (int, float)) else now
        if self.data["state"] is None:
            self.data.update(state=new, since=now, pending=None)
            self._save()
            return []
        if not diff(self.data["state"], new, now):
            self.data["pending"] = None
            return []
        p = self.data["pending"]
        if p is None or p["state"] != new:
            p = self.data["pending"] = {"state": new, "seen": []}
        if at not in p["seen"]:
            p["seen"].append(at)
        if len(p["seen"]) < self.confirm:
            return []
        events = diff(self.data["state"], new, now)
        # Keep a value the node stopped reporting, so its next appearance is still compared.
        merged = {k: (new[k] if new[k] is not None else self.data["state"].get(k)) for k in new}
        self.data.update(state=merged, pending=None, events=(self.data["events"] + events)[-KEEP_EVENTS:])
        self._save()
        return events

    def view(self) -> dict:
        return {"since": self.data["since"], "events": list(self.data["events"])}

    def clear(self) -> None:
        self.data = {"state": None, "since": None, "pending": None, "events": []}
        try:
            self.path.unlink()
        except OSError:
            pass
