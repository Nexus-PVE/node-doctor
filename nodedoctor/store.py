"""Small SQLite history of check results, kept in the app's own named volume."""

from __future__ import annotations

import json
import sqlite3
import threading
import time

KEEP_SECONDS = 7 * 24 * 3600


class Store:
    def __init__(self, path: str):
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS samples ("
            " t REAL PRIMARY KEY, score INTEGER, level TEXT,"
            " local_ledger INTEGER, public_ledger INTEGER, lag INTEGER, report TEXT)"
        )
        self._db.commit()

    def add(self, report: dict) -> None:
        with self._lock:
            self._db.execute(
                "INSERT OR REPLACE INTO samples VALUES (?,?,?,?,?,?,?)",
                (report["checked_at"], report["score"], report["level"], report["local_ledger"],
                 report["public_ledger"], report["lag"], json.dumps(report)),
            )
            self._db.execute("DELETE FROM samples WHERE t < ?", (time.time() - KEEP_SECONDS,))
            self._db.commit()

    def clear(self) -> None:
        """Forget all samples, e.g. after the app is pointed at a different node."""
        with self._lock:
            self._db.execute("DELETE FROM samples")
            self._db.commit()

    def latest(self) -> dict | None:
        with self._lock:
            row = self._db.execute("SELECT report FROM samples ORDER BY t DESC LIMIT 1").fetchone()
        return json.loads(row[0]) if row else None

    def history(self, since_seconds: float = 24 * 3600) -> list[dict]:
        with self._lock:
            rows = self._db.execute(
                "SELECT t, score, level, local_ledger, public_ledger, lag FROM samples"
                " WHERE t >= ? ORDER BY t", (time.time() - since_seconds,)
            ).fetchall()
        keys = ("t", "score", "level", "local_ledger", "public_ledger", "lag")
        return [dict(zip(keys, r)) for r in rows]

    def uptime(self, since_seconds: float = 24 * 3600) -> float | None:
        """Share of samples in the window where the node was not failing."""
        h = self.history(since_seconds)
        if not h:
            return None
        return sum(1 for s in h if s["level"] != "fail") / len(h)

    def report(self, now: float | None = None, interval: float = 60.0, days: int = 7, utc_offset_s: int = 0) -> dict:
        """Uptime per calendar day and the list of incidents for the kept history.

        An incident is a run of failing checks. Time when Node Doctor itself was not
        running (a gap between samples) is "not monitored": it counts neither as healthy
        nor as down, and it ends an open incident at the last sample before the gap.
        Days are calendar days in the viewer's time zone (utc_offset_s east of UTC).
        """
        now = time.time() if now is None else now
        t0 = now - days * 86400
        gap = max(3 * interval, 900)
        today = (now + utc_offset_s) // 86400 * 86400 - utc_offset_s
        with self._lock:
            rows = self._db.execute("SELECT t, level FROM samples WHERE t >= ? AND t <= ? ORDER BY t", (t0, now)).fetchall()

        def counter(start: float) -> dict:
            return {"start": start, "n": 0, "ok": 0, "warn": 0, "fail": 0, "monitored_s": 0}
        buckets = [counter(today - (days - 1 - i) * 86400) for i in range(days)]
        day, week = counter(now - 86400), counter(t0)
        incidents: list[dict] = []
        cur = None
        prev = None
        for t, lvl in rows:
            i = int((t - buckets[0]["start"]) // 86400)
            hit = [week] + ([day] if t >= day["start"] else []) + ([buckets[i]] if 0 <= i < days else [])
            gapped = prev is not None and t - prev > gap
            for b in hit:
                b["n"] += 1
                b[lvl if lvl in ("ok", "fail") else "warn"] += 1
                if prev is not None and not gapped:
                    b["monitored_s"] += t - prev
            if gapped and cur:
                cur.update(end=prev, cut=True)
                incidents.append(cur)
                cur = None
            if lvl == "fail":
                cur = cur or {"start": t, "end": None, "cut": False}
            elif cur:
                cur["end"] = t
                incidents.append(cur)
                cur = None
            prev = t
        if cur:
            if now - prev > gap:
                cur.update(end=prev, cut=True)
            incidents.append(cur)
        for inc in incidents:
            inc["ongoing"] = inc["end"] is None
            inc["duration_s"] = round((now if inc["end"] is None else inc["end"]) - inc["start"])
        recent = incidents[::-1][:20]
        with self._lock:
            for inc in recent:
                row = self._db.execute("SELECT report FROM samples WHERE t = ?", (inc["start"],)).fetchone()
                try:
                    checks = (json.loads(row[0]).get("checks") or []) if row else []
                except (TypeError, ValueError):
                    checks = []
                inc["checks"] = [str(c.get("label", c.get("id", "")))[:40] for c in checks
                                 if isinstance(c, dict) and c.get("status") == "fail"][:6]
        for b in buckets + [day, week]:
            b["monitored_s"] = round(min(b["monitored_s"], 86400 if b in buckets else now - b["start"]))
            b["uptime"] = None if not b["n"] else round(100 * (b["n"] - b["fail"]) / b["n"], 2)
            ends = [(now if i["end"] is None else i["end"], i["start"]) for i in incidents]
            hi = b["start"] + 86400 if b in buckets else now
            over = [(min(e, hi), max(st, b["start"])) for e, st in ends if e >= b["start"] and st < hi]
            b["incidents"] = len(over)
            b["down_s"] = round(sum(e - st for e, st in over))
        return {"now": now, "days": buckets, "day": day, "week": week,
                "incidents": recent, "incident_count": len(incidents)}
