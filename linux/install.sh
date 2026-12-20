#!/bin/sh
# Node Doctor native install for a Linux Pi Node host (systemd).
#
#   sudo ./linux/install.sh                 dashboard on http://127.0.0.1:18431
#   sudo ./linux/install.sh --agent         also serve read-only facts to a Node Doctor
#                                           app on another computer (Pi Desktop), token-protected
#   sudo ./linux/install.sh --agent --allow-from 192.168.1.30
#                                           same, and allow that PC through ufw (if ufw is active)
#   sudo ./linux/install.sh --uninstall [--purge]
#                                           remove units, code and user (--purge also /etc/node-doctor)
# After install, manage it with the node-doctor command (status, update, uninstall, token, report).
#
# Creates: user node-doctor, /opt/node-doctor, /var/lib/node-doctor, /etc/node-doctor/node-doctor.env,
# node-doctor.service (unprivileged) and node-doctor-collect.timer (root, read-only helper).
set -eu

SRC=$(cd "$(dirname "$0")/.." && pwd)
ENV=/etc/node-doctor/node-doctor.env
UNITS="node-doctor.service node-doctor-collect.service node-doctor-collect.timer node-doctor-update.service node-doctor-update.path node-doctor-update.timer"

die() {
  echo "error: $*" >&2
  [ -x /usr/local/bin/node-doctor ] && echo "For a problem report to paste, run: sudo node-doctor report" >&2
  echo "If this keeps failing, tell us: https://github.com/Nexus-PVE/node-doctor/issues/new?template=install-problem.yml" >&2
  exit 1
}
[ "$(id -u)" = 0 ] || die "run with sudo"
if [ ! -d /run/systemd/system ] || ! command -v systemctl >/dev/null; then
  die "this installer needs systemd (Debian, Ubuntu, Raspberry Pi OS, Fedora, RHEL, Arch, openSUSE...).
For Unraid, Alpine or other non-systemd systems, run the Docker image instead (see README)."
fi

# Install a package with whatever package manager this distro uses.
pkg_install() {
  if command -v apt-get >/dev/null; then DEBIAN_FRONTEND=noninteractive apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "$@"
  elif command -v dnf >/dev/null; then dnf install -y -q "$@"
  elif command -v yum >/dev/null; then yum install -y -q "$@"
  elif command -v pacman >/dev/null; then pacman -Sy --noconfirm --needed "$@"
  elif command -v zypper >/dev/null; then zypper --non-interactive install "$@"
  else return 1
  fi
}

AGENT=0; ALLOW_FROM=""; UNINSTALL=0; PURGE=0
while [ $# -gt 0 ]; do
  case "$1" in
    --agent) AGENT=1 ;;
    --allow-from) [ $# -ge 2 ] || die "--allow-from needs an IP address"; ALLOW_FROM=$2; AGENT=1; shift ;;
    --uninstall) UNINSTALL=1 ;;
    --purge) PURGE=1 ;;
    *) die "unknown option: $1" ;;
  esac
  shift
done

if [ "$UNINSTALL" = 1 ]; then
  systemctl disable --now node-doctor.service node-doctor-collect.timer node-doctor-update.path node-doctor-update.timer 2>/dev/null || true
  for u in $UNITS; do rm -f "/etc/systemd/system/$u"; done
  systemctl daemon-reload
  rm -rf /opt/node-doctor /var/lib/node-doctor
  rm -f /usr/local/bin/node-doctor
  id node-doctor >/dev/null 2>&1 && userdel node-doctor
  if [ "$PURGE" = 1 ]; then
    rm -rf /etc/node-doctor
    echo "Node Doctor removed completely, including /etc/node-doctor."
  else
    echo "Node Doctor removed. Settings kept in /etc/node-doctor (use --purge to delete them too)."
  fi
  exit 0
fi

if ! command -v python3 >/dev/null; then
  echo "Installing python3 (needed to run Node Doctor)..."
  if command -v pacman >/dev/null; then pkg_install python; else pkg_install python3; fi \
    || die "please install Python 3.8 or newer, then run this again"
fi
python3 -c 'import sys; sys.exit(sys.version_info < (3, 8))' || die "Python 3.8 or newer is required (found $(python3 -V 2>&1))"
if [ -n "$ALLOW_FROM" ]; then
  python3 -c 'import ipaddress, sys; ipaddress.ip_address(sys.argv[1])' "$ALLOW_FROM" 2>/dev/null \
    || die "--allow-from must be a single IP address, e.g. 192.168.1.30"
fi
command -v docker >/dev/null || echo "warning: docker not found; container facts will show as unavailable"

NOLOGIN=$(command -v nologin || echo /bin/false)
id node-doctor >/dev/null 2>&1 || useradd --system --no-create-home --home-dir /nonexistent \
  --shell "$NOLOGIN" --user-group node-doctor

