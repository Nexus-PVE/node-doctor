"""Settings the user can change from the dashboard's Settings dialog.

They are saved in DATA_DIR/settings.json (0600) and laid over the environment
variables, so the env file or SoloHost Config stays the default and the dialog wins.
Secrets (agent token, alert link) are never sent back to the browser: the dialog
only learns whether one is set, and leaving the field empty keeps it.
"""

from __future__ import annotations

import ipaddress
import json
import os
import re
from typing import Any, Dict
from urllib.parse import urlparse

class FieldError(ValueError):
    """A value the user typed was refused; `field` names its setting so the page can show it."""

    def __init__(self, message: str, field: str):
        super().__init__(message)
        self.field = field


SECRET = {"REMOTE_AGENT_TOKEN", "ALERT_WEBHOOK_URL"}
HOST_RE = re.compile(r"^(?=.{1,253}$)([A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)(\.[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$")
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")


def _host(v: str) -> str:
    v = v.strip()
    if not v:
        return ""
    try:
        ipaddress.ip_address(v)
        return v
    except ValueError:
        pass
    if not HOST_RE.match(v):
        raise ValueError("Node address must be an IP address or a host name, e.g. 192.168.1.20")
    return v


AGENT_PORT = 18432


def agent_url(v: str) -> str:
    """The agent's address in full. Accepts 192.168.1.20, 192.168.1.20:18432, a host name or a
    full http(s) URL; the scheme defaults to http and the port to 18432 (the agent's own port)."""
    v = (v or "").strip().rstrip("/")
    if not v:
        return ""
    if "://" not in v:
        try:
            if ipaddress.ip_address(v).version == 6:
                v = f"[{v}]"
        except ValueError:
            pass
        v = "http://" + v
    u = urlparse(v)
    try:
        port = u.port
    except ValueError:
        port = -1
    if (u.scheme not in ("http", "https") or not u.hostname or port == -1
            or u.path not in ("", "/") or u.query or u.username):
        raise ValueError("Agent address: the node's IP, e.g. 192.168.1.20 (port 18432 is added for you)")
    _host(u.hostname)
    host = f"[{u.hostname}]" if ":" in u.hostname else u.hostname
    return f"{u.scheme}://{host}:{port or AGENT_PORT}"


def _http_url(v: str) -> str:
    return agent_url(v)


def _alert(v: str) -> str:
    v = v.strip()
    if v and not v.startswith("https://"):
        raise ValueError("Alert link must start with https://")
    if v.startswith("https://api.telegram.org/") and "chat_id=" not in v:
        raise ValueError("Telegram link: add ?chat_id=YOUR_CHAT_ID after /sendMessage")
    return v


def _web_url(v: str) -> str:
    """A plain http(s) link to open in the browser, e.g. Grafana at http://<node IP>:3000."""
    v = v.strip()
    if not v:
        return ""
    u = urlparse(v)
    if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password or len(v) > 200 \
            or any(c.isspace() or ord(c) < 32 for c in v):
        raise ValueError("Grafana link: a web address such as http://<node IP>:3000")
    return v


def _label(v: str) -> str:
    v = " ".join(v.split())
    if len(v) > 40 or any(ord(c) < 32 for c in v):
        raise ValueError("Node name: up to 40 characters")
    return v


USER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]{0,31}$")


def _ssh(v: str) -> str:
    """user@host, host, or an alias from ~/.ssh/config. Never options or spaces."""
    v = v.strip()
    if not v:
        return ""
    user, _, host = v.rpartition("@")
    if (user and not USER_RE.match(user)) or host.startswith("-"):
        raise ValueError("SSH login: user@address or an ssh alias, e.g. kenneth@192.168.1.20")
    _host(host)
    return v


def _container(v: str) -> str:
    v = v.strip()
    if v and not NAME_RE.match(v):
        raise ValueError("Container name: letters, digits, dot, dash or underscore")
    return v


def _choice(*opts: str):
    def check(v: str) -> str:
        v = str(v).strip()
        if v not in opts:
            raise ValueError(f"Choose one of: {', '.join(opts)}")
        return v
    return check


