"""Optional alerts when the node goes down or recovers.

Posts to one webhook URL the operator chose: ntfy (plain text), Discord or Slack
(JSON). Only the health summary is sent: no addresses, keys or other data.
"""

from __future__ import annotations

import json
import urllib.request


def _payload(url: str, text: str) -> tuple[bytes, str]:
    if "discord.com/api/webhooks" in url or "discordapp.com/api/webhooks" in url:
        return json.dumps({"content": text}).encode(), "application/json"
    if "hooks.slack.com" in url:
        return json.dumps({"text": text}).encode(), "application/json"
    return text.encode(), "text/plain; charset=utf-8"


def send(url: str, text: str, opener=urllib.request.urlopen) -> bool:
    if not url.startswith("https://"):
        return False
    body, ctype = _payload(url, text)
    req = urllib.request.Request(url, data=body, headers={"Content-Type": ctype, "User-Agent": "NodeDoctor"})
    try:
        with opener(req, timeout=10):
            return True
    except Exception:  # noqa: BLE001 - alerts must never break checks
        return False


class Alerter:
    """Alerts after `after` failing checks in a row, and once on recovery."""

    def __init__(self, url: str, after: int = 3, sender=send):
        self.url, self.after, self.sender = url, max(1, after), sender
        self.fails = 0
        self.alerted = False

    def observe(self, report: dict) -> str | None:
        if not self.url:
            return None
        if report["level"] == "fail":
            self.fails += 1
            if self.fails >= self.after and not self.alerted:
                bad = [c["label"] for c in report["checks"] if c["status"] == "fail"]
                text = f"Node Doctor: your Pi Node has a problem ({', '.join(bad) or 'unknown'}). Score {report['score']}."
                self.alerted = True
                self.sender(self.url, text)
                return text
        else:
            self.fails = 0
            if self.alerted:
                self.alerted = False
                text = f"Node Doctor: your Pi Node is back to normal. Score {report['score']}."
                self.sender(self.url, text)
                return text
        return None
