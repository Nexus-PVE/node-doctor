"""Node Doctor web server: dashboard, JSON API and a background checker.

Standard library only, so the image stays small and has no third-party code.
"""

from __future__ import annotations

import hmac
import http.client
import json
import mimetypes
import os
import re
import socket
import threading
import time
import traceback
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import alerts, checks, doctor, fleet, metrics, quorum, selfupdate, settings, system
from .store import RES_KEYS, Store

STATIC = Path(__file__).parent / "static"
VERSION = "0.9.5"
STORE_EVERY = 15.0   # seconds between stored samples when checks run faster
PUBLIC_EVERY = 10.0  # seconds between asks to the public Pi API
LATEST_URL = "https://raw.githubusercontent.com/Nexus-PVE/node-doctor/main/VERSION"
API_VERSION_URL = "https://api.github.com/repos/Nexus-PVE/node-doctor/contents/VERSION?ref=main"
UPDATE_DIR = "/var/lib/node-doctor/update"
UPDATE_UNIT = "/etc/systemd/system/node-doctor-update.path"


def version_tuple(v: str) -> tuple:
    try:
        return tuple(int(x) for x in v.strip().split("."))
    except (ValueError, AttributeError):
        return ()


def fetch_latest(timeout: float = 5) -> str:
    """GitHub's API first (sees a merge within a minute), then the raw file, which GitHub's
    CDN may serve up to 5 minutes old."""
    import urllib.request
    last: Exception = ValueError("no source")
    for url, accept in ((API_VERSION_URL, "application/vnd.github.raw+json"), (LATEST_URL, "")):
        headers = {"User-Agent": f"NodeDoctor/{VERSION}"}
        if accept:
            headers["Accept"] = accept
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (fixed https URLs)
                v = r.read(32).decode("ascii", "replace").strip()
            if len(version_tuple(v)) != 3:
                raise ValueError("bad version file")
            return v
        except (OSError, ValueError, http.client.HTTPException) as e:
            last = e
    raise last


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


LOCAL_NAMES = ("", "auto", "host.docker.internal", "127.0.0.1", "localhost", "::1")


def load_config(env: dict | None = None, resolve: bool | None = None) -> dict:
    e = os.environ if env is None else env
    if resolve is None:
        resolve = env is None
    node = e.get("NODE_HOST", "host.docker.internal").strip()
    try:
        agent_url = settings.agent_url(e.get("AGENT_URL", ""))
    except ValueError:
        agent_url = ""
    if not agent_url and e.get("REMOTE_AGENT_TOKEN", "").strip() and node not in LOCAL_NAMES:
        # A token but no agent address: the agent runs on the node, on its fixed port.
        agent_url = f"http://{'[' + node + ']' if ':' in node else node}:{settings.AGENT_PORT}"
    if agent_url and node in ("", "auto", "host.docker.internal"):
        # One address to type: the node lives where its agent lives.
        node = urlparse(agent_url).hostname or node
    node_typed = node
    if resolve:
        node = resolve_node(node)
    cfg = {
        "horizon_url": e.get("NODE_HORIZON_URL") or (f"http://{node}:31401" if node else ""),
        "history_url": e.get("NODE_HISTORY_URL")
        or (f"http://{node}:31403/.well-known/stellar-history.json" if node else ""),
        "peer_host": e.get("NODE_PEER_HOST", node),
        "peer_port": int(e.get("NODE_PEER_PORT", "31402") or 31402),
        "core_admin_url": e.get("CORE_ADMIN_URL", "").strip() if e.get("PEER_DETAILS", "off") == "on" else "",
        "public_url": e.get("PUBLIC_HORIZON_URL", "https://api.mainnet.minepi.com"),
        "interval": max(1, int(e.get("CHECK_INTERVAL", "60") or 60)),
        "timeout": float(e.get("CHECK_TIMEOUT", "4") or 4),
        "ai_mode": e.get("AI_MODE", "rules"),
        "ai_base_url": e.get("AI_BASE_URL", ""),
        "ai_model": e.get("AI_MODEL", ""),
        "ai_api_key": e.get("AI_API_KEY", ""),
        "alert_url": e.get("ALERT_WEBHOOK_URL", "").strip(),
        "weekly": e.get("WEEKLY_SUMMARY", "off") == "on",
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
        "agent_url": agent_url,
        "remote_token": e.get("REMOTE_AGENT_TOKEN", "").strip(),
        # From the Settings dialog (or env).
        "node_name": e.get("NODE_NAME", "").strip(),
        "ssh_target": e.get("SSH_TARGET", "").strip(),
        "grafana_url": e.get("GRAFANA_URL", "").strip(),
        "theme": e.get("THEME", "default") if e.get("THEME") in settings.THEMES else "default",
        "font": e.get("FONT", "hermes") if e.get("FONT") in settings.FONTS else "hermes",
        "lang": e.get("UI_LANGUAGE", "en") if e.get("UI_LANGUAGE") in settings.LANGS else "en",
        "node_host": node_typed,
        "container_name": e.get("CONTAINER_NAME", "").strip(),
        "expect_inbound": e.get("EXPECT_INBOUND", "on") != "off",
        "disk_warn": float(e.get("DISK_WARN", "85") or 85),
    }
    if cfg["ai_mode"] == "rules":
        cfg["ai_base_url"] = cfg["ai_model"] = ""
    return cfg


def restart_via_launcher() -> None:
    """Replace this process with the launcher, which starts the newest valid copy."""
    import sys
    root = os.environ.get("NODE_DOCTOR_LAUNCHER") or str(Path(__file__).resolve().parent.parent)
    os.chdir(root)
    os.execve(sys.executable, [sys.executable, "-m", "nodedoctor.launch"],
              {**os.environ, "PYTHONPATH": root})


