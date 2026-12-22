# Node Doctor privacy policy

Last updated: 22 December 2026

Node Doctor runs entirely on your own machines: natively on a Linux node (systemd), and/or as a
SoloHost app inside a sandboxed Docker container started by Pi Desktop. It has no account, no
sign-in and no server of its own.

## What it reads
- Your Pi Node's public network ports, at the address you enter: the Horizon API (31401), the peer port (31402) and the history archive (31403).
- Feedback is never sent by the app. The Feedback window builds a report you can read, and only your own browser posts it to GitHub if you choose to.
- The public Pi mainnet API (api.mainnet.minepi.com), to compare ledgers.
- While the Network view is open: the last 60 ledgers and the fee statistics from your node's own Horizon API. Only ledger numbers, close times and transaction and operation counts are used; no accounts, hashes or transaction contents.
- Other nodes you add on the Nodes page: their check summary (level, score, lag, failing checks, uptime), read from each node's agent with the token you entered. Tokens are stored in the app's data folder, readable by the app only, and never shown again.
- Grafana: when no Grafana link is set, the app tries a connection to port 3000 of your node's address about once a minute to see whether Grafana is there. Nothing is sent to it.

- Native Linux install only: load, memory, swap and uptime from `/proc`; and, through the read-only helper, the node container's state, restart count, CPU and memory use, the number of error lines in its log in the last 10 minutes (the log text is not kept), free disk space, clock sync status and whether `ufw` allows the node ports; and, if Pi's `pi-node` command is installed, the text of its `pi-node status` report, with any line that mentions a seed, secret, private key or passphrase removed before it is stored; and peer details read from the node's local admin port (how many peers, their software versions, connection age and delay; peer addresses and node ids are not kept); and, from the same admin port, validator agreement counts, ledger apply time, history publishing counts and traffic rates; and the names and states of the programs inside the node container.

It never asks for, reads or stores your seed phrase, passphrase, wallet keys or node files. The SoloHost sandbox does not let it read your computer's files.

## What it stores
Check results (ledger numbers, scores, check statuses and which checks were behind a warning), free disk space readings, and one reading every 5 minutes of load, memory, swap and the node container's CPU and memory use (numbers only), for the last 7 days; the last 30 changes of the node's quorum set (how many validators, at how many failures it stops, the short hash of the set that stellar-core prints, the size of the wider quorum and whether its groups overlap; no validator names or node ids), the periods you marked as false alarms in History (start, end, warning or failure, and the checks behind it), your settings, and the list of nodes you added, in the app's own Docker volume or in `/var/lib/node-doctor` on Linux. Uninstalling with `--purge` deletes them.

## What it sends, and only if you choose to
- **Agent mode (Linux):** the node's health facts listed above, its check summary and its 7-day history are served on your LAN to a Node Doctor app that presents your agent token.
- **Metrics:** `/metrics` on the dashboard's own address gives numbers and states (no addresses, node ids, tokens or log text) to a Prometheus or Uptime Kuma that you point at it.
- **Alerts:** if you paste an alert link (ntfy, Telegram, Discord or Slack), a short message such as "My node: has a problem. Failing: Sync. Score 40." is sent to that link, in the page language you chose, plus a weekly summary (uptime, problem counts and time with warnings) if you turn it on. The node name you chose in Settings is included.
- **AI explainer:** if you pick an AI model, the latest check results are sent to the endpoint you entered. Nothing else is sent. With a local model (Ollama, LM Studio, Docker Model Runner) nothing leaves your computer.

## Update check
Once every 6 hours the dashboard reads one small file (the latest version number) from api.github.com (or raw.githubusercontent.com if that fails), so GitHub sees your IP address. Set `UPDATE_CHECK=off` to stop it.

## What it does not do
No analytics, no tracking, no ads, no cookies, and no data sent to the developer.

## Contact
Open an issue on the project's GitHub page, or contact the publisher through Pi Desktop. Security problems: see SECURITY.md.
