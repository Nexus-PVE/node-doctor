"""Node Doctor web server: dashboard, JSON API and a background checker.

Standard library only, so the image stays small and has no third-party code.
"""

from __future__ import annotations

import hmac
import json
import mimetypes
import os
import socket
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import alerts, checks, doctor, system
from .store import Store

STATIC = Path(__file__).parent / "static"
VERSION = "0.2.0"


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
        "bind": e.get("BIND", "0.0.0.0").strip() or "0.0.0.0",
        "host_stats": e.get("HOST_STATS", "off") == "on",
        "facts_file": e.get("FACTS_FILE", "").strip(),
        "port_scan": e.get("PORT_SCAN", "on") != "off",
        "demo": e.get("DEMO", "off") == "on",
        # This machine serves its facts to a remote dashboard (Linux node side).
        "agent_token": e.get("AGENT_TOKEN", "").strip(),
        "agent_bind": e.get("AGENT_BIND", "").strip(),
        "agent_port": int(e.get("AGENT_PORT", "18432") or 18432),
        # This dashboard reads facts from a remote agent (Pi Desktop side).
        "agent_url": e.get("AGENT_URL", "").strip().rstrip("/"),
        "remote_token": e.get("REMOTE_AGENT_TOKEN", "").strip(),
    }
    if cfg["ai_mode"] == "rules":
        cfg["ai_base_url"] = cfg["ai_model"] = ""
    return cfg


def fetch_agent(url: str, token: str, timeout: float):
    import urllib.request
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}",
                                               "User-Agent": f"NodeDoctor/{VERSION}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (operator-configured URL)
        return json.loads(r.read(500_000).decode("utf-8"))


def make_agent_handler(app: "App"):
    """Second listener on the Linux node: serves only GET /api/agent/facts, token required."""
    token = app.cfg["agent_token"].encode()

    class AgentHandler(BaseHTTPRequestHandler):
        server_version = "NodeDoctorAgent"

        def log_message(self, fmt, *args):
            pass

        def _send(self, code: int, obj) -> None:
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):  # noqa: N802
            if self.path.split("?", 1)[0] != "/api/agent/facts":
                return self._send(404, {"error": "not found"})
            got = self.headers.get("Authorization", "").removeprefix("Bearer ").strip().encode()
            if not token or not hmac.compare_digest(got, token):
                return self._send(401, {"error": "token required"})
            return self._send(200, app.agent_payload())

    return AgentHandler


def public_facts(facts: dict | None) -> dict | None:
    """The helper's facts minus host paths of the node's data folders."""
    if facts is None:
        return None
    out = dict(facts)
    c = dict(out.get("container") or {})
    c.pop("data_mounts", None)
    out["container"] = c
    return out


class App:
    def __init__(self, cfg: dict, store: Store, fetch=checks.fetch_json, probe=checks.tcp_open,
                 agent_fetch=None):
        self.cfg, self.store, self.fetch, self.probe = cfg, store, fetch, probe
        self.agent_fetch = agent_fetch or fetch_agent
        self._remote_cache: tuple[float, dict] | None = None
        self._stop = threading.Event()
        self.alerter = alerts.Alerter(cfg.get("alert_url", ""))

    def _remote(self) -> dict | None:
        """Facts and host stats from a remote agent, cached for one check interval."""
        now = time.time()
        if self._remote_cache and now - self._remote_cache[0] < 20:
            return self._remote_cache[1]
        try:
            data = self.agent_fetch(self.cfg["agent_url"] + "/api/agent/facts",
                                    self.cfg.get("remote_token", ""), self.cfg.get("timeout", 4))
            if not isinstance(data, dict):
                raise ValueError("bad reply")
        except (OSError, ValueError) as e:
            data = {"error": f"Agent not reachable ({type(e).__name__})."}
        self._remote_cache = (now, data)
        return data

    def facts(self) -> dict | None:
        if self.cfg.get("agent_url"):
            r = self._remote() or {}
            f = r.get("facts")
            if isinstance(f, dict):
                return f
            return {"collected_at": time.time(), "agent_error": r.get("error", "Agent sent no facts."),
                    "container": {"error": r.get("error", "Agent sent no facts.")}}
        return system.load_facts(self.cfg.get("facts_file", ""))

    def host(self) -> dict | None:
        if self.cfg.get("agent_url"):
            h = (self._remote() or {}).get("host")
            return h if isinstance(h, dict) else None
        return system.host_stats() if self.cfg.get("host_stats") else None

    def agent_payload(self) -> dict:
        return {"version": VERSION, "host": system.host_stats(),
                "facts": public_facts(system.load_facts(self.cfg.get("facts_file", "")))}

    def check_once(self) -> dict:
        extra = system.system_checks(self.facts())
        report = checks.run_checks(self.cfg, self.fetch, self.probe, extra=extra).to_dict()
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
        return {"version": VERSION, "report": latest, "now": time.time(),
                "uptime_24h": None if up is None else round(up * 100, 1),
                "monitored_seconds": round(span),
                "interval": self.cfg["interval"],
                "ai": "ai" if self.cfg["ai_base_url"] else "rules",
                "mode": ("remote" if self.cfg.get("agent_url") else
                         "native" if self.cfg.get("host_stats") or self.cfg.get("facts_file") else "container"),
                "demo": bool(self.cfg.get("demo")),
                "host": self.host(),
                "facts": public_facts(self.facts())}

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
    store = Store(str(Path(cfg["data_dir"]) / "history.db"))
    if cfg["demo"]:
        from . import demo
        app = demo.make_app(cfg, store)
    else:
        app = App(cfg, store)
    threading.Thread(target=app.loop, daemon=True).start()
    if cfg["agent_token"] and cfg["agent_bind"]:
        if len(cfg["agent_token"]) < 24:
            raise SystemExit("AGENT_TOKEN must be at least 24 characters")
        asrv = ThreadingHTTPServer((cfg["agent_bind"], cfg["agent_port"]), make_agent_handler(app))
        threading.Thread(target=asrv.serve_forever, daemon=True).start()
        print(f"Agent endpoint on {cfg['agent_bind']}:{cfg['agent_port']} (token required)", flush=True)
    srv = ThreadingHTTPServer((cfg["bind"], cfg["port"]), make_handler(app))
    print(f"Linux Node Doctor {VERSION} on {cfg['bind']}:{cfg['port']}, checking every {cfg['interval']}s"
          f"{' (DEMO DATA)' if cfg['demo'] else ''}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
