"""Small SQLite history of check results, kept in the app's own named volume."""

from __future__ import annotations

import json
import sqlite3
import threading
import time

from .checks import why as checks_why

def _marked(marks: list, t: float) -> bool:
    """Is time t inside a period marked as a false alarm? (start inclusive, stop exclusive)"""
    return any(a <= t < b for a, b in marks)


RES_KEYS = ("load", "mem", "swap", "ccpu", "cmem")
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
        cols = [r[1] for r in self._db.execute("PRAGMA table_info(samples)")]
        if "stall" not in cols:  # added in 0.6.0: the whole network had stopped closing ledgers
            self._db.execute("ALTER TABLE samples ADD COLUMN stall INTEGER DEFAULT 0")
        if "maint" not in cols:  # added in 0.7.2: taken during maintenance mode
            self._db.execute("ALTER TABLE samples ADD COLUMN maint INTEGER DEFAULT 0")
        if "why" not in cols:    # added in 0.9.0: which checks were behind a warn or fail level
            self._db.execute("ALTER TABLE samples ADD COLUMN why TEXT DEFAULT ''")
            # Older samples kept their full report, so their reason can still be worked out.
            for t, lvl, stall, rep in self._db.execute(
                    "SELECT t, level, stall, report FROM samples WHERE level IN ('warn', 'fail')").fetchall():
                try:
                    w = checks_why(json.loads(rep).get("checks") or [], lvl, bool(stall))
                except (TypeError, ValueError, AttributeError):
                    continue
                if w:
                    self._db.execute("UPDATE samples SET why = ? WHERE t = ?", (w, t))
        self._db.execute("CREATE TABLE IF NOT EXISTS disks (t REAL, path TEXT, free REAL, total REAL)")
        # added in 0.9.4: past warning or failure periods the operator marked as false alarms
        self._db.execute("CREATE TABLE IF NOT EXISTS false_alarms"
                         " (start REAL PRIMARY KEY, stop REAL, kind TEXT, why TEXT, at REAL)")
        # added in 0.9.1: load, memory, swap and the node container's CPU and memory, every 5 minutes
        self._db.execute("CREATE TABLE IF NOT EXISTS resources"
                         " (t REAL PRIMARY KEY, load REAL, mem REAL, swap REAL, ccpu REAL, cmem REAL)")
        self._db.commit()

    def add(self, report: dict) -> None:
        stall = 1 if (report.get("info") or {}).get("network_stall_s") else 0
        maint = 1 if report.get("maintenance") else 0
        why = checks_why(report.get("checks") or [], report["level"], bool(stall))
        with self._lock:
            self._db.execute(
                "INSERT OR REPLACE INTO samples (t, score, level, local_ledger, public_ledger, lag, report, stall, maint, why)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                (report["checked_at"], report["score"], report["level"], report["local_ledger"],
                 report["public_ledger"], report["lag"], json.dumps(report), stall, maint, why),
            )
            self._db.execute("DELETE FROM samples WHERE t < ?", (time.time() - KEEP_SECONDS,))
            self._db.commit()

    def add_disks(self, disks: list, now: float | None = None, every: float = 600.0) -> None:
        """Keep free space per watched folder, at most once per `every` seconds, for the forecast."""
        now = time.time() if now is None else now
        with self._lock:
            for d in disks or []:
                if not isinstance(d, dict) or not isinstance(d.get("free"), (int, float)) or not d.get("path"):
                    continue
                last = self._db.execute("SELECT MAX(t) FROM disks WHERE path = ?", (str(d["path"]),)).fetchone()[0]
                if last is not None and now - last < every:
                    continue
                self._db.execute("INSERT INTO disks VALUES (?,?,?,?)",
                                 (now, str(d["path"]), float(d["free"]), float(d.get("total") or 0)))
            self._db.execute("DELETE FROM disks WHERE t < ?", (now - KEEP_SECONDS,))
            self._db.commit()

    def disk_trend(self, now: float | None = None, min_span: float = 12 * 3600) -> dict:
        """Per folder: how fast free space shrinks (least squares over the kept days) and
        how many days are left at that rate. No forecast until `min_span` of data exists."""
        now = time.time() if now is None else now
        out: dict = {}
        with self._lock:
            paths = [r[0] for r in self._db.execute("SELECT DISTINCT path FROM disks")]
            for p in paths:
                rows = self._db.execute("SELECT t, free FROM disks WHERE path = ? AND t >= ? ORDER BY t",
                                        (p, now - KEEP_SECONDS)).fetchall()
                if len(rows) < 6 or rows[-1][0] - rows[0][0] < min_span:
                    continue
                n = len(rows)
                mt = sum(r[0] for r in rows) / n
                mf = sum(r[1] for r in rows) / n
                var = sum((r[0] - mt) ** 2 for r in rows)
                slope = sum((r[0] - mt) * (r[1] - mf) for r in rows) / var if var else 0.0  # bytes per second
                use_day = -slope * 86400
                free = rows[-1][1]
                out[p] = {"free": free, "use_per_day": round(use_day), "span_s": round(rows[-1][0] - rows[0][0]),
                          "days_left": round(free / use_day, 1) if use_day > 1e6 else None}
        return out

    def add_resources(self, host: dict | None, container: dict | None, now: float | None = None,
                      every: float = 300.0) -> bool:
        """Keep one reading of the machine's load, memory and swap and of the node container's
        CPU and memory per `every` seconds, for the Trends window. Numbers only."""
        now = time.time() if now is None else now
        host, container = host or {}, container or {}

        def num(v):
            return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None
        load = host.get("load")
        row = (num(load[0]) if isinstance(load, list) and load else None, num(host.get("mem_used_pct")),
               num(host.get("swap_used_pct")), num(container.get("cpu_pct")), num(container.get("mem_pct")))
        if all(v is None for v in row):
            return False
        with self._lock:
            last = self._db.execute("SELECT MAX(t) FROM resources").fetchone()[0]
            if last is not None and now - last < every:
                return False
            self._db.execute("INSERT OR REPLACE INTO resources VALUES (?,?,?,?,?,?)", (now,) + row)
            self._db.execute("DELETE FROM resources WHERE t < ?", (now - KEEP_SECONDS,))
            self._db.commit()
        return True

    def resources(self, hours: int = 24, now: float | None = None, points: int = 288) -> dict:
        """Readings for the last `hours` (24 or 168), averaged into at most `points` steps, with
        the average and the peak of each number, and how fast memory use is rising per day
        (least squares; only once two days of readings exist)."""
        now = time.time() if now is None else now
        hours = 168 if hours >= 168 else 24
        t0 = now - hours * 3600
        with self._lock:
            rows = self._db.execute("SELECT t, load, mem, swap, ccpu, cmem FROM resources WHERE t >= ? AND t <= ? ORDER BY t",
                                    (t0, now)).fetchall()
        step = hours * 3600 / points
        buckets: dict = {}
        for r in rows:
            buckets.setdefault(int((r[0] - t0) // step), []).append(r)
        series = []
        for i in sorted(buckets):
            got = buckets[i]
            point = {"t": round(sum(r[0] for r in got) / len(got))}
            for k, key in enumerate(RES_KEYS, start=1):
                vals = [r[k] for r in got if r[k] is not None]
                point[key] = round(sum(vals) / len(vals), 2) if vals else None
            series.append(point)
        summary = {}
        for k, key in enumerate(RES_KEYS, start=1):
            vals = [r[k] for r in rows if r[k] is not None]
            if vals:
                summary[key] = {"avg": round(sum(vals) / len(vals), 2), "max": round(max(vals), 2), "now": round(vals[-1], 2)}
        rising = {}
        for k, key in ((2, "mem"), (3, "swap")):
            pts = [(r[0], r[k]) for r in rows if r[k] is not None]
            if len(pts) >= 12 and pts[-1][0] - pts[0][0] >= 2 * 86400:
                n = len(pts)
                mt, mv = sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n
                var = sum((p[0] - mt) ** 2 for p in pts)
                rising[key] = round(sum((p[0] - mt) * (p[1] - mv) for p in pts) / var * 86400, 2) if var else 0.0
        return {"hours": hours, "now": now, "series": series, "summary": summary, "per_day": rising,
                "span_s": round(rows[-1][0] - rows[0][0]) if len(rows) > 1 else 0}

    def clear(self) -> None:
        """Forget all samples, e.g. after the app is pointed at a different node."""
        with self._lock:
            self._db.execute("DELETE FROM samples")
            self._db.execute("DELETE FROM resources")
            self._db.execute("DELETE FROM false_alarms")
            self._db.commit()

    def latest(self) -> dict | None:
        with self._lock:
            row = self._db.execute("SELECT report FROM samples ORDER BY t DESC LIMIT 1").fetchone()
        return json.loads(row[0]) if row else None

    def history(self, since_seconds: float = 24 * 3600) -> list[dict]:
        with self._lock:
            rows = self._db.execute(
                "SELECT t, score, level, local_ledger, public_ledger, lag, maint, why FROM samples"
                " WHERE t >= ? ORDER BY t", (time.time() - since_seconds,)
            ).fetchall()
        keys = ("t", "score", "level", "local_ledger", "public_ledger", "lag", "maint", "why")
        out = [dict(zip(keys, r)) for r in rows]
        marks = self._marks()
        for s in out:
            if s["level"] != "ok" and _marked(marks, s["t"]):
                s.update(level="ok", why="", false_alarm=1)
        return out

    # --- false alarms -------------------------------------------------------------------
    def _marks(self) -> list:
        with self._lock:
            return self._db.execute("SELECT start, stop FROM false_alarms ORDER BY start").fetchall()

    def _raw_rows(self, t0: float, now: float) -> list:
        with self._lock:
            return self._db.execute("SELECT t, level, stall, maint, why FROM samples WHERE t >= ? AND t <= ? ORDER BY t",
                                    (t0, now)).fetchall()

    def alarm_periods(self, now: float | None = None, interval: float = 60.0, days: int = 7) -> list:
        """Every run of warnings and every run of failures as recorded, before any false-alarm
        mark is applied: kind ("warn" or "fail"), start, stop (None while it is still going) and
        the checks behind it. A pause of the whole Pi network is not a period of the node's."""
        now = time.time() if now is None else now
        gap = max(3 * interval, 900)
        runs, cur, prev = [], None, None

        def close(stop):
            nonlocal cur
            if cur:
                cur["stop"] = stop
                cur["why"] = [k for k, _ in sorted(cur.pop("_why").items(), key=lambda kv: -kv[1])][:3]
                runs.append(cur)
                cur = None
        for t, lvl, stall, maint, why in self._raw_rows(now - days * 86400, now):
            kind = None if maint or stall or lvl == "ok" else "fail" if lvl == "fail" else "warn"
            if prev is not None and t - prev > gap:
                close(prev + 0.001)                # Node Doctor stopped: the period ends with its last sample
            if cur and cur["kind"] != kind:
                close(t)
            if kind and not cur:
                cur = {"kind": kind, "start": t, "_why": {}}
            if cur:
                for w in (why or "").split(","):
                    if w:
                        cur["_why"][w] = cur["_why"].get(w, 0) + 1
            prev = t
        if cur:
            close(prev + 0.001 if now - prev > gap else None)
        return runs

    def mark_false_alarm(self, start: float, kind: str, now: float | None = None, interval: float = 60.0) -> dict:
        """Mark the recorded warning or failure period that began at `start` as a false alarm.
        Only a period that exists in the history and has ended can be marked."""
        now = time.time() if now is None else now
        for p in self.alarm_periods(now, interval):
            if p["kind"] == kind and abs(p["start"] - start) < 1.0:
                if p["stop"] is None:
                    raise ValueError("This one is still going. Mark it after it has ended.")
                with self._lock:
                    self._db.execute("INSERT OR REPLACE INTO false_alarms VALUES (?,?,?,?,?)",
                                     (p["start"], p["stop"], kind, ",".join(p["why"]), now))
                    self._db.execute("DELETE FROM false_alarms WHERE stop < ?", (now - KEEP_SECONDS - 86400,))
                    self._db.commit()
                return p
        raise ValueError("No such period in the history.")

    def unmark_false_alarm(self, start: float) -> bool:
        with self._lock:
            n = self._db.execute("DELETE FROM false_alarms WHERE ABS(start - ?) < 1.0", (start,)).rowcount
            self._db.commit()
        return bool(n)

    def false_alarms(self, since: float = 0.0) -> list:
        with self._lock:
            rows = self._db.execute("SELECT start, stop, kind, why FROM false_alarms WHERE stop >= ? ORDER BY start DESC",
                                    (since,)).fetchall()
        return [{"start": r[0], "stop": r[1], "kind": r[2], "why": [w for w in (r[3] or "").split(",") if w],
                 "duration_s": round(r[1] - r[0])} for r in rows]

    def uptime(self, since_seconds: float = 24 * 3600) -> float | None:
        """Share of samples in the window where the node was not failing."""
        h = [s for s in self.history(since_seconds) if not s.get("maint")]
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
        # A period marked as a false alarm counts as healthy; how long was marked is kept apart.
        marks = self._marks()
        rows = [(t, "ok", stall, maint, "", True) if lvl != "ok" and not maint and _marked(marks, t)
                else (t, lvl, stall, maint, why, False) for t, lvl, stall, maint, why in self._raw_rows(t0, now)]

        def counter(start: float) -> dict:
            return {"start": start, "n": 0, "ok": 0, "warn": 0, "fail": 0, "monitored_s": 0, "warn_s": 0, "warn_why": {},
                    "false_alarm_s": 0}
        buckets = [counter(today - (days - 1 - i) * 86400) for i in range(days)]
        day, week = counter(now - 86400), counter(t0)
        incidents: list[dict] = []
        stalls: list[dict] = []
        cur = None
        scur = None
        prev = None
        maint_s = 0.0
        last_maint = None
        prev_lvl, prev_why, prev_fa = None, "", False
        for t, lvl, stall, maint, why, fa in rows:
            if maint:
                # Planned work: neither healthy nor down. Skipping the sample leaves a gap, so a
                # long maintenance window ends an open incident like "not monitored" time does.
                if last_maint is not None and t - last_maint <= gap:
                    maint_s += t - last_maint
                last_maint = t
                continue
            last_maint = None
            i = int((t - buckets[0]["start"]) // 86400)
            hit = [week] + ([day] if t >= day["start"] else []) + ([buckets[i]] if 0 <= i < days else [])
            gapped = prev is not None and t - prev > gap
            for b in hit:
                b["n"] += 1
                b[lvl if lvl in ("ok", "fail") else "warn"] += 1
                if prev is not None and not gapped:
                    b["monitored_s"] += t - prev
                    if prev_fa:
                        b["false_alarm_s"] += t - prev
                    if prev_lvl not in ("ok", "fail"):      # time spent with a warning, and why
                        b["warn_s"] += t - prev
                        for w in (prev_why or "").split(","):
                            if w:
                                b["warn_why"][w] = b["warn_why"].get(w, 0) + (t - prev)
            if gapped and cur:
                cur.update(end=prev, cut=True)
                incidents.append(cur)
                cur = None
            if gapped and scur:
                scur.update(end=prev, cut=True)
                stalls.append(scur)
                scur = None
            if stall:
                scur = scur or {"start": t, "end": None, "cut": False}
            elif scur:
                scur["end"] = t
                stalls.append(scur)
                scur = None
            if lvl == "fail":
                cur = cur or {"start": t, "end": None, "cut": False}
            elif cur:
                cur["end"] = t
                incidents.append(cur)
                cur = None
            prev, prev_lvl, prev_why, prev_fa = t, lvl, why, fa
        for run, into in ((cur, incidents), (scur, stalls)):
            if run:
                if now - prev > gap:
                    run.update(end=prev, cut=True)
                into.append(run)

        def stop(i: dict) -> float:
            return now if i["end"] is None else i["end"]
        # A failure while the whole network had stopped is the network's, not the node's.
        for inc in incidents:
            inc["cause"] = "network" if any(st["start"] <= stop(inc) and stop(st) >= inc["start"] for st in stalls) else "node"
        for st in stalls:
            if not any(i["cause"] == "network" and i["start"] <= stop(st) and stop(i) >= st["start"] for i in incidents):
                st["cause"] = "network"
                st["stall_only"] = True
                incidents.append(st)
        incidents.sort(key=lambda i: i["start"])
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
            b["warn_s"] = round(b["warn_s"])
            b["false_alarm_s"] = round(b["false_alarm_s"])
            b["warn_why"] = [k for k, _ in sorted(b["warn_why"].items(), key=lambda kv: -kv[1])][:3]
            ends = [(stop(i), i["start"]) for i in incidents if i["cause"] == "node"]
            hi = b["start"] + 86400 if b in buckets else now
            over = [(min(e, hi), max(st, b["start"])) for e, st in ends if e >= b["start"] and st < hi]
            b["incidents"] = len(over)
            b["stalls"] = sum(1 for i in incidents if i["cause"] == "network" and stop(i) >= b["start"] and i["start"] < hi)
            b["down_s"] = round(sum(e - st for e, st in over))
        # Warning periods still counted (newest first), and what was marked, so it can be undone.
        warnings = [dict(p, ongoing=p["stop"] is None, duration_s=round((now if p["stop"] is None else p["stop"]) - p["start"]))
                    for p in self.alarm_periods(now, interval, days)
                    if p["kind"] == "warn" and not _marked(marks, p["start"])][::-1][:20]
        return {"now": now, "days": buckets, "day": day, "week": week, "maintenance_s": round(maint_s),
                "incidents": recent, "incident_count": len(incidents),
                "warnings": warnings, "false_alarms": self.false_alarms(t0)[:20]}
