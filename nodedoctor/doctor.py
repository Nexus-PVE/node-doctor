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

RUNNING = "Check that the node's container is running: sudo docker ps  (or look at the node in Pi Desktop)."
RESTART = "Restart it: sudo docker restart <container name>"
ROUTER = "Forward TCP ports 31400 to 31409 on your router to the node's machine."
FIREWALL = "Allow those ports in the node's firewall: sudo ufw allow 31400:31409/tcp"
FULLCONE = "If your router has a 'full-cone NAT' or similar setting, check it is not rewriting traffic."
PRUNE = "Remove unused Docker images: sudo docker image prune  (keeps images in use)"

RULES = {
    "sync": {
        "warn": ["Give the node 10 to 15 minutes; a short lag after a restart is normal.",
                 "If the lag keeps growing, restart the node's container: sudo docker restart <container name>"],
        "fail": [RUNNING,
                 RESTART + ". A large gap can take hours to catch up.",
                 "Check that the clock is set automatically: timedatectl. A wrong clock stops syncing.",
                 "Make sure the disk is not full: df -h"],
    },
    "peer": {
        "fail": [RUNNING, ROUTER, FIREWALL, FULLCONE],
    },
    "horizon": {
        "warn": ["Optional: turn on Horizon in the node's settings for exact ledger readings."],
        "fail": ["Update the node's container to the latest Pi Node release: the Pi network runs a newer "
                 "protocol than this node supports, so the node can no longer follow it."],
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
        "warn": ["The container restarted several times or reports unhealthy. Read the cause: sudo docker logs --tail 100 <container name>",
                 "Check disk space and memory; both are common causes of restarts."],
        "unknown": ["Node Doctor's helper on the node is not delivering data. Check it: systemctl status node-doctor-collect.timer",
                    "See what Node Doctor itself reports: sudo node-doctor report"],
    },
    "consensus": {
        "warn": ["Some validators your node listens to are missing or slow. Ledgers still close and this usually passes by itself."],
        "fail": ["If the Pi mainnet check is OK, the network is moving and the problem is on this node: check its internet connection and its peer connections.",
                 "If it has not recovered after 15 minutes, restart the node's container: sudo docker restart <container name>"],
    },
    "disk": {
        "warn": ["Disk is filling up. See what uses space: sudo du -xh --max-depth=1 / | sort -h | tail", PRUNE],
        "fail": ["Disk is almost full; the node can stop or corrupt its database. Free space now.", PRUNE,
                 "Consider a larger disk for the node's data folder."],
    },
    "peers": {
        "warn": [ROUTER, FIREWALL, FULLCONE,
                 "If your internet provider does not allow incoming connections, choose \"Not expected\" in Settings › Monitoring › Incoming connections."],
    },
    "clock": {
        "warn": ["Turn on automatic time: sudo timedatectl set-ntp true",
                 "Check it worked: timedatectl  (look for 'System clock synchronized: yes')"],
    },
}

OPTIONAL = {"horizon", "history", "public"}

LANG_NAMES = {"vi": "Vietnamese"}

SYSTEM_PROMPT = (
    "You are Node Doctor, a calm helper for people running a Pi Network node on their own computer. "
    "Most readers are not technical. Using ONLY the check results given, explain in at most 4 short "
    "sentences what is wrong (or that all is well), then give at most 5 numbered, concrete steps. "
    "Never ask for or mention seed phrases, passphrases, private keys or wallet details. "
    "Never suggest commands that delete data. Reply as JSON: "
    '{"summary": "...", "steps": ["...", "..."]}'
)


UNREACHABLE_STEPS = [
    "Check that the node is running on its computer: sudo docker ps on a Linux node, or look in Pi Desktop.",
    "In Settings › Node, set Node address to that computer's local IP address (for example 192.168.1.20). "
    "127.0.0.1 and host.docker.internal only work when the node runs on this computer.",
    "Press Save, then Check now. No restart is needed.",
    "If the node is on another computer, allow TCP ports 31401 to 31403 in that computer's firewall.",
]

STALL_STEPS = [
    "Do not restart the node: it is waiting with every other node and continues by itself when the network does.",
    "Nothing needs fixing on your side. This panel returns to normal when ledgers close again.",
]


def rule_diagnosis(report: dict) -> dict:
    if report.get("unreachable"):
        where = report.get("node") or "the configured address"
        return {"summary": f"Node Doctor can't reach your node at {where}. This is usually a wrong "
                           "Node address or a stopped node, not a problem with the node itself.",
                "steps": UNREACHABLE_STEPS, "source": "rules"}
    stall = bool((report.get("info") or {}).get("network_stall_s"))
    steps: list[str] = []
    problems = [c for c in report.get("checks", []) if c["status"] in ("warn", "fail")
                or (c["status"] == "unknown" and c["id"] == "container")]
    for c in problems:
        if stall and c["id"] in ("sync", "consensus"):
            continue        # the network's pause, not this node: no "restart it" advice
        for s in RULES.get(c["id"], {}).get(c["status"], []):
            if s not in steps:
                steps.append(s)
    core_problems = [c for c in problems if (c["id"] not in OPTIONAL or c["status"] == "fail")
                     and not (stall and c["id"] in ("sync", "consensus"))]
    score = report.get("score", 0)
    if stall and not core_problems:
        return {"summary": "The whole Pi network has stopped closing ledgers for a moment. Your node is "
                           "waiting with everyone else; this is not a problem on your side.",
                "steps": (STALL_STEPS + steps)[:5], "source": "rules"}
    if not core_problems:
        summary = f"Your node looks healthy (score {score})."
        summary += " A few optional extras are listed below." if steps else " Nothing to do right now."
    else:
        names = ", ".join(c["label"] for c in core_problems)
        summary = f"Score {score}. Needs attention: {names}."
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
        "messages": [{"role": "system", "content": SYSTEM_PROMPT + (
            f" Write the summary and the steps in {LANG_NAMES[cfg.get('lang')]}; keep commands and"
            " technical terms such as ledger, validator and container in English."
            if cfg.get("lang") in LANG_NAMES else "")},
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