def _int_range(lo: int, hi: int, what: str):
    def check(v: Any) -> str:
        try:
            n = int(str(v).strip())
        except ValueError:
            raise ValueError(f"{what} must be a number") from None
        if not lo <= n <= hi:
            raise ValueError(f"{what} must be between {lo} and {hi}")
        return str(n)
    return check


THEMES = ("default", "dracula", "gruvbox", "nord", "green", "paper")
# "hermes" = the font that comes with the theme (the original look).
FONTS = ("hermes", "system", "system-mono", "jetbrains", "cascadia", "plex", "source")
LANGS = ("en", "vi")

# env name -> validator. Order is the dialog's order.
FIELDS = {
    "NODE_NAME": _label,
    "NODE_HOST": _host,
    "AGENT_URL": _http_url,
    "REMOTE_AGENT_TOKEN": lambda v: v.strip()[:200],
    "CONTAINER_NAME": _container,
    "SSH_TARGET": _ssh,
    "CHECK_INTERVAL": _choice("3", "30", "60", "300"),
    "EXPECT_INBOUND": _choice("on", "off"),
    "DISK_WARN": _int_range(50, 98, "Disk warning"),
    "ALERT_WEBHOOK_URL": _alert,
    "WEEKLY_SUMMARY": _choice("off", "on"),
    "GRAFANA_URL": _web_url,
    "AUTO_UPDATE": _choice("on", "off"),
    "THEME": _choice(*THEMES),
    "FONT": _choice(*FONTS),
    "UI_LANGUAGE": _choice(*LANGS),
}


def path(data_dir: str) -> str:
    return os.path.join(data_dir, "settings.json")


def load(data_dir: str) -> Dict[str, str]:
    try:
        with open(path(data_dir)) as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return {k: str(v) for k, v in data.items() if k in FIELDS} if isinstance(data, dict) else {}


def validate(new: Dict[str, Any], old: Dict[str, str]) -> Dict[str, str]:
    """Checked copy of the submitted settings. Raises ValueError with a message for the user."""
    if not isinstance(new, dict):
        raise ValueError("Bad request")
    out = dict(old)
    for key, check in FIELDS.items():
        if key not in new:
            continue
        val = new[key]
        if key in SECRET and (val is None or val == ""):
            continue  # empty secret field = keep the saved one
        if key in SECRET and val == "-":
            out.pop(key, None)  # "-" clears it
            continue
        try:
            out[key] = check("" if val is None else str(val))
        except ValueError as e:
            raise FieldError(str(e), key) from None
    return {k: v for k, v in out.items() if v != "" or k in SECRET}


def save(data_dir: str, values: Dict[str, str]) -> None:
    p = path(data_dir)
    tmp = p + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(values, f, indent=1)
    os.replace(tmp, p)


def public_view(values: Dict[str, str], cfg: dict) -> dict:
    """What the dialog shows: current values (from settings or env) with secrets masked."""
    cur = {
        "NODE_NAME": cfg.get("node_name", ""),
        "NODE_HOST": cfg.get("node_host", ""),
        "AGENT_URL": cfg.get("agent_url", ""),
        "CONTAINER_NAME": cfg.get("container_name", ""),
        "SSH_TARGET": cfg.get("ssh_target", ""),
        "CHECK_INTERVAL": str(cfg.get("interval", 60)),
        "EXPECT_INBOUND": "on" if cfg.get("expect_inbound", True) else "off",
        "DISK_WARN": str(int(cfg.get("disk_warn", 85))),
        "AUTO_UPDATE": "off",
        "WEEKLY_SUMMARY": "on" if cfg.get("weekly") else "off",
        "GRAFANA_URL": cfg.get("grafana_url", ""),
        "THEME": cfg.get("theme", "default"),
        "FONT": cfg.get("font", "hermes"),
        "UI_LANGUAGE": cfg.get("lang", "en"),
    }
    cur.update({k: v for k, v in values.items() if k not in SECRET})
    tok = cfg.get("remote_token", "")
    cur["REMOTE_AGENT_TOKEN_set"] = bool(tok)
    # Last 4 characters only, so you can tell which token is saved without exposing it.
    cur["REMOTE_AGENT_TOKEN_end"] = tok[-4:] if len(tok) >= 24 else ""
    cur["ALERT_WEBHOOK_URL_set"] = bool(cfg.get("alert_url"))
    return cur