def fetch_agent(url: str, token: str, timeout: float, method: str = "GET"):
    import urllib.request
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}",
                                               "User-Agent": f"NodeDoctor/{VERSION}"},
                                 method=method, data=b"{}" if method == "POST" else None)
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (operator-configured URL)
        return json.loads(r.read(500_000).decode("utf-8"))


_TZ = re.compile(r"-?[0-9]{1,4}\Z")


def tz_minutes(text) -> int:
    """The tz value of a report request (minutes, as Date.getTimezoneOffset() gives them).
    Anything but a plain ASCII whole number of at most four digits counts as 0."""
    return int(text) if isinstance(text, str) and _TZ.match(text) else 0


def make_agent_handler(app: "App"):
    """Second listener on the Linux node, token required for everything:
    GET /api/agent/facts (read-only facts), POST /api/agent/update (ask the node's root
    update service to install the newest official release; it never takes a version or URL) and
    POST /api/agent/false-alarm (mark or unmark a period of Node Doctor's own history)."""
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

        def _authorised(self) -> bool:
            auth = self.headers.get("Authorization", "")
            got = (auth[7:] if auth.startswith("Bearer ") else "").strip().encode()
            return bool(token) and hmac.compare_digest(got, token)

        def _safe(self, fn):
            """Answer a short 500 instead of dropping the connection. The reason goes to the
            node's own log, never to the caller."""
            try:
                return fn()
            except Exception:  # noqa: BLE001 - one bad request must not look like a dead agent
                traceback.print_exc()
                try:
                    self._send(500, {"error": "internal error"})
                except OSError:
                    pass

        def do_GET(self):  # noqa: N802
            return self._safe(self._get)

        def do_POST(self):  # noqa: N802
            return self._safe(self._post)

        def _get(self):
            path = self.path.split("?", 1)[0]
            if path not in ("/api/agent/facts", "/api/agent/report", "/api/agent/summary", "/api/agent/history",
                            "/api/agent/resources"):
                return self._send(404, {"error": "not found"})
            if not self._authorised():
                return self._send(401, {"error": "token required"})
            if path == "/api/agent/summary":
                return self._send(200, app.summary())
            if path == "/api/agent/history":
                return self._send(200, app.history_view(local_only=True))
            if path == "/api/agent/resources":
                return self._send(200, app.resources_view(168 if "hours=168" in self.path else 24, local_only=True))
            if path == "/api/agent/report":
                tz = self.path.partition("?")[2].partition("tz=")[2].split("&")[0]
                return self._send(200, app.agent_report(tz_minutes(tz)))
            return self._send(200, app.agent_payload())

        def _post(self):
            path = self.path.split("?", 1)[0]
            if path not in ("/api/agent/update", "/api/agent/false-alarm"):
                return self._send(404, {"error": "not found"})
            if not self._authorised():
                return self._send(401, {"error": "token required"})
            if path == "/api/agent/false-alarm":
                # Marks (or unmarks) a period of Node Doctor's own history. Values come in the
                # query: a start time, "warn" or "fail", and undo=1.
                q = parse_qs(urlparse(self.path).query)
                try:
                    return self._send(200, app.false_alarm(q.get("start", [""])[0], q.get("kind", [""])[0],
                                                           q.get("undo", ["0"])[0] == "1", local_only=True))
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
            try:
                app.request_update()
            except PermissionError as e:
                return self._send(403, {"error": str(e)})
            except OSError:
                return self._send(500, {"error": "Could not start the update on the node."})
            return self._send(200, app.local_update_state())

    return AgentHandler


