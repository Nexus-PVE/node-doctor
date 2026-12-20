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
  `timedatectl show` and `ufw status`, plus `pi-node status` when Pi's CLI is installed
  (`PINODE_STATUS=off` turns it off; lines naming a seed, secret, private key or passphrase are
  dropped). It counts log lines and drops their text.
- Terminal: the dashboard only shows an `ssh` command and an `ssh://` link for your own terminal.
  It has no shell, holds no SSH key and runs no commands. The SSH login setting rejects options and
  spaces, so a saved value can't smuggle `-o` flags into the command.
- Agent: separate listener serving one path, bearer token of at least 24 characters, compared in
  constant time. Plain HTTP on the LAN: keep it firewalled to your own PC.