install -d -m 0755 /opt/node-doctor
rm -rf /opt/node-doctor/nodedoctor
cp -R "$SRC/nodedoctor" /opt/node-doctor/
cp "$SRC/linux/install.sh" "$SRC/get.sh" "$SRC/VERSION" /opt/node-doctor/
install -d -m 0755 /usr/local/bin
install -m 0755 "$SRC/linux/node-doctor" /usr/local/bin/node-doctor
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
# Optional phone alerts: an ntfy topic link, a Telegram bot sendMessage link with ?chat_id=,
# or a Discord or Slack webhook. WEEKLY_SUMMARY=on also sends a 7-day summary on Mondays.
#ALERT_WEBHOOK_URL=
#WEEKLY_SUMMARY=off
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
    echo "Agent token (keep it private: don't paste it into chats, issues or screenshots):"
    echo "  $TOKEN"
  else
    echo "Agent already set up; token unchanged (see AGENT_TOKEN in $ENV)."
  fi
  APORT=$(sed -n 's/^AGENT_PORT=//p' "$ENV"); APORT=${APORT:-18432}
  if [ -n "$ALLOW_FROM" ] && command -v ufw >/dev/null && ufw status | grep -q "Status: active"; then
    ufw allow from "$ALLOW_FROM" to any port "$APORT" proto tcp >/dev/null && echo "ufw: allowed $ALLOW_FROM to port $APORT"
  elif [ -n "$ALLOW_FROM" ] && command -v firewall-cmd >/dev/null && [ "$(firewall-cmd --state 2>/dev/null)" = running ]; then
    RULE="rule family=$(case $ALLOW_FROM in *:*) echo ipv6;; *) echo ipv4;; esac) source address=$ALLOW_FROM port port=$APORT protocol=tcp accept"
    firewall-cmd -q --permanent --add-rich-rule="$RULE" && firewall-cmd -q --reload && echo "firewalld: allowed $ALLOW_FROM to port $APORT"
  elif command -v ufw >/dev/null && ufw status 2>/dev/null | grep -q "Status: active"; then
    echo "ufw is active: allow your Pi Desktop computer with: sudo ufw allow from <PC IP> to any port $APORT proto tcp"
  elif command -v firewall-cmd >/dev/null && [ "$(firewall-cmd --state 2>/dev/null)" = running ]; then
    echo "firewalld is running: allow your Pi Desktop computer with:"
    echo "  sudo firewall-cmd --permanent --add-rich-rule='rule family=ipv4 source address=<PC IP> port port=$APORT protocol=tcp accept' && sudo firewall-cmd --reload"
  else
    echo "No active ufw or firewalld found: port $APORT is reachable from your LAN (nothing to open)."
  fi
  LANIP=$(ip -4 route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p' | head -n1)
  [ -n "$LANIP" ] || LANIP=$(hostname -I 2>/dev/null | cut -d' ' -f1)
  echo ""
  echo "In the Linux Node Doctor app in Pi Desktop, click 'Connect to your Linux node' (or Settings) and enter:"
  echo "  Node address:     ${LANIP:-<this machine IP>}"
  echo "  Agent token:      the token (show it again: sudo node-doctor token)"
  if [ "$APORT" = 18432 ]; then
    echo "  Linux node agent: leave empty (the Node address on port 18432 is used)"
  else
    echo "  Linux node agent: ${LANIP:-<this machine IP>}:$APORT"
  fi
  echo "Tip: reserve ${LANIP:-this IP} for this machine in your router (DHCP reservation) so it never changes."
fi

# Clash checks: another program on our port, or an older Node Doctor container.
WANT=$(sed -n 's/^PORT=//p' "$ENV"); WANT=${WANT:-18431}
if ! systemctl is-active --quiet node-doctor.service 2>/dev/null && command -v ss >/dev/null \
   && ss -ltnH 2>/dev/null | grep -Eq "[:.]$WANT[[:space:]]"; then
  echo "warning: port $WANT is already in use by another program (see: sudo ss -ltnp | grep $WANT)."
  echo "         Stop it, or set another PORT in $ENV and run: sudo systemctl restart node-doctor"
fi
if command -v docker >/dev/null; then
  OLD=$(docker ps -a --format '{{.Names}} {{.Image}}' 2>/dev/null | sed -n 's/^\([^ ]*\) .*node-doctor.*/\1/p' | tr '\n' ' ')
  if [ -n "$OLD" ]; then
    echo "note: an older Node Doctor container is on this machine: $OLD"
    echo "      You only need one copy. Remove it with: sudo docker rm -f $OLD"
  fi
fi

PY=$(command -v python3)
install -d -m 0755 /etc/systemd/system
for u in $UNITS; do
  sed "s|/usr/bin/python3|$PY|" "$SRC/linux/$u" > "/etc/systemd/system/$u"
  chmod 0644 "/etc/systemd/system/$u"
done
systemctl daemon-reload
systemctl enable --now node-doctor-collect.timer
systemctl start node-doctor-collect.service || echo "warning: helper failed once; see journalctl -u node-doctor-collect"
systemctl enable --now node-doctor.service
systemctl restart node-doctor.service
# Update now (dashboard) and the daily check. The timer installs nothing unless
# Automatic updates is switched on in Settings.
systemctl enable --now node-doctor-update.path node-doctor-update.timer >/dev/null 2>&1 \
  || echo "warning: could not enable the update units; use sudo node-doctor update"

PORT=$(sed -n 's/^PORT=//p' "$ENV"); BIND=$(sed -n 's/^BIND=//p' "$ENV")
# Prove it: the service must stay up and the dashboard must answer before we say "running".
case "${BIND:-127.0.0.1}" in 0.0.0.0|"") PROBE=127.0.0.1 ;; *) PROBE=$BIND ;; esac
UP=0; n=0
while [ "$n" -lt 15 ]; do
  if python3 -c 'import sys, urllib.request; urllib.request.urlopen("http://%s:%s/api/status" % (sys.argv[1], sys.argv[2]), timeout=3)' \
       "$PROBE" "${PORT:-18431}" 2>/dev/null; then UP=1; break; fi
  n=$((n + 1)); sleep 1
done
[ "$UP" = 1 ] || die "Node Doctor was installed but the dashboard does not answer on port ${PORT:-18431}.
See why with: sudo journalctl -u node-doctor -n 30"
echo "Node Doctor is running: http://${BIND:-127.0.0.1}:${PORT:-18431}"
echo "Manage it with: node-doctor status | sudo node-doctor update | sudo node-doctor uninstall [--purge] | sudo node-doctor report"
