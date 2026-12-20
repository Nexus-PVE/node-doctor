# Security policy

Node Doctor is read-only by design. A report is welcome if you find a way for it to change
anything on the host, the node or the container; to read the node's data folder, seed or keys;
to leak the agent token or AI key; or to serve the agent facts without a valid token.

## Reporting

Please use GitHub's private vulnerability reporting (the repository's **Security** tab,
"Report a vulnerability"). Do not open a public issue for security problems.

We aim to reply within 7 days and to ship a fix for confirmed issues within 30 days.

## Supported versions

Only the latest release gets fixes.

## Design notes

- Dashboard: unprivileged `node-doctor` user, systemd sandbox (`ProtectSystem=strict`, no
  capabilities), loopback-only by default, strict Content-Security-Policy, no third-party code.
- Helper: root, fixed argument lists (no shell), only `docker ps/inspect/stats/logs`,
  `timedatectl show` and `ufw status`. It counts log lines and drops their text.
- Agent: separate listener serving one path, bearer token of at least 24 characters, compared in
  constant time. Plain HTTP on the LAN: keep it firewalled to your own PC.
