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

# Alert text per page language (Settings > Appearance > Language). English is the fallback.
TEXT = {
    "en": {
        "generic": "Pi Node {what}", "problem": "has a problem", "ok": "is back to normal",
        "failing": "Failing: {bad}. Score {score}.", "unknown": "unknown",
        "recovered": "All checks pass again. Score {score}.",
        "proto_bad_title": "must update for protocol {new}",
        "proto_bad": "The Pi network moved from protocol {old} to {new}, but this node supports only up to "
                     "{sup}. Update the node now or it drops off the network.",
        "proto_ok_title": "network now on protocol {new}",
        "proto_ok": "The Pi network moved from protocol {old} to {new}. This node supports it.",
        "q_set_title": "quorum set changed",
        "q_set": "This node's quorum set changed: {old}, now {new}. That is normal after a node update or a "
                 "configuration change. If you made neither, look at the node's configuration.",
        "q_same": "This node's quorum set changed: other validators, still {new}. That is normal after a node "
                  "update or a configuration change. If you made neither, look at the node's configuration.",
        "q_n": "{n} validators", "q_f": "{n} validators (stops if {f} fail)",
        "q_split_title": "quorum groups no longer overlap",
        "q_split": "The node reports that the validator groups it depends on no longer all overlap, so the "
                   "network could split. This comes from validator configurations across the network, not "
                   "from a fault on this machine.",
        "q_joined_title": "quorum groups overlap again",
        "q_joined": "The node reports that all validator groups it depends on overlap again.",
        "test_title": "test alert", "test": "Alerts from {app} reach this channel.",
        "weekly_title": "weekly summary",
        "w_none": "No checks were recorded in the last 7 days.",
        "w_uptime": "Uptime: {pct}% of checks had no failure.",
        "w_monitored": "Monitored: {pct}% of the week.",
        "w_problems": "Problems with your node: {n}", "w_down": ", down {dur} in total.",
        "w_warn": "Time with warnings: {dur}.",
        "w_stalls": "Pi network pauses (not your node): {n}.",
        "w_longest": "Longest: {dur} ({what}).", "w_checks": "checks failing",
    },
    "vi": {
        "generic": "Pi Node {what}", "problem": "đang gặp sự cố", "ok": "đã hoạt động trở lại",
        "failing": "Mục lỗi: {bad}. Điểm {score}.", "unknown": "không rõ",
        "recovered": "Tất cả mục kiểm tra đã OK trở lại. Điểm {score}.",
        "proto_bad_title": "cần cập nhật cho protocol {new}",
        "proto_bad": "Mạng Pi đã chuyển từ protocol {old} lên {new}, nhưng node này chỉ hỗ trợ tối đa "
                     "{sup}. Hãy cập nhật node ngay, nếu không node sẽ rớt khỏi mạng.",
        "proto_ok_title": "mạng đã chuyển sang protocol {new}",
        "proto_ok": "Mạng Pi đã chuyển từ protocol {old} lên {new}. Node này có hỗ trợ.",
        "q_set_title": "quorum set đã thay đổi",
        "q_set": "Quorum set của node này đã thay đổi: trước là {old}, nay là {new}. Điều này bình thường sau khi "
                 "cập nhật node hoặc đổi cấu hình. Nếu bạn không làm cả hai, hãy xem lại cấu hình của node.",
        "q_same": "Quorum set của node này đã thay đổi: đổi validator, vẫn là {new}. Điều này bình thường sau khi "
                  "cập nhật node hoặc đổi cấu hình. Nếu bạn không làm cả hai, hãy xem lại cấu hình của node.",
        "q_n": "{n} validator", "q_f": "{n} validator (dừng nếu {f} validator lỗi)",
        "q_split_title": "các nhóm quorum không còn giao nhau",
        "q_split": "Node báo rằng các nhóm validator mà nó phụ thuộc không còn giao nhau hết, nên mạng có thể "
                   "bị tách đôi. Nguyên nhân nằm ở cấu hình validator trên toàn mạng, không phải lỗi của máy này.",
        "q_joined_title": "các nhóm quorum đã giao nhau trở lại",
        "q_joined": "Node báo rằng mọi nhóm validator mà nó phụ thuộc đã giao nhau trở lại.",
        "test_title": "cảnh báo thử", "test": "Cảnh báo từ {app} đã tới được kênh này.",
        "weekly_title": "báo cáo tuần",
        "w_none": "Không có lần kiểm tra nào được ghi nhận trong 7 ngày qua.",
        "w_uptime": "Uptime: {pct}% lần kiểm tra không lỗi.",
        "w_monitored": "Thời gian giám sát: {pct}% của tuần.",
        "w_problems": "Sự cố của node: {n}", "w_down": ", tổng thời gian down {dur}.",
        "w_warn": "Thời gian có cảnh báo: {dur}.",
        "w_stalls": "Số lần mạng Pi tạm ngưng (không phải do node): {n}.",
        "w_longest": "Dài nhất: {dur} ({what}).", "w_checks": "có mục kiểm tra lỗi",
    },
}
# Check names in alerts, per language (same wording as the page).
CHECK_VI = {"Sync": "Đồng bộ", "Peer port": "Cổng peer", "Node API (Horizon)": "API node (Horizon)",
            "Node container": "Container node", "Peer connections": "Kết nối peer",
            "Disk space": "Dung lượng ổ đĩa", "Clock sync": "Đồng bộ thời gian"}


def _names(labels: list, lang: str) -> list:
    return [CHECK_VI.get(n, n) for n in labels] if lang == "vi" else list(labels)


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


