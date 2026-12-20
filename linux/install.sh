#!/bin/sh
# Node Doctor native install for a Linux Pi Node host (systemd).
#
#   sudo ./linux/install.sh                 dashboard on http://127.0.0.1:18431
#   sudo ./linux/install.sh --agent         also serve read-only facts to a Node Doctor
#                                           app on another computer (Pi Desktop), token-protected
#   sudo ./linux/install.sh --agent --allow-from 192.168.1.30
#                                           same, and allow that PC through ufw (if ufw is active)
#   sudo ./linux/install.sh --uninstall     remove units, code and user (keeps /etc/node-doctor)
#
# Creates: user node-doctor, /opt/node-doctor, /var/lib/node-doctor, /etc/node-doctor/node-doctor.env,
# node-doctor.service (unprivileged) and node-doctor-collect.timer (root, read-only helper).
set -eu

SRC=$(cd "$(dirname "$0")/.." && pwd)
ENV=/etc/node-doctor/node-doctor.env
UNITS="node-doctor.service node-doctor-collect.service node-doctor-collect.timer"

die() { echo "error: $*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || die "run with sudo"
command -v systemctl >/dev/null || die "systemd is required"

AGENT=0; ALLOW_FROM=""; UNINSTALL=0
while [ $# -gt 0 ]; do
  case "$1" in
    --agent) AGENT=1 ;;
    --allow-from) [ $# -ge 2 ] || die "--allow-from needs an IP address"; ALLOW_FROM=$2; AGENT=1; shift ;;
    --uninstall) UNINSTALL=1 ;;
    *) die "unknown option: $1" ;;
  esac
  shift
done
if [ -n "$ALLOW_FROM" ]; then
  python3 -c 'import ipaddress, sys; ipaddress.ip_address(sys.argv[1])' "$ALLOW_FROM" 2>/dev/null \
    || die "--allow-from must be a single IP address, e.g. 192.168.1.30"
fi

if [ "$UNINSTALL" = 1 ]; then
  systemctl disable --now node-doctor.service node-doctor-collect.timer 2>/dev/null || true
  for u in $UNITS; do rm -f "/etc/systemd/system/$u"; done
  systemctl daemon-reload
  rm -rf /opt/node-doctor /var/lib/node-doctor
  id node-doctor >/dev/null 2>&1 && userdel node-doctor
  echo "Node Doctor removed. Settings kept in /etc/node-doctor (delete it yourself if you want)."
  exit 0
fi

python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || die "Python 3.10 or newer is required"
command -v docker >/dev/null || echo "warning: docker not found; container facts will show as unavailable"

id node-doctor >/dev/null 2>&1 || useradd --system --no-create-home --home-dir /nonexistent \
  --shell /usr/sbin/nologin node-doctor

install -d -m 0755 /opt/node-doctor
rm -rf /opt/node-doctor/nodedoctor
cp -R "$SRC/nodedoctor" /opt/node-doctor/
find /opt/node-doctor -name __pycache__ -prune -exec rm -rf {} +
chown -R root:root /opt/node-doctor && chmod -R go-w /opt/node-doctor

install -d -m 0755 /var/lib/node-doctor
install -d -m 0755 -o root -g root /var/lib/node-doctor/facts
install -d -m 0750 -o node-doctor -g node-doctor /var/lib/node-doctor/data
install -d -m 0755 /etc/node-doctor

if [ ! -f "$ENV" ]; then
  cat > "$ENV" <<CONF
# Node Doctor settings. Restart after changes: sudo systemctl restart node-doctor
# Where the Pi Node's ports answer. 127.0.0.1 when the node runs on this machine.
NODE_HOST=127.0.0.1
# The dashboard has no login, so it listens on this machine only by default.
# Open it from another computer with: ssh -L 18441:127.0.0.1:18431 <this machine>, then http://localhost:18441
BIND=127.0.0.1
PORT=18431
CHECK_INTERVAL=60
# Container name, if auto-detect (image name contains "pi-node") picks the wrong one.
#CONTAINER_NAME=mainnet
# Optional alerts: https link from ntfy.sh, a Discord webhook or a Slack webhook.
#ALERT_WEBHOOK_URL=
# Agent mode: serve read-only facts to a Node Doctor app on another computer.
#AGENT_BIND=
#AGENT_PORT=18432
#AGENT_TOKEN=
CONF
  chmod 0640 "$ENV" && chown root:node-doctor "$ENV"
fi

if [ "$AGENT" = 1 ]; then
  if ! grep -q '^AGENT_TOKEN=..*' "$ENV"; then
    TOKEN=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
    sed -i "s|^#\{0,1\}AGENT_TOKEN=.*|AGENT_TOKEN=$TOKEN|; s|^#\{0,1\}AGENT_BIND=.*|AGENT_BIND=0.0.0.0|; s|^#AGENT_PORT=|AGENT_PORT=|" "$ENV"
    echo "Agent token (paste it into the Node Doctor app's 'Agent token' setting; shown once):"
    echo "  $TOKEN"
  else
    echo "Agent already set up; token unchanged (see AGENT_TOKEN in $ENV)."
  fi
  APORT=$(sed -n 's/^AGENT_PORT=//p' "$ENV"); APORT=${APORT:-18432}
  if [ -n "$ALLOW_FROM" ] && command -v ufw >/dev/null && ufw status | grep -q "Status: active"; then
    ufw allow from "$ALLOW_FROM" to any port "$APORT" proto tcp >/dev/null && echo "ufw: allowed $ALLOW_FROM to port $APORT"
  else
    echo "If this machine has a firewall, allow TCP $APORT from your Pi Desktop computer only."
  fi
  LANIP=$(hostname -I 2>/dev/null | awk '{print $1}')
  echo "In Pi Desktop > Node Doctor > Config set: Node address = ${LANIP:-<this machine IP>}, Linux node agent = http://${LANIP:-<this machine IP>}:$APORT, Agent token = (above)"
fi

for u in $UNITS; do install -m 0644 "$SRC/linux/$u" "/etc/systemd/system/$u"; done
systemctl daemon-reload
systemctl enable --now node-doctor-collect.timer
systemctl start node-doctor-collect.service || echo "warning: helper failed once; see journalctl -u node-doctor-collect"
systemctl enable --now node-doctor.service
systemctl restart node-doctor.service

PORT=$(sed -n 's/^PORT=//p' "$ENV"); BIND=$(sed -n 's/^BIND=//p' "$ENV")
echo "Node Doctor is running: http://${BIND:-127.0.0.1}:${PORT:-18431}"
echo "Status: systemctl status node-doctor node-doctor-collect.timer"