def thin(samples: list, every: float = 60.0) -> list:
    """Fewer points for the page: every change of level or reason, every clear move of the lag,
    and otherwise one sample per `every` seconds. Checks every 3 s store 5,760 samples a day."""
    out: list = []
    for s in samples:
        last = out[-1] if out else None
        if (last is None or s["t"] - last["t"] >= every or s["level"] != last["level"]
                or s.get("why") != last.get("why")
                or abs((s.get("lag") or 0) - (last.get("lag") or 0)) >= 5):
            out.append(s)
    if samples and out[-1] is not samples[-1]:
        out.append(samples[-1])
    return out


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
        self._latest: tuple[float, str] | None = None
        self._last_report: dict | None = None       # newest check, also when not stored
        self._stored: tuple[float, str] | None = None  # (time, level) of the last stored sample
        self._pub_cache: dict = {}
        self._pub_seen: tuple | None = None   # (public ledger, monotonic time it was first seen)
        self._nodes_cache: tuple[float, list] | None = None
        self._maint: float | None = None   # maintenance mode end (inf = until ended), read lazily
        self._grafana: tuple[float, str | None] = (0.0, None)  # (when looked, host Grafana answered on)
        self.latest_fetch = fetch_latest
        self.update_dir = UPDATE_DIR
        self.update_unit = UPDATE_UNIT
        self.self_fetch = selfupdate.download
        self.restart = restart_via_launcher
        self._self_busy = False
        self._stop = threading.Event()
        self._wake = threading.Event()   # set to end the current wait early (new interval)
        self.alerter = self._make_alerter()
        self.quorum = quorum.Watch(Path(cfg.get("data_dir") or "/nonexistent") / "quorum.json")

    def _make_alerter(self) -> alerts.Alerter:
        return alerts.Alerter(self.cfg.get("alert_url", ""), name=self.cfg.get("node_name", ""),
                              lang=self.cfg.get("lang", "en"))

    def test_alert(self) -> dict:
        if not self.cfg.get("alert_url"):
            return {"ok": False, "message": "Save an alert link first."}
        if self.alerter.test():
            return {"ok": True, "message": "Sent. Check your phone."}
        return {"ok": False, "message": "Could not send. Check the link (Telegram needs ?chat_id=...) and this machine's internet access."}

    def _protocol_watch(self, prev: dict | None, report: dict) -> str | None:
        """One message when the network's protocol version goes up between two checks."""
        old = ((prev or {}).get("info") or {}).get("network_protocol")
        info = report.get("info") or {}
        new = info.get("network_protocol")
        if isinstance(old, int) and isinstance(new, int) and new > old:
            return self.alerter.protocol_change(old, new, info.get("supported_protocol"))
        return None

    def maintenance(self, now: float | None = None) -> dict:
        """Maintenance mode: alerts paused and checks kept out of uptime until `until`."""
        now = time.time() if now is None else now
        if self._maint is None:
            try:
                v = (Path(self.cfg.get("data_dir") or "/nonexistent") / "maintenance").read_text().strip()
                self._maint = float("inf") if v == "on" else float(v)
            except (OSError, ValueError):
                self._maint = 0.0
        on = self._maint > now
        return {"on": on, "until": (None if self._maint == float("inf") else self._maint) if on else None}

    def set_maintenance(self, minutes) -> dict:
        if self.cfg.get("demo"):
            raise PermissionError("Maintenance mode can't be changed in demo mode.")
        if minutes not in (0, 30, 60, 240, 1440, -1) or isinstance(minutes, bool):
            raise ValueError("Choose 30 min, 1 h, 4 h, 24 h, until I end it, or end now")
        self._maint = 0.0 if minutes == 0 else float("inf") if minutes == -1 else time.time() + minutes * 60
        mark = Path(self.cfg["data_dir"]) / "maintenance"
        try:
            if minutes == 0:
                mark.unlink(missing_ok=True)
            else:
                mark.write_text("on" if minutes == -1 else str(self._maint))
        except OSError:
            pass
        if minutes == 0:
            self.alerter.fails, self.alerter.since = 0, None
        return self.maintenance()

    def maybe_weekly(self, now: float | None = None) -> bool:
        """Send the weekly summary once, on Monday from 09:00 (this machine's local time)."""
        if not (self.cfg.get("weekly") and self.cfg.get("alert_url")):
            return False
        now = time.time() if now is None else now
        lt = time.localtime(now)
        if lt.tm_wday != 0 or lt.tm_hour < 9:
            return False
        week = time.strftime("%G-W%V", lt)
        mark = Path(self.cfg["data_dir"]) / "weekly-sent"
        try:
            if mark.read_text().strip() == week:
                return False
        except OSError:
            pass
        offset = -(time.altzone if lt.tm_isdst > 0 else time.timezone)
        sent = self.alerter.weekly(self.store.report(now=now, interval=self.cfg["interval"], utc_offset_s=offset))
        if sent:
            try:
                mark.write_text(week)
            except OSError:
                pass
        return sent

    def _remote(self) -> dict | None:
        """Facts and host stats from a remote agent, cached for one check interval."""
        now = time.time()
        if self._remote_cache and now - self._remote_cache[0] < min(20.0, self.cfg.get("interval", 60) - 0.5):
            return self._remote_cache[1]
        try:
            data = self.agent_fetch(self.cfg["agent_url"] + "/api/agent/facts",
                                    self.cfg.get("remote_token", ""), self.cfg.get("timeout", 4))
            if not isinstance(data, dict):
                raise ValueError("bad reply")
        except (OSError, ValueError, http.client.HTTPException) as e:
            host = urlparse(self.cfg["agent_url"]).hostname
            code = getattr(e, "code", None)
            if code == 401:
                msg = "The agent refused the token. Copy AGENT_TOKEN from /etc/node-doctor/node-doctor.env again."
            else:
                msg = (f"Can't reach the Linux node agent at {host} ({type(e).__name__}). If the node's "
                       "IP address changed, update it in Settings; a DHCP reservation in your router keeps it fixed.")
            data = {"error": msg}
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

    LIVE_KEYS = ("horizon_url", "history_url", "peer_host", "interval", "alert_url", "weekly", "grafana_url", "agent_url",
                 "remote_token", "node_name", "ssh_target", "node_host", "container_name", "expect_inbound", "disk_warn",
                 "theme", "font", "lang")

    def settings_view(self) -> dict:
        return settings.public_view(settings.load(self.cfg["data_dir"]), self.cfg)

    def save_settings(self, new: dict) -> dict:
        if self.cfg.get("demo"):
            raise PermissionError("Settings can't be saved in demo mode.")
        before = settings.load(self.cfg["data_dir"])
        values = settings.validate(new, before)
        fresh = load_config({**os.environ, **values}, resolve=True)
        tok = str(new.get("REMOTE_AGENT_TOKEN") or "") if isinstance(new, dict) else ""
        if tok and tok != "-" and not fresh.get("agent_url"):
            raise settings.FieldError("Enter the Node address (the Linux node's IP) too. "
                                      "The token is only used to talk to the agent on that machine.", "NODE_HOST")
        settings.save(self.cfg["data_dir"], values)
        # Same base on both sides, so only the user's own change can move the target.
        old = load_config({**os.environ, **before}, resolve=True)
        moved = any(old.get(k) != fresh.get(k) for k in ("peer_host", "agent_url", "horizon_url"))
        if old.get("peer_host") != fresh.get("peer_host") or old.get("grafana_url") != fresh.get("grafana_url"):
            self._grafana = (0.0, None)
        for k in self.LIVE_KEYS:
            self.cfg[k] = fresh[k]
        self.alerter = self._make_alerter()
        self._remote_cache = None
        self._hist_view = None
        if old.get("interval") != fresh.get("interval"):
            self._wake.set()   # don't sit out the rest of the old interval
        if moved:
            # History from the old target (often "can't reach" before setup) would make the
            # new node look unhealthy for 24 h.
            self.store.clear()
            self.quorum.clear()
        return self.settings_view()

    def ssh_target(self) -> dict:
        """What 'Open in Terminal' connects to: the Settings value, else the node address.
        A loopback address only works on the node itself, so then the node's host name."""
        t = self.cfg.get("ssh_target", "")
        if t:
            return {"target": t, "set": True}
        host = self.cfg.get("peer_host", "")
        if host in ("127.0.0.1", "localhost", "::1", ""):
            host = (self.host() or {}).get("hostname", "") or host
        return {"target": host, "set": False}

    CONFIRM_WAIT = 1.5   # seconds before the second look that confirms a new failure
    LOOPBACK = ("127.0.0.1", "localhost", "::1", "")
    GRAFANA_PORT = 3000
    GRAFANA_EVERY = 60

    def grafana_look(self, now: float | None = None) -> None:
        """With no Grafana link set, look for Grafana on port 3000 of the node address once a
        minute, so the Grafana button appears by itself when the stack from grafana/stack runs."""
        now = time.time() if now is None else now
        if self.cfg.get("grafana_url") or self.cfg.get("demo") or now - self._grafana[0] < self.GRAFANA_EVERY:
            return
        host = self.cfg.get("peer_host", "")
        target = "127.0.0.1" if host in self.LOOPBACK else host
        try:
            found = bool(self.probe(target, self.GRAFANA_PORT, 2))
        except Exception:
            found = False
        # A loopback node address means this page runs on the node itself: the browser then
        # reaches Grafana on the same host name it used for this page ("" tells the page that).
        self._grafana = (now, ("" if host in self.LOOPBACK else host) if found else None)

    def grafana(self) -> dict:
        url = self.cfg.get("grafana_url", "")
        if url:
            return {"url": url, "auto": False}
        host = self._grafana[1]
        if host is None:
            return {"url": "", "auto": True, "port": self.GRAFANA_PORT}
        h = f"[{host}]" if ":" in host else host
        return {"url": f"http://{h}:{self.GRAFANA_PORT}" if host else "", "auto": True,
                "port": self.GRAFANA_PORT, "same_host": host == ""}

    def latest_version(self, force: bool = False) -> str:
        """Newest published version, asked from GitHub at most every 6 hours ('' if unknown).
        force (the Check for updates button) asks now, but not more than every 20 seconds.
        UPDATE_CHECK=off skips it."""
        if os.environ.get("UPDATE_CHECK", "on").strip().lower() == "off" or self.cfg.get("demo"):
            return ""
        now = time.time()
        age = now - self._latest[0] if self._latest else None
        if age is not None and (age < 20 or (not force and age < (6 * 3600 if self._latest[1] else 900))):
            return self._latest[1]
        try:
            v = self.latest_fetch()
        except (OSError, ValueError, http.client.HTTPException):
            v = ""
        self._latest = (now, v)
        return v

    def can_update(self) -> bool:
        """The native Linux install has the root update service behind the button."""
        return (not self.cfg.get("agent_url") and not self.cfg.get("demo")
                and os.path.exists(self.update_unit))

    def local_update_state(self) -> dict:
        """This machine's update service: can it run, is a request waiting, its last result."""
        status = None
        try:
            with open(os.path.join(self.update_dir, "status.json")) as f:
                status = json.load(f)
        except (OSError, ValueError):
            pass
        return {"can_update": self.can_update(),
                "pending": os.path.exists(os.path.join(self.cfg.get("data_dir", ""), "update-request")),
                "status": status if isinstance(status, dict) else None}

    def can_self_update(self) -> bool:
        """The container copy (Pi Desktop / Docker) started by nodedoctor.launch can fetch
        newer app code into its data volume. The Linux install uses its root service instead."""
        return (os.environ.get("NODE_DOCTOR_SELF_UPDATE") == "1" and not self.cfg.get("demo")
                and not os.path.exists(self.update_unit))

    def self_update(self) -> None:
        """Download a newer release into the data volume, then restart into it."""
        if self._self_busy:
            return
        self._self_busy = True
        data = self.cfg["data_dir"]
        selfupdate.note(data, "running", "Downloading the new version...")

        def work():
            try:
                new = selfupdate.install(data, VERSION, self.self_fetch)
                selfupdate.note(data, "done", f"Updated to {new}.")
                time.sleep(1)
                self.restart()
            except (OSError, ValueError, http.client.HTTPException, EOFError) as e:
                msg = str(e) if isinstance(e, ValueError) else f"Could not download the update ({type(e).__name__})."
                selfupdate.note(data, "failed", msg)
            finally:
                self._self_busy = False
        threading.Thread(target=work, daemon=True).start()

    def update_info(self, force: bool = False) -> dict:
        latest = self.latest_version(force)
        remote = None
        state = self.local_update_state()
        if self.can_self_update():
            st = selfupdate.status(self.cfg["data_dir"])
            if st and st.get("state") == "running" and not self._self_busy:
                st = None                                   # left over from an interrupted run
            own = {"self_update": True, "self_busy": self._self_busy, "self_status": st}
        else:
            own = {"self_update": False, "self_busy": False, "self_status": None}
        if self.cfg.get("agent_url"):
            # Pi Desktop side: the button updates the Linux node through its agent (0.3.3+).
            r = self._remote() or {}
            remote = r.get("version")
            u = r.get("update") if isinstance(r.get("update"), dict) else {}
            state = {"can_update": bool(u.get("can_update")), "pending": bool(u.get("pending")),
                     "status": u.get("status") if isinstance(u.get("status"), dict) else None}
        return {"version": VERSION, "latest": latest,
                "newer": bool(latest) and version_tuple(latest) > version_tuple(VERSION),
                "agent_version": remote,
                "agent_newer": bool(latest and remote) and version_tuple(latest) > version_tuple(str(remote)),
                **state, **own, "mode": self.mode()}

    def request_update(self) -> dict:
        info = self.update_info()
        if self.can_self_update() and info["newer"]:
            # This copy first needs nothing from the node; start it, then ask the node too.
            self.self_update()
            if not (self.cfg.get("agent_url") and info["agent_newer"] and info["can_update"]):
                return self.update_info()
        if self.cfg.get("agent_url"):
            try:
                self.agent_fetch(self.cfg["agent_url"] + "/api/agent/update",
                                 self.cfg.get("remote_token", ""), self.cfg.get("timeout", 4), "POST")
            except (OSError, ValueError, http.client.HTTPException) as e:
                code = getattr(e, "code", None)
                raise PermissionError(
                    "The Linux node agent is older than 0.3.3 and can't update itself yet. "
                    "Run once on the node: sudo node-doctor update" if code == 404 else
                    "The agent refused the token." if code == 401 else
                    "The Linux node has no update service (Docker install?). Update it there." if code == 403 else
                    f"Could not reach the Linux node agent ({type(e).__name__}).") from e
            self._remote_cache = None
            return self.update_info()
        if self.can_self_update():
            return info                                     # nothing newer to install
        if not self.can_update():
            raise PermissionError("Updates from the dashboard work on the Linux install only.")
        p = os.path.join(self.cfg["data_dir"], "update-request")
        with open(p, "w"):
            pass
        return self.update_info()

    def mode(self) -> str:
        return ("remote" if self.cfg.get("agent_url") else
                "native" if self.cfg.get("host_stats") or self.cfg.get("facts_file") else "container")

    def agent_payload(self) -> dict:
        return {"version": VERSION, "host": system.host_stats(),
                "facts": public_facts(system.load_facts(self.cfg.get("facts_file", ""))),
                "update": self.local_update_state(),
                "disk_trend": self.store.disk_trend(), "quorum": self.quorum.view()}

    def summary(self) -> dict:
        st = self.status()
        return fleet.summary(st.get("report"), st)

    def nodes_view(self) -> dict:
        """This node plus every node added on the Nodes page, each asked at most every 10 s."""
        now = time.time()
        if self._nodes_cache and now - self._nodes_cache[0] < 10:
            others = self._nodes_cache[1]
        else:
            others = fleet.fetch_all(fleet.load(self.cfg["data_dir"]), self.agent_fetch, min(5.0, self.cfg.get("timeout", 4) + 1))
            self._nodes_cache = (now, others)
        me = dict(self.summary(), name=self.cfg.get("node_name", "") or "This node", url="", ok=True, self=True)
        return {"now": now, "nodes": [me] + others, "saved": fleet.public(fleet.load(self.cfg["data_dir"]))}

    def change_nodes(self, body) -> dict:
        if self.cfg.get("demo"):
            raise PermissionError("Nodes can't be changed in demo mode.")
        fleet.change(self.cfg["data_dir"], body)
        self._nodes_cache = None
        return self.nodes_view()

    def agent_report(self, tz_minutes: int = 0) -> dict:
        """The node's own 7-day history, for a Node Doctor app on another computer."""
        return self.history_report(tz_minutes, local_only=True)

    def disk_trend(self) -> dict:
        """Disk forecast: the agent's own (it watches the node all the time) when it has one."""
        if self.cfg.get("agent_url"):
            remote = self._remote() or {}
            if isinstance(remote.get("disk_trend"), dict):
                return remote["disk_trend"]
        return self.store.disk_trend()

    def check_once(self) -> dict:
        facts = self.facts()
        if facts and facts.get("disks"):
            self.store.add_disks(facts["disks"])
        if not self.cfg.get("agent_url"):   # via an agent the node keeps its own readings
            self.store.add_resources(self.host(), (facts or {}).get("container"))
        extra = system.system_checks(facts, disk_warn=self.cfg.get("disk_warn", 85.0),
                                     expect_inbound=self.cfg.get("expect_inbound", True),
                                     disk_trend=self.disk_trend())
        prev = self._last_report or self.store.latest()

        def run() -> dict:
            seen = self._pub_seen
            rep = checks.run_checks(self.cfg, self._fetch_checks, self.probe, extra=extra,
                                    prev_public=seen[0] if seen else None,
                                    public_same_s=time.monotonic() - seen[1] if seen else None).to_dict()
            led = rep.get("public_ledger")
            if led is not None and (seen is None or led != seen[0]):
                self._pub_seen = (led, time.monotonic())
            return rep
        report = run()
        if report["level"] == "fail" and prev and prev.get("level") in ("ok", "warn"):
            # One missed answer is not an outage: look once more before calling it a failure.
            self._stop.wait(self.CONFIRM_WAIT)
            report = run()
        maint = self.maintenance()
        if maint["on"]:
            report["maintenance"] = True
        self._last_report = report
        # With fast checks (every few seconds) keep one stored sample per STORE_EVERY seconds,
        # plus every change of health level, so the 7-day history stays small.
        t, lvl = report["checked_at"], report["level"]
        if self._stored is None or t - self._stored[0] >= STORE_EVERY or lvl != self._stored[1]:
            self.store.add(report)
            self._stored = (t, lvl)
        if maint["on"]:
            # Planned work: no down/recovered messages. Counting starts again afterwards.
            self.alerter.fails, self.alerter.since = 0, None
        else:
            self.alerter.observe(report)
        self._protocol_watch(prev, report)
        self._quorum_watch(facts, quiet=maint["on"])
        self.maybe_weekly()
        self.grafana_look()
        return report

    def _quorum_watch(self, facts: dict | None, quiet: bool = False) -> list:
        """Record confirmed changes of the quorum set; send one message each unless `quiet`."""
        events = self.quorum.observe((facts or {}).get("core"))
        if not quiet:
            for e in events:
                self.alerter.quorum_change(e)
        return events

    def quorum_view(self, local_only: bool = False) -> dict:
        """Changes seen so far. Via an agent the node's own list is shown (0.9.2+): it watches all
        day; this copy only while it is open."""
        if self.cfg.get("agent_url") and not local_only:
            got = (self._remote() or {}).get("quorum")
            if isinstance(got, dict):
                since = got.get("since")
                return {"since": since if isinstance(since, (int, float)) and not isinstance(since, bool) else None,
                        "events": quorum.clean_events(got.get("events"))}
        return self.quorum.view()

    def _fetch_checks(self, url: str, timeout: float):
        """The checks' fetch. The public Pi API is asked at most every PUBLIC_EVERY seconds,
        so a 1 s interval does not flood a shared public service."""
        pub = self.cfg.get("public_url", "").rstrip("/")
        if not pub or not url.startswith(pub):
            return self.fetch(url, timeout)
        now = time.time()
        hit = self._pub_cache.get(url)
        if hit and now - hit[0] < PUBLIC_EVERY:
            return hit[1]
        data = self.fetch(url, timeout)
        self._pub_cache[url] = (now, data)
        return data

    def loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.check_once()
            except Exception as e:  # noqa: BLE001 - keep the loop alive
                print(f"check failed: {type(e).__name__}: {e}", flush=True)
            self._wake.wait(self.cfg["interval"])
            self._wake.clear()

    HISTORY_EVERY = 5.0   # seconds a 24 h view is reused (20 s for the one read from an agent)

    def history_view(self, local_only: bool = False) -> dict:
        """The last 24 hours for the main page: samples (thinned to about one a minute plus every
        change of level), the share of checks without a failure and how long was monitored.

        Via an agent the node's own 24 hours are used when the agent has them (0.9.0+), like
        the 7-day History: the node watches itself all the time, this copy only while it runs."""
        now = time.time()
        remote = bool(self.cfg.get("agent_url")) and not local_only
        cached = getattr(self, "_hist_view", None)
        if cached and cached[0] == remote and now - cached[1] < (20.0 if remote else self.HISTORY_EVERY):
            return cached[2]
        out = None
        if remote:
            try:
                got = self.agent_fetch(self.cfg["agent_url"] + "/api/agent/history",
                                       self.cfg.get("remote_token", ""), self.cfg.get("timeout", 4))
                if isinstance(got, dict) and isinstance(got.get("samples"), list):
                    keys = ("t", "score", "level", "local_ledger", "public_ledger", "lag", "maint", "why")
                    samples = [{k: s.get(k) for k in keys} for s in got["samples"][:5000]
                               if isinstance(s, dict) and isinstance(s.get("t"), (int, float))
                               and s.get("level") in ("ok", "warn", "fail", "unknown")]
                    up = got.get("uptime_24h")
                    out = {"samples": samples, "source": "node",
                           "uptime_24h": up if isinstance(up, (int, float)) and not isinstance(up, bool) else None,
                           "monitored_seconds": int(got.get("monitored_seconds") or 0)}
            except Exception:  # noqa: BLE001 - older agent or unreachable: this copy's own history
                out = None
        if out is None:
            hist = self.store.history()
            live = [s for s in hist if not s.get("maint")]
            up = (sum(1 for s in live if s["level"] != "fail") / len(live)) if live else None
            span = (hist[-1]["t"] - hist[0]["t"]) if len(hist) > 1 else 0
            out = {"samples": thin(hist), "source": "this copy" if self.cfg.get("agent_url") else "node",
                   "uptime_24h": None if up is None else round(up * 100, 1), "monitored_seconds": round(span)}
        self._hist_view = (remote, now, out)
        return out

    def status(self) -> dict:
        latest = self._last_report or self.store.latest() or self.check_once()
        hv = self.history_view()
        return {"version": VERSION, "report": latest, "now": time.time(),
                "uptime_24h": hv["uptime_24h"],
                "monitored_seconds": hv["monitored_seconds"],
                "history_source": hv["source"],
                "interval": self.cfg["interval"],
                "ai": "ai" if self.cfg["ai_base_url"] else "rules",
                "node_name": self.cfg.get("node_name", ""),
                "ssh": self.ssh_target(),
                "theme": self.cfg.get("theme", "default"),
                "font": self.cfg.get("font", "hermes"),
                "lang": self.cfg.get("lang", "en"),
                "maintenance": self.maintenance(),
                "grafana": self.grafana(),
                "mode": self.mode(),
                "platform": system.platform_info(),
                "demo": bool(self.cfg.get("demo")),
                "host": self.host(),
                "facts": public_facts(self.facts())}

    def network(self) -> dict:
        """Recent ledgers from the node's own Horizon, for the Network view. Cached 4 s."""
        now = time.time()
        cached = getattr(self, "_net", None)
        if cached and now - cached[0] < 4:
            return cached[1]
        base = self.cfg.get("horizon_url", "").rstrip("/")
        if not base:
            return {"error": "No node address is set. Open Settings."}
        timeout = float(self.cfg.get("timeout", 4.0))
        try:
            led = self.fetch(base + "/ledgers?order=desc&limit=60", timeout)
        except (OSError, ValueError) as e:
            return {"error": f"The node API (Horizon, port 31401) did not answer ({type(e).__name__})."}
        try:
            fee = self.fetch(base + "/fee_stats", timeout)
        except (OSError, ValueError):
            fee = None
        out = checks.network_view(led, fee, (self.facts() or {}).get("core"))
        out["now"] = now
        if "core" in out:
            out["quorum_watch"] = self.quorum_view()
        self._net = (now, out)
        return out

    def history_report(self, tz_minutes: int = 0, local_only: bool = False) -> dict:
        """tz_minutes: the browser's Date.getTimezoneOffset() (minutes west of UTC).

        Via an agent, the node's own history is shown when the agent has it (0.6.0+): it runs
        all the time, while this copy may be closed or asleep. Otherwise this copy's own."""
        tz_minutes = max(-14 * 60, min(14 * 60, int(tz_minutes)))
        if self.cfg.get("agent_url") and not local_only:
            try:
                out = self.agent_fetch(f"{self.cfg['agent_url']}/api/agent/report?tz={tz_minutes}",
                                       self.cfg.get("remote_token", ""), 8.0)
                if isinstance(out, dict) and isinstance(out.get("days"), list) and isinstance(out.get("incidents"), list):
                    out.update(source="node", node_name=self.cfg.get("node_name", "") or out.get("node_name", ""),
                               version=VERSION, demo=bool(self.cfg.get("demo")))
                    return out
            except Exception:  # noqa: BLE001 - older agent or unreachable: fall back to this copy
                pass
        off = -60 * tz_minutes
        out = self.store.report(interval=self.cfg["interval"], utc_offset_s=off)
        out["source"] = "this copy" if self.cfg.get("agent_url") else "node"
        out.update(version=VERSION, node_name=self.cfg.get("node_name", ""), demo=bool(self.cfg.get("demo")))
        return out

    def false_alarm(self, start, kind, undo: bool = False, local_only: bool = False) -> dict:
        """Mark a past warning or failure period of the history as a false alarm, or take the
        mark back. It then counts as healthy time; History lists it with the mark. Via an agent
        the mark is made on the node, where the shown history lives (0.9.4+)."""
        try:
            start = float(start)
        except (TypeError, ValueError):
            raise ValueError("No such period in the history.") from None
        if kind not in ("warn", "fail") or not (0 < start < time.time() + 60):
            raise ValueError("No such period in the history.")
        self._hist_view = None
        if self.cfg.get("agent_url") and not local_only:
            try:
                out = self.agent_fetch(f"{self.cfg['agent_url']}/api/agent/false-alarm?start={start:.3f}&kind={kind}"
                                       f"&undo={1 if undo else 0}", self.cfg.get("remote_token", ""), 8.0, "POST")
                if isinstance(out, dict) and out.get("ok"):
                    return {"ok": True, "on": "node"}
            except (OSError, ValueError, http.client.HTTPException) as e:
                code = getattr(e, "code", None)
                if code == 400:
                    raise ValueError("The Linux node has no such period, or it is still going.") from None
                if code == 401:
                    raise ValueError("The agent refused the token.") from None
                if code != 404:
                    raise ValueError("The Linux node did not answer. Try again.") from None
            # An older node (no such path): the history shown is this copy's own, so mark here.
        if undo:
            if not self.store.unmark_false_alarm(start):
                raise ValueError("No such mark.")
        else:
            self.store.mark_false_alarm(start, kind, interval=self.cfg["interval"])
        return {"ok": True, "on": "this copy" if self.cfg.get("agent_url") else "node"}

    def resources_view(self, hours: int = 24, local_only: bool = False) -> dict:
        """Load, memory, swap and container use over 24 hours or 7 days, for the Trends window.
        Via an agent the node's own readings are shown (0.9.1+); this copy keeps none of its own
        for another machine."""
        hours = 168 if hours == 168 else 24
        host = self.host() or {}
        out = None
        if self.cfg.get("agent_url") and not local_only:
            try:
                got = self.agent_fetch(f"{self.cfg['agent_url']}/api/agent/resources?hours={hours}",
                                       self.cfg.get("remote_token", ""), 8.0)
                if isinstance(got, dict) and isinstance(got.get("series"), list) and isinstance(got.get("summary"), dict):
                    num = lambda v: v if isinstance(v, (int, float)) and not isinstance(v, bool) else None  # noqa: E731
                    out = {"hours": hours, "now": time.time(), "span_s": int(num(got.get("span_s")) or 0),
                           "series": [dict({"t": p["t"]}, **{k: num(p.get(k)) for k in RES_KEYS})
                                      for p in got["series"][:400] if isinstance(p, dict) and num(p.get("t")) is not None],
                           "summary": {k: {f: num(v.get(f)) for f in ("avg", "max", "now")}
                                       for k, v in got["summary"].items() if k in RES_KEYS and isinstance(v, dict)},
                           "per_day": {k: num(v) for k, v in (got.get("per_day") or {}).items() if k in ("mem", "swap")}
                           if isinstance(got.get("per_day"), dict) else {}}
            except Exception:  # noqa: BLE001 - older agent or unreachable
                out = None
            if out is None:
                return {"hours": hours, "now": time.time(), "series": [], "summary": {}, "per_day": {}, "span_s": 0,
                        "cpus": host.get("cpus"), "node_name": self.cfg.get("node_name", ""),
                        "error": "The Linux node does not send resource readings yet: update Node Doctor on the node to 0.9.1 or newer."}
        if out is None:
            out = self.store.resources(hours)
        out.update(cpus=host.get("cpus"), node_name=self.cfg.get("node_name", ""), demo=bool(self.cfg.get("demo")))
        return out

    def diagnose(self) -> dict:
        report = self._last_report or self.store.latest() or self.check_once()
        up = self.store.uptime()
        hint = "" if up is None else f"{up * 100:.0f}% of the checks in the last 24 hours had no failure."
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

        def _safe(self, fn):
            """Answer 500 with a short reason instead of dropping the connection, and log it."""
            try:
                return fn()
            except Exception as e:  # noqa: BLE001 - one bad request must not look like a dead server
                traceback.print_exc()
                try:
                    self._json({"error": f"{type(e).__name__}: {e}"[:300]}, 500)
                except OSError:
                    pass

        def do_GET(self):  # noqa: N802
            return self._safe(self._get)

        def do_POST(self):  # noqa: N802
            return self._safe(self._post)

        def _get(self):
            path = self.path.split("?", 1)[0]
            if path == "/api/status":
                return self._json(app.status())
            if path == "/api/settings":
                return self._json(app.settings_view())
            if path == "/api/update":
                return self._json(app.update_info(force="check=1" in self.path.partition("?")[2]))
            if path == "/api/network":
                return self._json(app.network())
            if path == "/api/nodes":
                return self._json(app.nodes_view())
            if path == "/api/resources":
                return self._json(app.resources_view(168 if "hours=168" in self.path else 24))
            if path == "/api/report":
                tz = self.path.partition("?")[2].partition("tz=")[2].split("&")[0]
                return self._json(app.history_report(tz_minutes(tz)))
            if path == "/api/history":
                hv = app.history_view()
                return self._json({"samples": hv["samples"], "source": hv["source"]})
            if path == "/metrics":
                return self._send(200, metrics.render(app.status()).encode(), "text/plain; version=0.0.4; charset=utf-8")
            if path == "/healthz":
                return self._json({"ok": True})
            name = "index.html" if path in ("/", "") else path.lstrip("/")
            target = (STATIC / name).resolve()
            if STATIC.resolve() not in target.parents or not target.is_file():
                return self._send(HTTPStatus.NOT_FOUND, b"not found", "text/plain")
            ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            self._send(200, target.read_bytes(), ctype)

        def _same_origin(self) -> bool:
            """Block other web pages from changing settings: they can't set a custom header
            on a cross-site request without a CORS preflight, which this server never allows."""
            if self.headers.get("X-Node-Doctor") != "settings":
                return False
            if not (self.headers.get("Content-Type") or "").startswith("application/json"):
                return False
            origin = self.headers.get("Origin")
            return origin is None or urlparse(origin).netloc == self.headers.get("Host", "")

        def _save_settings(self):
            if not self._same_origin():
                return self._json({"error": "Forbidden"}, 403)
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > 8192:
                    raise ValueError("Too large")
                body = json.loads(self.rfile.read(n) or b"{}")
                return self._json(app.save_settings(body))
            except PermissionError as e:
                return self._json({"error": str(e)}, 403)
            except ValueError as e:
                return self._json({"error": str(e), "field": getattr(e, "field", "")}, 400)

        def _change_nodes(self):
            if not self._same_origin():
                return self._json({"error": "Forbidden"}, 403)
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > 4096:
                    raise ValueError("Too large")
                return self._json(app.change_nodes(json.loads(self.rfile.read(n) or b"{}")))
            except PermissionError as e:
                return self._json({"error": str(e)}, 403)
            except ValueError as e:
                return self._json({"error": str(e)}, 400)

        def _post(self):
            path = self.path.split("?", 1)[0]
            if path in ("/api/check", "/api/diagnose"):
                # Like every other POST: only this page may ask (no other web page can make the
                # app run checks or send results to the AI model you chose).
                if not self._same_origin():
                    return self._json({"error": "Forbidden"}, 403)
                return self._json(app.check_once() if path == "/api/check" else app.diagnose())
            if path == "/api/settings":
                return self._save_settings()
            if path == "/api/nodes":
                return self._change_nodes()
            if path == "/api/maintenance":
                if not self._same_origin():
                    return self._json({"error": "Forbidden"}, 403)
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    body = json.loads(self.rfile.read(min(n, 256)) or b"{}")
                    return self._json(app.set_maintenance(body.get("minutes") if isinstance(body, dict) else None))
                except PermissionError as e:
                    return self._json({"error": str(e)}, 403)
                except ValueError as e:
                    return self._json({"error": str(e)}, 400)
            if path == "/api/false-alarm":
                if not self._same_origin():
                    return self._json({"error": "Forbidden"}, 403)
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    body = json.loads(self.rfile.read(min(n, 256)) or b"{}")
                    body = body if isinstance(body, dict) else {}
                    return self._json(app.false_alarm(body.get("start"), body.get("kind"), body.get("undo") is True))
                except ValueError as e:
                    return self._json({"error": str(e)}, 400)
            if path == "/api/alert-test":
                if not self._same_origin():
                    return self._json({"error": "Forbidden"}, 403)
                return self._json(app.test_alert())
            if path == "/api/update":
                if not self._same_origin():
                    return self._json({"error": "Forbidden"}, 403)
                try:
                    return self._json(app.request_update())
                except PermissionError as e:
                    return self._json({"error": str(e)}, 403)
            self._send(HTTPStatus.NOT_FOUND, b"not found", "text/plain")

    return Handler


def main() -> None:
    cfg = load_config()
    Path(cfg["data_dir"]).mkdir(parents=True, exist_ok=True)
    saved = settings.load(cfg["data_dir"])
    if saved and not cfg["demo"]:
        cfg = load_config({**os.environ, **saved}, resolve=True)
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