def _dur(s: float, lang: str = "en") -> str:
    s = int(s)
    m, h, d = ("phút", "giờ", "ngày") if lang == "vi" else ("min", "h", "d")
    if s < 3600:
        return f"{max(1, s // 60)} {m}"
    if s < 86400:
        return f"{s // 3600} {h} {s % 3600 // 60} {m}"
    return f"{s // 86400} {d} {s % 86400 // 3600} {h}"


def weekly_text(rep: dict, lang: str = "en") -> str:
    """Plain text for the weekly summary from Store.report()."""
    t = TEXT.get(lang, TEXT["en"])
    w = rep.get("week") or {}
    if not w.get("n"):
        return t["w_none"]
    node = [i for i in rep.get("incidents", []) if i.get("cause") == "node" and i["start"] >= w["start"]]
    stalls = [i for i in rep.get("incidents", []) if i.get("cause") == "network" and i["start"] >= w["start"]]
    span = max(1, rep["now"] - w["start"])
    lines = [t["w_uptime"].format(pct=w["uptime"]),
             t["w_monitored"].format(pct=round(100 * w["monitored_s"] / span)),
             t["w_problems"].format(n=len(node)) + (
                 t["w_down"].format(dur=_dur(sum(i["duration_s"] for i in node), lang)) if node else ".")]
    if w.get("warn_s", 0) >= 60:
        lines.append(t["w_warn"].format(dur=_dur(w["warn_s"], lang)))
    if stalls:
        lines.append(t["w_stalls"].format(n=len(stalls)))
    if node:
        worst = max(node, key=lambda i: i["duration_s"])
        lines.append(t["w_longest"].format(dur=_dur(worst["duration_s"], lang),
                                           what=", ".join(_names(worst.get("checks") or [], lang)) or t["w_checks"]))
    return "\n".join(lines)


class Alerter:
    """Alerts after `after` failing checks in a row, and once on recovery.

    Counting checks would make a 3 s interval alert after 9 seconds, so a problem must
    also have lasted `min_s` seconds before the first message.
    """

    def __init__(self, url: str, after: int = 3, sender=send, name: str = "", min_s: float = 120.0, clock=time.time,
                 lang: str = "en"):
        self.url, self.after, self.sender = url, max(1, after), sender
        self.name, self.min_s, self.clock = name, min_s, clock
        self.lang = lang if lang in TEXT else "en"
        self.t = TEXT[self.lang]
        self.fails = 0
        self.since: float | None = None
        self.alerted = False

    def _title(self, what: str) -> str:
        return f"{self.name}: {what}" if self.name else self.t["generic"].format(what=what)

    def observe(self, report: dict) -> str | None:
        if not self.url:
            return None
        now = self.clock()
        if report["level"] == "fail":
            self.fails += 1
            self.since = self.since or now
            if self.fails >= self.after and now - self.since >= self.min_s and not self.alerted:
                bad = _names([c["label"] for c in report["checks"] if c["status"] == "fail"], self.lang)
                text = self.t["failing"].format(bad=", ".join(bad) or self.t["unknown"], score=report["score"]) + f" ({APP})"
                self.alerted = True
                self.sender(self.url, self._title(self.t["problem"]), text, "problem")
                return text
        else:
            self.fails, self.since = 0, None
            if self.alerted:
                self.alerted = False
                text = self.t["recovered"].format(score=report["score"]) + f" ({APP})"
                self.sender(self.url, self._title(self.t["ok"]), text, "ok")
                return text
        return None

    def protocol_change(self, old: int, new: int, supported: int | None) -> str | None:
        """The Pi network moved to a new protocol version (seen in two checks in a row)."""
        if not self.url or new <= old:
            return None
        if supported is not None and supported < new:
            text = self.t["proto_bad"].format(old=old, new=new, sup=supported) + f" ({APP})"
            self.sender(self.url, self._title(self.t["proto_bad_title"].format(new=new)), text, "problem")
        else:
            text = self.t["proto_ok"].format(old=old, new=new) + f" ({APP})"
            self.sender(self.url, self._title(self.t["proto_ok_title"].format(new=new)), text, "info")
        return text

    def quorum_change(self, event: dict) -> str | None:
        """A confirmed change of the node's quorum set, or of the wider quorum's safety. A change
        in the mere size of the wider quorum is listed on the page but not sent."""
        kind = event.get("kind")
        if not self.url or kind not in ("set", "split", "joined"):
            return None
        if kind == "set":
            def say(s):
                return (self.t["q_n"].format(n=s["total"]) if s.get("fail_at") is None
                        else self.t["q_f"].format(n=s["total"], f=s["fail_at"]))
            old, new = event["old"], event["new"]
            text = (self.t["q_same"].format(new=say(new)) if old == new
                    else self.t["q_set"].format(old=say(old), new=say(new)))
            level = "info"
        else:
            text, level = self.t[f"q_{kind}"], "problem" if kind == "split" else "ok"
        text += f" ({APP})"
        self.sender(self.url, self._title(self.t[f"q_{kind}_title"]), text, level)
        return text

    def test(self) -> bool:
        return bool(self.url) and self.sender(self.url, self._title(self.t["test_title"]),
                                             self.t["test"].format(app=APP), "info")

    def weekly(self, rep: dict) -> bool:
        return bool(self.url) and self.sender(self.url, self._title(self.t["weekly_title"]),
                                             weekly_text(rep, self.lang) + f"\n({APP})", "info")
