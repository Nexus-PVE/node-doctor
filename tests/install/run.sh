#!/bin/sh
# Install test: run the real installer inside a systemd container of one Linux system
# and check that the dashboard answers, then reinstall and uninstall.
#
#   sh tests/install/run.sh debian:12
#
# Needs Docker on a Linux host. The image starts with no Python: the installer has to
# bring what it needs. Used by the "install" job in .github/workflows/ci.yml.
set -eu
IMAGE=${1:?usage: run.sh IMAGE (e.g. debian:12)}
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
NAME="nd-install-$(echo "$IMAGE" | tr -c 'A-Za-z0-9\n' '-')"
TAG="$NAME-img"
WANT=$(cat "$ROOT/VERSION")

# The stock images have no init system: add systemd only (what a real machine already has).
# An image that already has systemd is used as it is.
if docker run --rm "$IMAGE" test -x /usr/lib/systemd/systemd 2>/dev/null; then
  TAG=$IMAGE
else
  case "$IMAGE" in
    debian:*|ubuntu:*) SETUP="apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq systemd systemd-sysv >/dev/null" ;;
    fedora:*|rockylinux:*|almalinux:*) SETUP="dnf install -y -q systemd" ;;
    opensuse/*) SETUP="zypper --non-interactive --quiet install systemd >/dev/null" ;;
    *) echo "unknown image family: $IMAGE" >&2; exit 2 ;;
  esac
  printf 'FROM %s\nRUN %s\n' "$IMAGE" "$SETUP" | docker build -q -t "$TAG" - >/dev/null
fi

docker rm -f "$NAME" >/dev/null 2>&1 || true
trap 'docker rm -f "$NAME" >/dev/null 2>&1 || true' EXIT
docker run -d --name "$NAME" --privileged --cgroupns=host --tmpfs /run --tmpfs /tmp \
  -v /sys/fs/cgroup:/sys/fs/cgroup:rw -v "$ROOT:/src:ro" --stop-signal SIGRTMIN+3 "$TAG" /usr/lib/systemd/systemd >/dev/null
inside() { docker exec "$NAME" sh -c "$1"; }
fail() { echo "FAIL ($IMAGE): $*" >&2; inside "node-doctor report" 2>&1 | tail -60 >&2 || true; exit 1; }

i=0; until inside "systemctl is-system-running 2>/dev/null | grep -Eq 'running|degraded'"; do
  i=$((i + 1)); [ "$i" -lt 30 ] || { echo "FAIL ($IMAGE): systemd did not start in the test container" >&2; exit 1; }
  sleep 1
done

echo "== $IMAGE: install with --agent"
# A copy, as a user would have after unpacking a release (the mount is read-only).
# The installer prints the new agent token; keep it out of the test log.
inside "cp -R /src /root/nd && sh /root/nd/linux/install.sh --agent >/root/install.log 2>&1" && OK=1 || OK=0
inside "sed -E 's/^  [A-Za-z0-9_-]{40,}\$/  [token hidden in the test log]/' /root/install.log"
[ "$OK" = 1 ] || fail "installer exited with an error"

inside "systemctl is-active --quiet node-doctor.service" || fail "dashboard service is not active"
inside "systemctl is-active --quiet node-doctor-collect.timer" || fail "helper timer is not active"
inside "test -s /var/lib/node-doctor/facts/facts.json" || fail "helper wrote no facts file"
GOT=$(inside "node-doctor report 2>/dev/null" | sed -n 's/^dashboard answer: version //p')
[ "$GOT" = "$WANT" ] || fail "dashboard answered version '$GOT', expected '$WANT'"
inside "node-doctor status" | grep -q "Linux Node Doctor $WANT" || fail "node-doctor status shows the wrong version"

TOKEN=$(inside "node-doctor token 2>/dev/null")
[ -n "$TOKEN" ] || fail "no agent token"
if inside "node-doctor report 2>&1" | grep -qF "$TOKEN"; then fail "the report contains the agent token"; fi

echo "== $IMAGE: install again (update path)"
inside "sh /root/nd/linux/install.sh" || fail "second install exited with an error"
[ "$(inside "node-doctor token 2>/dev/null")" = "$TOKEN" ] || fail "reinstall changed the agent token"
inside "systemctl is-active --quiet node-doctor.service" || fail "dashboard not active after reinstall"

echo "== $IMAGE: uninstall --purge"
inside "node-doctor uninstall --purge" || fail "uninstall exited with an error"
inside "test ! -e /opt/node-doctor && test ! -e /etc/node-doctor && test ! -e /usr/local/bin/node-doctor" || fail "files left after uninstall"
if inside "id node-doctor >/dev/null 2>&1"; then fail "user left after uninstall"; fi
echo "PASS ($IMAGE)"
