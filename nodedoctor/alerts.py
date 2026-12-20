"""Optional phone alerts when the node goes down or recovers, and a weekly summary.

Posts to one https link the operator chose: ntfy (plain text with a title, priority and
tag), Telegram (a bot's sendMessage link with chat_id), Discord or Slack (JSON). Only the
health summary is sent: no addresses, keys, node ids or log text.
"""

from __future__ import annotations

import json
import time
import urllib.request
from urllib.parse import parse_qs, urlparse

APP = "Linux Node Doctor"


def kind(url: str) -> str:
    u = urlparse(url)
    host = (u.hostname or "").lower()
    if host == "api.telegram.org" and u.path.startswith("/bot") and u.path.endswith("/sendMessage"):
        return "telegram"
    if host in ("discord.com", "discordapp.com") and u.path.startswith("/api/webhooks/"):
        return "discord"
    if host == "hooks.slack.com":
        return "slack"
    return "ntfy"  # ntfy.sh, a self-hosted ntfy, or any webhook that takes plain text


def _request(url: str, title: str, text: str, level: str) -> urllib.request.Request:
    """level: problem, ok or info."""
    k = kind(url)
    headers = {"User-Agent": "LinuxNodeDoctor"}
    if k == "telegram":
        u = urlparse(url)
        chat = (parse_qs(u.query).get("chat_id") or [""])[0]
        url = u._replace(query="").geturl()
        body = json.dumps({"chat_id": chat, "text": f"{title}\n{text}", "disable_web_page_preview": True}).encode()
        headers["Content-Type"] = "application/json"
    elif k in ("discord", "slack"):
        key = "content" if k == "discord" else "text"
        body = json.dumps({key: f"{title}: {text}"}).encode()
        headers["Content-Type"] = "application/json"
    else:
        body = text.encode()
        headers.update({"Content-Type": "text/plain; charset=utf-8", "Title": title.encode("ascii", "replace").decode(),
                        "Priority": {"problem": "high", "ok": "default", "info": "low"}[level],
                        "Tags": {"problem": "rotating_light", "ok": "white_check_mark", "info": "bar_chart"}[level]})
    return urllib.request.Request(url, data=body, headers=headers)


def send(url: str, title: str, text: str, level: str = "info", opener=urllib.request.urlopen) -> bool:
    if not url.startswith("https://"):
        return False
    if kind(url) == "telegram" and not parse_qs(urlparse(url).query).get("chat_id"):
        return False
    try:
        with opener(_request(url, title, text, level), timeout=10):
            return True
    except Exception:  # noqa: BLE001 - alerts must never break checks
        return False


def _dur(s: float) -> str:
    s = int(s)
    if s < 3600:
        return f"{max(1, s // 60)} min"
    if s < 86400:
        return f"{s // 3600} h {s % 3600 // 60} min"
    return f"{s // 86400} d {s % 86400 // 3600} h"


def weekly_text(rep: dict) -> str:
    """Plain text for the weekly summary from Store.report()."""
    w = rep.get("week") or {}
    if not w.get("n"):
        return "No checks were recorded in the last 7 days."
    node = [i for i in rep.get("incidents", []) if i.get("cause") == "node" and i["start"] >= w["start"]]
    stalls = [i for i in rep.get("incidents", []) if i.get("cause") == "network" and i["start"] >= w["start"]]
    span = max(1, rep["now"] - w["start"])
    lines = [f"Uptime: {w['uptime']}% of checks passed.",
             f"Monitored: {round(100 * w['monitored_s'] / span)}% of the week.",
             f"Problems with your node: {len(node)}" + (f", down {_dur(sum(i['duration_s'] for i in node))} in total." if node else ".")]
    if stalls:
        lines.append(f"Pi network pauses (not your node): {len(stalls)}.")
    if node:
        worst = max(node, key=lambda i: i["duration_s"])
        lines.append(f"Longest: {_dur(worst['duration_s'])} ({', '.join(worst.get('checks') or []) or 'checks failing'}).")
    return "\n".join(lines)


class Alerter:
    """Alerts after `after` failing checks in a row, and once on recovery.

    Counting checks would make a 3 s interval alert after 9 seconds, so a problem must
    also have lasted `min_s` seconds before the first message.
    """

    def __init__(self, url: str, after: int = 3, sender=send, name: str = "", min_s: float = 120.0, clock=time.time):
        self.url, self.after, self.sender = url, max(1, after), sender
        self.name, self.min_s, self.clock = name, min_s, clock
        self.fails = 0
        self.since: float | None = None
        self.alerted = False

    def _title(self, what: str) -> str:
        return f"{self.name}: {what}" if self.name else f"Pi Node {what}"

    def observe(self, report: dict) -> str | None:
        if not self.url:
            return None
        now = self.clock()
        if report["level"] == "fail":
            self.fails += 1
            self.since = self.since or now
            if self.fails >= self.after and now - self.since >= self.min_s and not self.alerted:
                bad = [c["label"] for c in report["checks"] if c["status"] == "fail"]
                text = f"Failing: {', '.join(bad) or 'unknown'}. Score {report['score']}. ({APP})"
                self.alerted = True
                self.sender(self.url, self._title("has a problem"), text, "problem")
                return text
        else:
            self.fails, self.since = 0, None
            if self.alerted:
                self.alerted = False
                text = f"All checks pass again. Score {report['score']}. ({APP})"
                self.sender(self.url, self._title("is back to normal"), text, "ok")
                return text
        return None

    def protocol_change(self, old: int, new: int, supported: int | None) -> str | None:
        """The Pi network moved to a new protocol version (seen in two checks in a row)."""
        if not self.url or new <= old:
            return None
        if supported is not None and supported < new:
            text = (f"The Pi network moved from protocol {old} to {new}, but this node supports only up to "
                    f"{supported}. Update the node now or it drops off the network. ({APP})")
            self.sender(self.url, self._title("must update for protocol " + str(new)), text, "problem")
        else:
            text = f"The Pi network moved from protocol {old} to {new}. This node supports it. ({APP})"
            self.sender(self.url, self._title(f"network now on protocol {new}"), text, "info")
        return text

    def test(self) -> bool:
        return bool(self.url) and self.sender(self.url, self._title("test alert"),
                                             f"Alerts from {APP} reach this channel.", "info")

    def weekly(self, rep: dict) -> bool:
        return bool(self.url) and self.sender(self.url, self._title("weekly summary"),
                                             weekly_text(rep) + f"\n({APP})", "info")
