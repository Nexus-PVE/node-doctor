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
