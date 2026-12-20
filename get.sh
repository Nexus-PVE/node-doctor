#!/bin/sh
# One-line installer for Node Doctor on a Linux Pi Node host.
#
#   curl -fsSL https://raw.githubusercontent.com/Nexus-PVE/node-doctor/main/get.sh | sudo sh
#   curl -fsSL https://raw.githubusercontent.com/Nexus-PVE/node-doctor/main/get.sh | sudo sh -s -- --agent --allow-from 192.168.1.30
#
# Downloads the source from GitHub into a temporary folder and runs linux/install.sh with the
# same options. Read it first if you like: it is this file plus linux/install.sh.
# NODE_DOCTOR_REF picks a branch or tag (default: main).
set -eu
REF=${NODE_DOCTOR_REF:-main}
case "$REF" in *[!A-Za-z0-9._/-]*|"") echo "error: bad NODE_DOCTOR_REF" >&2; exit 1;; esac
URL="https://codeload.github.com/Nexus-PVE/node-doctor/tar.gz/$REF"
[ "$(id -u)" = 0 ] || { echo "error: run with sudo (… | sudo sh)" >&2; exit 1; }
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
echo "Downloading Node Doctor ($REF)..."
if command -v curl >/dev/null; then
  curl -fsSL "$URL" -o "$TMP/src.tar.gz"
elif command -v wget >/dev/null; then
  wget -qO "$TMP/src.tar.gz" "$URL"
else
  echo "error: curl or wget is required" >&2; exit 1
fi
mkdir "$TMP/src"
tar xzf "$TMP/src.tar.gz" -C "$TMP/src" --strip-components=1
sh "$TMP/src/linux/install.sh" "$@"
