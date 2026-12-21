"""The node doctor: turns check results into a plain-language diagnosis.

Two paths, same output shape:
- Rule-based advice that always works offline.
- An AI agent through any OpenAI-compatible endpoint (Docker Model Runner on the
  node, or a cloud provider the operator chose). Only check results are sent:
  never a seed, key, IP history or anything else from the machine.
"""

from __future__ import annotations

import json
import urllib.request

RULES = {
    "sync": {
        "warn": ["Give the node 10 to 15 minutes; short lags after a restart are normal.",
                 "If the lag keeps growing, restart the node from Pi Desktop."],
        "fail": ["Open Pi Desktop and confirm the node shows as running.",
                 "Restart the node. A large gap can take hours to catch up.",
                 "Check the computer's clock is set automatically; a wrong clock stops syncing.",
                 "Make sure the disk is not full."],
    },
    "peer": {
        "fail": ["Confirm the node is running in Pi Desktop.",
                 "Open ports 31400 to 31409 (TCP) on your router and point them at this computer.",
                 "Allow those ports in the computer's firewall.",
                 "If your router has a 'full-cone NAT' or similar setting, check it is not rewriting traffic."],
    },
    "horizon": {
        "warn": ["Optional: turn on Horizon in Pi Desktop's node settings for exact ledger readings."],
    },
    "history": {
        "warn": ["Optional: the history archive is off, unreachable or no longer publishing; this does not affect rewards.",
                 "Optional: if it says 'Not publishing', restarting the node's container usually brings it back within one checkpoint (64 ledgers)."],
    },
    "container": {
        "fail": ["On the node, run: sudo docker ps -a  (is the Pi Node container listed and Up?)",
                 "Start it again: sudo docker start <container name>",
                 "Read why it stopped: sudo docker logs --tail 50 <container name>",
                 "If it was killed for memory, give the machine more RAM or swap."],
        "warn": ["The container restarted several times. Read sudo docker logs --tail 100 <container name> for the cause.",
                 "Check disk space and memory; both are common causes of restarts."],
    },
    "disk": {
        "warn": ["Disk is filling up. See what uses space: sudo du -xh --max-depth=1 / | sort -h | tail",
                 "Remove unused Docker images: sudo docker image prune  (keeps images in use)"],
        "fail": ["Disk is almost full; the node can stop or corrupt its database. Free space now.",
                 "Remove unused Docker images: sudo docker image prune  (keeps images in use)",
                 "Consider a larger disk for the node's data folder."],
    },
    "peers": {
        "warn": ["Forward TCP ports 31400 to 31409 on your router to the node machine.",
                 "Allow them in the node's firewall: sudo ufw allow 31400:31409/tcp",
                 "If your router has a 'full-cone NAT' or similar setting, check it is not rewriting traffic."],
    },
    "clock": {
        "warn": ["Turn on automatic time: sudo timedatectl set-ntp true",
                 "Check it worked: timedatectl  (look for 'System clock synchronized: yes')"],
    },
}

OPTIONAL = {"horizon", "history"}

SYSTEM_PROMPT = (
    "You are Node Doctor, a calm helper for people running a Pi Network node on their own computer. "
    "Most readers are not technical. Using ONLY the check results given, explain in at most 4 short "
    "sentences what is wrong (or that all is well), then give at most 5 numbered, concrete steps. "
    "Never ask for or mention seed phrases, passphrases, private keys or wallet details. "
    "Never suggest commands that delete data. Reply as JSON: "
    '{"summary": "...", "steps": ["...", "..."]}'
)


UNREACHABLE_STEPS = [
    "Open Pi Desktop on the computer that runs the node and confirm the node shows as running.",
    "In Node Doctor's settings, set Node address to that computer's local IP address "
    "(for example 192.168.1.20), or leave host.docker.internal if the node runs on this computer.",
    "Save, restart Node Doctor, then press Check now.",
    "If the node is on another computer, allow TCP ports 31401 to 31403 in that computer's firewall.",
]


def rule_diagnosis(report: dict) -> dict:
    if report.get("unreachable"):
        where = report.get("node") or "the configured address"
        return {"summary": f"Node Doctor can't reach your node at {where}. This is usually a wrong "
                           "Node address or a stopped node, not a problem with the node itself.",
                "steps": UNREACHABLE_STEPS, "source": "rules"}
    steps: list[str] = []
    problems = [c for c in report.get("checks", []) if c["status"] in ("warn", "fail")]
    for c in problems:
        for s in RULES.get(c["id"], {}).get(c["status"], []):
            if s not in steps:
                steps.append(s)
    core_problems = [c for c in problems if c["id"] not in OPTIONAL]
    if not core_problems:
        summary = f"Your node looks healthy (score {report.get('score', 0)})."
        summary += " A few optional extras are listed below." if steps else " Nothing to do right now."
    else:
        names = ", ".join(c["label"].lower() for c in core_problems)
        summary = f"Score {report.get('score', 0)}. Needs attention: {names}."
    return {"summary": summary, "steps": steps[:5], "source": "rules"}


def _compact(report: dict, history_hint: str) -> str:
    lines = [f"Score {report.get('score')} ({report.get('level')}). Lag: {report.get('lag')} ledgers."]
    for c in report.get("checks", []):
        lines.append(f"- {c['label']}: {c['status']} - {c['detail']}")
    if history_hint:
        lines.append(history_hint)
    return "\n".join(lines)


def ai_diagnosis(report: dict, cfg: dict, history_hint: str = "", opener=urllib.request.urlopen) -> dict:
    """Ask an OpenAI-compatible chat endpoint; fall back to rules on any problem."""
    base, model = cfg.get("ai_base_url", ""), cfg.get("ai_model", "")
    if not base or not model:
        return rule_diagnosis(report)
    body = json.dumps({
        "model": model,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                     {"role": "user", "content": _compact(report, history_hint)}],
        "temperature": 0.2,
        "max_tokens": 400,
    }).encode()
    headers = {"Content-Type": "application/json"}
    if cfg.get("ai_api_key"):
        headers["Authorization"] = f"Bearer {cfg['ai_api_key']}"
    req = urllib.request.Request(base.rstrip("/") + "/chat/completions", data=body, headers=headers)
    try:
        with opener(req, timeout=float(cfg.get("ai_timeout", 30))) as resp:
            data = json.loads(resp.read(200_000).decode())
        text = data["choices"][0]["message"]["content"].strip()
        if text.startswith("```"):
            text = text.strip("`").split("\n", 1)[-1]
        parsed = json.loads(text)
        steps = [str(s) for s in parsed.get("steps", [])][:5]
        return {"summary": str(parsed.get("summary", ""))[:800], "steps": steps, "source": "ai"}
    except Exception as e:  # noqa: BLE001 - any failure falls back to rules
        out = rule_diagnosis(report)
        out["note"] = f"AI doctor unavailable ({type(e).__name__}); showing built-in advice."
        return out
