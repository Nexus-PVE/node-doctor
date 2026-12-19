"""Node Doctor web server: dashboard, JSON API and a background checker.

Standard library only, so the image stays small and has no third-party code.
"""

from __future__ import annotations

import json
import mimetypes
import os
import socket
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import alerts, checks, doctor
from .store import Store

STATIC = Path(__file__).parent / "static"
VERSION = "0.1.2"


def default_gateway(route_file: str = "/proc/net/route") -> str:
    """The container's default gateway (the Docker host on a Linux bridge network), or ''."""
    try:
        with open(route_file) as f:
            for line in f.readlines()[1:]:
                parts = line.split()
                if len(parts) > 2 and parts[1] == "00000000":
                    g = int(parts[2], 16)
                    return ".".join(str((g >> s) & 255) for s in (0, 8, 16, 24))
    except OSError:
        pass
    return ""


def resolve_node(node: str, resolve=socket.gethostbyname, gateway=default_gateway) -> str:
    """Docker Desktop (Windows, macOS) defines host.docker.internal; plain Docker on Linux
    often does not. In that case fall back to the bridge gateway, which is the host."""
    if node != "host.docker.internal":
        return node
    try:
        resolve(node)
        return node
    except OSError:
        return gateway() or node


def load_config(env: dict | None = None) -> dict:
    e = os.environ if env is None else env
    node = e.get("NODE_HOST", "host.docker.internal").strip()
    if env is None:
        node = resolve_node(node)
    cfg = {
        "horizon_url": e.get("NODE_HORIZON_URL") or (f"http://{node}:31401" if node else ""),
        "history_url": e.get("NODE_HISTORY_URL")
        or (f"http://{node}:31403/.well-known/stellar-history.json" if node else ""),
        "peer_host": e.get("NODE_PEER_HOST", node),
        "peer_port": int(e.get("NODE_PEER_PORT", "31402") or 31402),
        "core_admin_url": e.get("CORE_ADMIN_URL", "").strip() if e.get("PEER_DETAILS", "off") == "on" else "",
        "public_url": e.get("PUBLIC_HORIZON_URL", "https://api.mainnet.minepi.com"),
        "interval": max(15, int(e.get("CHECK_INTERVAL", "60") or 60)),
        "timeout": float(e.get("CHECK_TIMEOUT", "4") or 4),
        "ai_mode": e.get("AI_MODE", "rules"),
        "ai_base_url": e.get("AI_BASE_URL", ""),
        "ai_model": e.get("AI_MODEL", ""),
        "ai_api_key": e.get("AI_API_KEY", ""),
        "alert_url": e.get("ALERT_WEBHOOK_URL", "").strip(),
        "data_dir": e.get("DATA_DIR", "/data"),
        "port": int(e.get("PORT", "8080") or 8080),
    }
    if cfg["ai_mode"] == "rules":
        cfg["ai_base_url"] = cfg["ai_model"] = ""
    return cfg


class App:
    def __init__(self, cfg: dict, store: Store, fetch=checks.fetch_json, probe=checks.tcp_open):
        self.cfg, self.store, self.fetch, self.probe = cfg, store, fetch, probe
        self._stop = threading.Event()
        self.alerter = alerts.Alerter(cfg.get("alert_url", ""))

    def check_once(self) -> dict:
        report = checks.run_checks(self.cfg, self.fetch, self.probe).to_dict()
        self.store.add(report)
        self.alerter.observe(report)
        return report

    def loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.check_once()
            except Exception as e:  # noqa: BLE001 - keep the loop alive
                print(f"check failed: {type(e).__name__}: {e}", flush=True)
            self._stop.wait(self.cfg["interval"])

    def status(self) -> dict:
        latest = self.store.latest() or self.check_once()
        up = self.store.uptime()
        hist = self.store.history()
        span = (hist[-1]["t"] - hist[0]["t"]) if len(hist) > 1 else 0
        return {"version": VERSION, "report": latest,
                "uptime_24h": None if up is None else round(up * 100, 1),
                "monitored_seconds": round(span),
                "interval": self.cfg["interval"],
                "ai": "ai" if self.cfg["ai_base_url"] else "rules"}

    def diagnose(self) -> dict:
        report = self.store.latest() or self.check_once()
        up = self.store.uptime()
        hint = "" if up is None else f"Healthy {up * 100:.0f}% of the last 24 hours."
        return doctor.ai_diagnosis(report, self.cfg, hint)


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        server_version = f"NodeDoctor/{VERSION}"

        def log_message(self, fmt, *args):  # quieter logs, no client IPs
            pass

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code=200):
            self._send(code, json.dumps(obj).encode(), "application/json")

        def do_GET(self):  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path == "/api/status":
                return self._json(app.status())
            if path == "/api/history":
                return self._json({"samples": app.store.history()})
            if path == "/healthz":
                return self._json({"ok": True})
            name = "index.html" if path in ("/", "") else path.lstrip("/")
            target = (STATIC / name).resolve()
            if STATIC.resolve() not in target.parents or not target.is_file():
                return self._send(HTTPStatus.NOT_FOUND, b"not found", "text/plain")
            ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            self._send(200, target.read_bytes(), ctype)

        def do_POST(self):  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path == "/api/check":
                return self._json(app.check_once())
            if path == "/api/diagnose":
                return self._json(app.diagnose())
            self._send(HTTPStatus.NOT_FOUND, b"not found", "text/plain")

    return Handler


def main() -> None:
    cfg = load_config()
    Path(cfg["data_dir"]).mkdir(parents=True, exist_ok=True)
    app = App(cfg, Store(str(Path(cfg["data_dir"]) / "history.db")))
    threading.Thread(target=app.loop, daemon=True).start()
    srv = ThreadingHTTPServer(("0.0.0.0", cfg["port"]), make_handler(app))
    print(f"Node Doctor {VERSION} on :{cfg['port']}, checking every {cfg['interval']}s", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
