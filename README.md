<p align="center"><img src="docs/brand/logo-512.png" alt="Linux Node Doctor logo" width="160"></p>

# Linux Node Doctor

A one-page, terminal-style health dashboard for a Pi Network node running on Linux.
Read-only, standard-library Python, no telemetry.

![Linux Node Doctor dashboard (demo data)](docs/screenshot.png)

Node Doctor checks your node every minute by default (choose 3 seconds to 5 minutes in Settings): sync against Pi mainnet, the peer port, Horizon and
the history archive, the node's Docker container, disk, memory, swap and clock sync. When something
is wrong, the doctor panel explains it in plain words and gives fix steps (built-in rules, or any
OpenAI-compatible model you choose).

Not affiliated with or endorsed by the Pi Core Team.

| 7-day history | Resource trends | Network view |
| --- | --- | --- |
| ![History window: uptime by day and the list of incidents (demo data)](docs/history.png) | ![Trends window: load, memory, swap and container use over 7 days (demo data)](docs/trends.png) | ![Network window: ledgers, fees, validators and quorum changes (demo data)](docs/network.png) |

All screenshots show the built-in demo data (`DEMO=on`), not a real node. The page is also
available in Vietnamese: [screenshot](docs/screenshot-vi.png).

## What's new

- **0.9.6** The swap bar no longer turns red just because swap is full. Linux leaves idle pages
  in swap long after memory has become free again, so the bar now follows memory: green while
  memory is free (with a short note when swap is full), orange or red only when memory is short
  too. Trends no longer marks a swap peak as a warning.
- **0.9.5** Fix: a malformed time-zone value in a history request (for example `tz=--5`) made the
  agent close the connection without an answer, and the dashboard answer with an error. It now
  counts as UTC. The agent answers any unexpected error with a short 500 instead of silence.
- **0.9.4** Mark a past warning or incident as a **false alarm** in History, with undo: it then
  counts as healthy time and stays listed with the mark. Warnings now have their own rows in
  History. A little more room above the 24 h health strip.
- **0.9.3** The disk-full forecast no longer raises a warning from less than three days of
  readings (a burst of writes looked like a trend). Until then it is shown as an early estimate,
  and warns only when that estimate is under a week.
- **0.9.2** Quorum change alerts: one message when your node's quorum set changes or the wider
  quorum's groups stop overlapping. Resource trends: load, memory, swap and container use over
  24 hours and 7 days (key `u`).
- **0.9.0** History archive freshness check. Uptime and warning time are now shown separately,
  with the checks behind each warning. A first failure is checked twice before it counts.
- **0.8.x** Settings in tabs, a choice of fonts, and English or Vietnamese.
- **0.7.x** Phone alerts (Slack, Telegram, Discord, ntfy) and a weekly summary, protocol upgrade
  warnings, several nodes on one page, maintenance mode, and a ready-made Grafana dashboard.
- **0.6.x** Disk-full forecast, "your node or the whole Pi network?" for every incident, and the
  node's own 7-day history in the Pi Desktop copy.
- **0.5.x** 7-day history with incidents, and `/metrics` for Prometheus and Uptime Kuma.

Questions, ideas and problem reports are welcome: press **Feedback** in the app or open an
[issue](https://github.com/Nexus-PVE/node-doctor/issues).

## Start here

**Step-by-step guide for new users: [docs/INSTALL.md](docs/INSTALL.md).**

Where does your Pi Node run?

- **On a Linux machine, and you check it on that machine (or over SSH):**
  ```sh
  curl -fsSL https://raw.githubusercontent.com/Nexus-PVE/node-doctor/main/get.sh | sudo sh
  ```
- **On a Linux machine, and you want to see it in Pi Desktop on your Windows or Mac PC:**
  run this on the Linux node (use your PC's LAN IP), then follow [Agent mode](#agent-mode-linux-node--pi-desktop-on-another-computer):
  ```sh
  curl -fsSL https://raw.githubusercontent.com/Nexus-PVE/node-doctor/main/get.sh | sudo sh -s -- --agent --allow-from 192.168.1.30
  ```
- **In Pi Desktop on Windows or Mac:** you probably don't need this app; Pi Desktop's own
  Troubleshooting page covers that node.

Updating later: **Settings › Software update › Check for updates**, then **Update now** (on the
Linux dashboard, or from the Pi Desktop app, which updates the Linux node for you), or switch on
**Automatic updates** (off by default; checks once a day), or run `sudo node-doctor update`. The
top bar shows an amber **update** tag when a newer version is published. The top bar of the
dashboard always says which copy you are looking at: **on this node**, **via agent** (Pi Desktop
reading a Linux node) or **Pi Desktop app** (network checks only), next to the version number.

**Upgrading from 0.1.x?** Uninstall the old Node Doctor in Pi Desktop first (and remove any
container you started by hand: `docker ps -a --filter name=node-doctor`), then use the commands above.

## Three ways to run it

| Setup | What you install | What you see |
| --- | --- | --- |
| **Linux node, view on the node** | Native install on the node | Everything |
| **Linux node, view from Pi Desktop** (Windows or macOS) | Native install with `--agent` on the node, plus the SoloHost app in Pi Desktop | Everything |
| **Pi Desktop only** | SoloHost app | Network checks only (sync, ports, Horizon, history) |

### Native install (Linux, systemd)

```sh
curl -fsSL https://raw.githubusercontent.com/Nexus-PVE/node-doctor/main/get.sh | sudo sh
# or from a copy of the source:  sudo ./linux/install.sh   (add --agent for Pi Desktop, see below)
```

Requires systemd. Python 3.8+ is installed for you if missing. It creates:

- `node-doctor.service`: the dashboard, as the unprivileged user `node-doctor`, heavily sandboxed.
  It listens on `127.0.0.1:18431` because the dashboard has no login. From your laptop:
  `ssh -L 18441:127.0.0.1:18431 user@your-node`, then open http://localhost:18441
  (a different local port, because the Pi Desktop copy of Node Doctor uses 18431 on your PC).
- `node-doctor-collect.timer`: a read-only helper that runs as root once a minute, because the
  Docker socket and `ufw` need root. It runs only `docker ps/inspect/stats/logs`, `timedatectl show`
  and `ufw status`, and writes one JSON file. Container logs are counted, never stored. If Pi's own
  `pi-node` command is installed, it also keeps the `pi-node status` report (every 5 minutes, colours
  removed, any line mentioning a seed, secret, private key or passphrase hidden). Set
  `PINODE_STATUS=off` in the env file to skip that.
- Settings in `/etc/node-doctor/node-doctor.env`. Restart after changes: `sudo systemctl restart node-doctor`.

Manage it afterwards with one command:

```sh
node-doctor status                     # running? version? where to open it
sudo node-doctor report                # text to paste into a problem report (no token, addresses masked)
sudo node-doctor update                # download the latest release and reinstall (settings and agent token kept)
sudo node-doctor update FILE.tar.gz    # same, from a release file you downloaded
node-doctor update --check             # is a newer version published?
sudo node-doctor token [--new]         # show the agent token, or make a new one (old one stops working)
sudo node-doctor uninstall --purge     # remove everything, settings included (leave out --purge to keep /etc/node-doctor)
```

### Agent mode: Linux node + Pi Desktop on another computer

`sudo ./linux/install.sh --agent` also opens a second endpoint on port 18432. It serves the node's
health facts, its check summary and its history, and only to callers with the token the installer
prints once.
Allow it from your PC only, for example `sudo ufw allow from 192.168.1.30 to any port 18432 proto tcp`.

In Pi Desktop, install Node Doctor from SoloHost and set:

- **Node address**: the node's LAN IP, for example `192.168.1.20`
- **Linux node agent**: `http://192.168.1.20:18432`
- **Agent token**: the token from the installer

The token travels in plain HTTP on your LAN. It unlocks the node's health facts and history, and it
can ask the node to update Node Doctor itself to the latest official release (the **Update now**
button). It cannot control the node, run commands or change settings. Keep it private.

### Several nodes on one page

Press **nodes** under the health score (or `m`) to see every node side by side: health, score,
ledgers behind, peers, protocol, 24 h uptime, when it was last checked and what is wrong. A node
that does not answer shows as DOWN.

Each extra node needs Linux Node Doctor 0.7.0 or newer installed with `--agent`. On the
**Nodes** page, enter its name, its LAN IP and its agent token
(`sudo grep AGENT_TOKEN /etc/node-doctor/node-doctor.env` on that node). The list is kept in this
machine's data folder, readable by Node Doctor only, and the page never shows a token again. Allow
port 18432 on each node only from the machine that runs this page.

### Pi Desktop only (SoloHost)

Install Node Doctor from SoloHost in Pi Desktop. SoloHost runs it in a sealed container
(no host folders, devices or Docker socket), so the system and container panels say
"not available" unless you point it at an agent.

## Settings

Press **Settings** (or `s`) in the dashboard. The settings are grouped in five tabs, so the
window never needs scrolling (arrow keys move between tabs):

| Tab | What is in it |
|---|---|
| **Node** | node name and address, the agent address and token (Pi Desktop), the container name, SSH login |
| **Monitoring** | how often to check, whether incoming connections are expected (choose "Not expected" behind CGNAT or without port forwarding), the disk warning level, the Grafana link, maintenance mode |
| **Alerts** | alert link, weekly summary, test alert |
| **Appearance** | theme, font, language |
| **Update** | version, Check for updates, automatic updates (Linux node) |

They are saved in the app's data folder and override the env file / SoloHost Config.

**If the node's LAN IP changes:** the native dashboard and the agent use `127.0.0.1` and all
interfaces, so they keep working. Only the Pi Desktop side stores the node's address: update it in
Settings, or better, reserve the IP for the node in your router (DHCP reservation). With an agent
set, you only enter one address: the node address defaults to the agent's.

## Phone alerts and weekly summary

Paste one link in **Settings › Alert link** and Linux Node Doctor messages your phone when the node
has been failing for 3 checks and at least 2 minutes, and again when it is back to normal. Press
**Send test alert** after saving to check the link. The message holds the node name, the failing
checks and the score, nothing else (no addresses, keys or node ids).

- **ntfy** (no account): install the ntfy app, subscribe to a topic with a long, hard-to-guess
  name, and paste `https://ntfy.sh/that-topic-name`. Anyone who knows a topic name on ntfy.sh can
  read it, so don't use a short or obvious one. A self-hosted ntfy works the same way.
- **Telegram**: create a bot with @BotFather (`/newbot`) and copy its token. Send your bot any
  message, then open `https://api.telegram.org/bot<token>/getUpdates` in a browser and copy the
  number after `"chat":{"id":`. Paste
  `https://api.telegram.org/bot<token>/sendMessage?chat_id=<that number>`.
- **Discord or Slack**: paste a channel's incoming webhook link.

The link is kept hidden like a password: the Settings page never shows it again, only that one is
saved. **Weekly summary** (off by default) sends the last 7 days on Monday from 09:00, this
machine's time: uptime, how much of the week was monitored, problems with your node and the
longest one, and Pi network pauses that were not your node's fault.

### Protocol upgrade warnings

Linux Node Doctor compares three numbers it reads itself: the protocol the Pi network runs (public
Pi API), the protocol your node runs and the highest it supports (your node's Horizon). The ledger
panel shows **upgrade: ready** when your node can follow the network, and the Node API check fails
with **UPDATE NODE** when it can't. When the network moves to a new protocol, the alert link gets
one message: informational if your node supports it, urgent if it does not. It does not predict
upgrades before they happen: there is no official source for that it can check.

### Quorum change alerts

From 0.9.2 (native Linux install) Node Doctor watches four numbers that stellar-core reports about
your node's quorum: how many validators are in its quorum set, at how many failures it stops, the
short hash of the set, and whether all groups of the wider quorum overlap. A change that shows in
two readings in a row is recorded and the alert link gets one message:

- **quorum set changed**: informational. Normal after a node update or a configuration change;
  worth a look if you made neither.
- **quorum groups no longer overlap**: urgent. The network could split. It comes from validator
  configurations across the network, not from a fault on your machine.
- **quorum groups overlap again**: the all-clear.

Validators that are only missing or slow for a while are not a change (the Consensus check covers
those). A change in the size of the wider quorum is listed but not sent. The last three changes are
shown in the **Network** window. During maintenance mode changes are recorded without a message.
No validator names or node ids are read or kept. The Pi Desktop copy shows the Linux node's own
list when the node runs 0.9.2 or newer.

### Maintenance mode

Before planned work (rebooting the machine, updating the node image, moving disks), open
**Settings › Maintenance mode**, pick how long (30 min, 1 h, 4 h, 24 h or until you end it) and
click **Start**. While it is on, the health panel shows an amber **maintenance** tag, the alert
link gets no down or recovered messages, and the checks taken are left out of uptime, the History
incidents and the weekly summary (History counts the time as maintenance). Checks keep running,
so the page still shows what is happening. **End maintenance** turns it off early; it also ends by
itself at the chosen time and stays on across a restart of Node Doctor. Prometheus gets
`node_doctor_maintenance 1` while it is on.

## Themes, fonts and language

**Settings › Appearance › Theme** switches colours: Default (dark teal), Dracula, Gruvbox, Nord,
Green screen and Paper (light). The choice is previewed as you pick it and saved with the other
settings.

**Font** picks the type. **Hermes** (the default) keeps the original look, where each theme brings
its own font. **System** uses your computer's interface font (Mac: SF Pro, Windows: Segoe UI) and
**System monospace** its code font (Mac: SF Mono, Windows: Cascadia Mono). **JetBrains Mono**
(JetBrains IDEs), **Cascadia Code** (Windows Terminal), **IBM Plex Mono** and **Source Code Pro**
(Adobe) come with Linux Node Doctor (SIL Open Font License, Latin + Vietnamese, files in
`nodedoctor/static/fonts/`), so they look the same everywhere and nothing is downloaded from the
internet.

**Language** switches the page between English and **Tiếng Việt**. Labels, buttons, Settings,
panel titles, check names and status words are translated; names, addresses, logs and the doctor's
longer advice stay as they are. Translations live in `nodedoctor/static/i18n.js`; corrections are
welcome.

## Terminal

Press **Terminal** (or `t`) for a one-click hand-off to your own terminal: **Open in Terminal** opens
`ssh://` in your system's terminal (macOS and most Linux desktops), **Copy** gives you the `ssh`
command for anything else (PowerShell on Windows). It uses your own SSH keys; Node Doctor never runs
commands for you and holds no SSH key. Set the login (`you@192.168.1.20` or an alias from
`~/.ssh/config`) in Settings › SSH login. The same dialog shows the latest `pi-node status` report.

### Feedback

Press **Feedback** (key `f`) to report a problem or suggest an idea. The app shows a short report
(versions and check results, addresses masked, no tokens) and opens the project's GitHub issue
form in your own browser with it filled in. Node Doctor sends nothing by itself and has no
usage tracking. If the dashboard never opens, run `sudo node-doctor report` on the node and paste
its text into the
[install problem form](https://github.com/Nexus-PVE/node-doctor/issues/new?template=install-problem.yml).

### History

**Uptime and warnings are two different numbers.** Uptime is the share of checks without a
*failure*. Time spent with a *warning* (for example the node a few dozen ledgers behind) does not
lower uptime, so it is shown next to it: under the 24 h strip ("failing 4 min · warnings 2.1 h"), in
History for 24 hours, 7 days and each day, and in the weekly summary, each with the checks that
caused it. Events name the check behind every change of level.

A failure seen for the first time is checked once more after 1.5 seconds before it is recorded,
so one missed answer does not become an incident.

Press **7-day history** under the health strip (key `h`) for uptime over the last 24 hours and
7 days, a bar per day, and the list of incidents: when each started, how long it lasted and which
checks failed, and whether the cause was your node or the whole Pi network. Time when Node Doctor
itself was not running is shown as not monitored, never as healthy. **Copy report** gives the same as
plain text to share. The history is kept for 7 days. The Pi Desktop copy shows the Linux node's own
history (from the agent, 0.6.0 or newer), so it is complete even when your computer was asleep.
From 0.9.0 the 24 h strip, the uptime figure, the chart and the events on the main page come from
the node as well (the node must run 0.9.0 too; with an older node they come from this copy).

**False alarms (0.9.4).** History lists every warning period next to the incidents. When one
turns out to be wrong (a check that misjudged, a test you ran yourself), press **false alarm** on
its row. That period then counts as healthy time in uptime, in the warning totals, on the 24 h
strip and in the weekly summary. Nothing is deleted: the row stays in History as "marked as false
alarm", the totals say how much time was marked, Copy report lists it, and **undo** counts it
again. Only a period that has ended can be marked, and a pause of the whole Pi network cannot (it
is never counted against your node anyway). In the Pi Desktop copy the mark is made on the Linux
node, where the history lives; the node must run 0.9.4 or newer, otherwise the mark applies to
this copy's own history.

**Trends (0.9.1).** Press **trends** in the system panel (key `u`) for how busy the node's machine
has been over the last 24 hours or 7 days: load against the number of cores, memory, swap, and the
node container's CPU and memory, each with its current, average and peak value. Node Doctor takes
one reading every 5 minutes and keeps 7 days. When memory or swap use has been climbing by a point
or more a day for at least two days, the window says so. Swap being full is not a warning by
itself: it matters only when memory is short too (0.9.6). The readings need the native Linux install
(they come from `/proc` and the read-only helper). The Pi Desktop copy shows the Linux node's own
readings; the node must run 0.9.1 or newer.

**Network stalls.** When the public network has not closed a ledger for over a minute and Node
Doctor has itself watched its ledger number stand still for a minute, Sync shows a warning saying the whole network has stopped,
not your node. Such stalls are listed in History but not counted as downtime.

**Disk forecast.** Node Doctor notes free space every 10 minutes. After 12 hours of data the Disk
check says how fast the node's folders grow and warns when one would be full within 30 days
(failing within 7). Until there are three days of data the forecast is only shown as an early
estimate: it does not change the health level, except for a warning when the estimate is under a
week (0.9.3).

### Metrics for Prometheus, Grafana and Uptime Kuma

The dashboard also serves `GET /metrics` in the Prometheus text format: health score, one result
per check (0 ok, 1 warning, 2 failing), ledger numbers and lag, peer counts, quorum state, container
and disk use. Numbers and states only: no addresses, node ids, tokens or log text. It is read-only
and on the same port as the dashboard, so the same rule applies: it listens on this machine only
unless you change `BIND`, and it has no login.

```yaml
# prometheus.yml, with Prometheus on the node itself
scrape_configs:
  - job_name: node-doctor
    static_configs:
      - targets: ["127.0.0.1:18431"]
```

In Uptime Kuma, add an "HTTP(s) - Keyword" monitor for `http://127.0.0.1:18431/metrics` with the
keyword `node_doctor_healthy 1`.

### Grafana dashboard

A ready-made dashboard is in [`grafana/linux-node-doctor.json`](grafana/linux-node-doctor.json).
It reads the `/metrics` above through Prometheus, so set up the scrape first.

1. In Grafana, open **Dashboards › New › Import**.
2. Upload `grafana/linux-node-doctor.json` (or paste its contents).
3. Pick your Prometheus data source and click **Import**.

**No Grafana yet?** [`grafana/stack/`](grafana/stack/) starts Prometheus and Grafana with this
dashboard already loaded, on the machine where Linux Node Doctor runs:

```sh
cd node-doctor/grafana/stack
cp .env.example .env
nano .env                  # set GRAFANA_ADMIN_PASSWORD
docker compose up -d
```

Then open `http://<that machine's IP>:3000` and sign in as `admin`. Linux Node Doctor then shows a **Grafana**
button (key `g`) at the bottom of the page by itself: once a minute it checks whether Grafana
answers on port 3000 of the Node address, so there is nothing to type. For Grafana somewhere else,
put its address in **Settings › Grafana link**. In the Pi Desktop window, which can't open a
browser, the button copies the link so you can paste it into your browser. Prometheus listens on
127.0.0.1 only and keeps 30 days (`RETENTION`). Set `GRAFANA_BIND=127.0.0.1` to keep Grafana on
that machine only. Memory: Prometheus about 40 MB, Grafana about 450 MB (capped at 640 MB), so
check free memory first on a node that is already tight. `docker compose down` stops both;
`docker compose down -v` also deletes their data.

It shows: health, score, ledgers behind, 24 h uptime, peers, quorum and clock at the top; ledger
lag, a timeline of every check and the score over time; peers, quorum validators and quorum lag;
ledger apply time, container CPU and memory, disk use, restarts, history publish failures, a
scheduled protocol upgrade and how long ago Node Doctor last checked. The **Node** menu picks one or
more nodes when Prometheus scrapes several. Tested with Grafana 13.4 and Prometheus 3.

![Grafana dashboard with demo data](docs/grafana.png)

The picture uses made-up data (one incident around 04:00), not a real node. If Prometheus runs on
another machine, Node Doctor must listen on an address it can reach (`BIND`), and anyone who can
reach that port can read the page and the metrics: keep it on a private network.

### Network view

Press **Network** (key `n`) for what your own node sees on the network right now: operations per
ledger for the last five minutes, the ledger interval, transactions per second, how full ledgers
are, and fees. Below it, **consensus**: how many of the validators your node listens to agree,
how far your node is behind them, the size of the wider quorum, the protocol your node supports
against the one the network runs, and whether history checkpoints publish without failures. The
activity half works everywhere; the consensus half needs the Linux helper (or the agent).

The checks list has a **Consensus** row from the same data. It warns when a validator is missing
or delayed and fails when too few agree to close ledgers. The **Node container** row also fails
when the database, core or Horizon inside the container has stopped, and **Node API** fails when
the network has moved to a protocol your node does not support yet.

The Terminal window shows **peer details**: how many peers are connected in each direction, which
node versions they run, connection age and typical delay. The helper reads
them inside the node's own container, so the node's admin port (11626) stays closed. No peer
addresses are shown or stored.

## Logo

The logo is variant 6 (coral on navy) of the "Nexus by Winteric" family, with the letters LND (Linux Node Doctor). Files: `nodedoctor/static/logo.svg` (full), `nodedoctor/static/icon.svg` (small sizes and favicon), PNGs in `docs/brand/`. It uses no Pi logo or Pi colours.

## Supported Linux

The native install needs **systemd**, **Python 3.8 or newer** as `python3` (installed for you with
apt, dnf, yum, pacman or zypper if Python is missing) and the Pi Node in **Docker** (from the distro,
Docker's own repo or the Ubuntu snap). Firewall facts and `--allow-from` understand ufw and firewalld.

| Status | Systems |
| --- | --- |
| **Tested on every change** (install, dashboard answers, reinstall, uninstall) | Debian 12 and 13, Ubuntu 22.04 and 24.04, Rocky Linux 9, Fedora (latest), Arch Linux, openSUSE Tumbleweed on x86-64 (amd64); Debian 12 and Ubuntu 24.04 on ARM64 |
| **Should work, not in the automatic test** | Raspberry Pi OS 64-bit (based on Debian 12/13), AlmaLinux 9 and RHEL 9 (same base as Rocky 9), Linux Mint and Pop!_OS (based on Ubuntu 22.04/24.04), Ubuntu 26.04 |
| **Not supported by the native install** | Debian 11 and Ubuntu 20.04 (past end of life; failed in our test). RHEL/Rocky/Alma 8 and openSUSE Leap 15 (their `python3` is 3.6; the installer stops with a clear message). Systems without systemd, such as Alpine and Unraid: use the Docker image there |

The unit tests run on Python 3.8 and 3.13. The dashboard shows the machine's own OS and kernel in
the system panel (for example "Debian 13 · kernel 6.12..."). If the install fails on your system,
run `sudo node-doctor report` and send it with the install problem form ([Feedback](#feedback)).

## What it checks

| Check | Source | Notes |
| --- | --- | --- |
| Sync | Node ledger vs public Pi mainnet ledger | OK at 10 ledgers behind or fewer, fail above 60 |
| Peer port | TCP connect to 31402 | Closed means the node cannot reach other nodes |
| Node API | Horizon root on 31401 | Most accurate ledger |
| History archive | `/.well-known/stellar-history.json` on 31403 | Still publishing? Warns when the last checkpoint is 3 or more checkpoints (192 ledgers) behind the node's own ledger. Also the fallback ledger when Horizon is off |
| Ports | TCP connect to 31400-31409 | Shows which answer |
| Node container | Docker, via the helper | Stopped, unhealthy, killed for memory, restarts, error lines |
| Disk space | Root and the node's data volume | Warn at 85%, fail at 95% |
| Clock sync | `timedatectl` | A drifting clock stops consensus |
| Peer connections | `pi-node status` (authenticated peers), else open TCP connections | Open connections include peers still connecting, so they run higher |
| Consensus | The node's own view of its validators, via the helper | Warns when some are missing or slow, fails when too few agree to close ledgers |
| Pi mainnet | Public Pi API | The reference ledger. Unknown (not a failure) when it cannot be reached |

**Health level.** Sync, Peer port, Node container and Disk space decide it: one of them failing
means **problem**, one of them warning means **needs a look**. A warning from any other check
(Consensus, Peer connections, Clock sync) also means **needs a look**. Node API, History archive
and Pi mainnet are optional: a warning there is listed but the node still counts as healthy;
a failure there (the node cannot follow the network's protocol) means **needs a look**.

**The page, top to bottom:** health score and 24 h strip, the check list and the system panel
(OS and kernel on top, then load, memory, swap, disks, clock, uptime); the 24 h sync-lag chart and recent
events; then ledger (status green "in sync" or red "NOT in sync"; "behind" green at 0, orange from 1), container, ports and the doctor. The green dot next to "live" breathes while
the page is receiving fresh results.

**Check every 3 seconds** (Settings › Check every) watches your node continuously. To stay polite,
the public Pi API is still asked at most every 10 s, and history keeps one sample per 15 s plus
every change of health. A 3 s interval costs some CPU on the node; 30 s or 1 minute is enough for
most people.

## Security model

- Read-only. Nothing in Node Doctor starts, stops or changes the node, the container or the firewall.
- It never asks for, reads or stores a seed phrase, passphrase or wallet key, and never reads the
  node's data folder.
- The one thing it can change is itself: **Update now** installs a newer official release of Node
  Doctor. The agent token can ask a node for that same update, and mark or unmark a period of
  Node Doctor's own history as a false alarm (0.9.4); nothing else, and nothing on the Pi node.
- Check now and Ask doctor, like saving settings, are accepted only from the dashboard page itself.
- The AI doctor (optional) receives only the check results. The API key stays in your settings.
- Standard library only: no third-party Python packages.
- See [SECURITY.md](SECURITY.md) to report a problem.

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `NODE_HOST` | `127.0.0.1` native, `host.docker.internal` in Docker | Where the node's ports answer |
| `BIND`, `PORT` | `127.0.0.1`, `18431` native | Dashboard listen address |
| `CHECK_INTERVAL` | `60` | Seconds between checks: 3, 30, 60 or 300 in Settings. At 3 s the public Pi API is still asked at most every 10 s and history keeps one sample per 15 s (plus every change of health) |
| `CONTAINER_NAME` | auto | Node container if auto-detect (image contains `pi-node`) is wrong |
| `AGENT_BIND`, `AGENT_PORT`, `AGENT_TOKEN` | off | Agent endpoint on the Linux node |
| `AGENT_URL`, `REMOTE_AGENT_TOKEN` | off | Read facts from an agent (Pi Desktop side) |
| `PORT_SCAN` | `on` | Probe ports 31400-31409 |
| `AI_MODE` | `rules` | `rules` or `openai` |
| `AI_BASE_URL`, `AI_MODEL`, `AI_API_KEY` | empty | Any OpenAI-compatible endpoint |
| `ALERT_WEBHOOK_URL` | empty | https ntfy topic, Telegram bot sendMessage link with `chat_id`, Discord or Slack webhook for down/recovered alerts |
| `WEEKLY_SUMMARY` | `off` | `on` sends a 7-day summary to the alert link on Monday from 09:00 |
| `FONT` | `hermes` | `hermes`, `system`, `system-mono`, `jetbrains`, `cascadia`, `plex` or `source` |
| `UI_LANGUAGE` | `en` | `en` or `vi` (Tiếng Việt) |
| `GRAFANA_URL` | empty | http(s) address of your Grafana. Empty: the Grafana button appears when Grafana answers on port 3000 of the Node address |
| `PUBLIC_HORIZON_URL` | `https://api.mainnet.minepi.com` | Public reference ledger |
| `CORE_PEERS` | on | Linux helper: peer, consensus and service details read inside the node container (set `off` to disable) |
| `NODE_NAME` | empty | Name shown in the top bar, in alerts and on the Nodes page (up to 40 characters) |
| `EXPECT_INBOUND` | `on` | `off` when your connection cannot accept incoming peers (no port forwarding, CGNAT): stops that warning |
| `DISK_WARN` | `85` | Disk use in percent at which Disk space warns (50 to 98); it fails at 95 |
| `CHECK_TIMEOUT` | `4` | Seconds to wait for each answer from the node |
| `SSH_TARGET` | empty | `user@address` or an ssh alias for the command shown in Terminal |
| `THEME` | `default` | `default`, `dracula`, `gruvbox`, `nord`, `green` or `paper` |
| `UPDATE_CHECK` | on | `off` stops the 6-hourly look for a newer version |
| `AUTO_UPDATE` | `off` | Native install: `on` installs new releases daily without asking |
| `HOST_STATS` | `on` native, `off` in Docker | Load, memory, swap and uptime of the machine |
| `PINODE_STATUS` | on | Linux helper: `off` skips reading `pi-node status` |
| `NODE_HORIZON_URL`, `NODE_HISTORY_URL`, `NODE_PEER_HOST`, `NODE_PEER_PORT` | from `NODE_HOST` | Only if the node's ports are not the standard 31401 to 31403 |
| `DATA_DIR` | `/var/lib/node-doctor/data` native | Where history and saved settings live |

Settings saved on the page apply at once; no restart is needed. Values in the env file are the
starting point and are overridden by what you save on the page.

## Develop

```sh
python3 -m unittest discover -s tests
DEMO=on DATA_DIR=/tmp/nd BIND=127.0.0.1 PORT=18431 python3 -m nodedoctor.server   # synthetic data
```

The UI is plain HTML, CSS and JavaScript in `nodedoctor/static/` and fits a 1280x800 screen
without scrolling. Keys: `r` check now, `d` ask the doctor, `h` history, `m` nodes, `n` network,
`t` terminal, `s` settings, `f` feedback, `g` Grafana (when found). See [CONTRIBUTING.md](CONTRIBUTING.md).

The Docker image `ghcr.io/nexus-pve/node-doctor` (amd64 and arm64) is built by CI on a manual run
with a version number.

## Troubleshooting

- **"Can't reach your node at X"**: wrong Node address or the node is stopped.
- **Container shows "No Pi Node container found"**: set `CONTAINER_NAME` in the env file.
- **"Helper data is N min old"**: `systemctl status node-doctor-collect.timer` and
  `journalctl -u node-doctor-collect`.
- **Pi Desktop on macOS says "Docker isn't running"** while Docker works in Terminal: in Docker
  Desktop, Settings > Advanced, choose "System" for the CLI tools and allow the default Docker
  socket, then restart Pi Desktop.

## License

MIT. See [LICENSE](LICENSE). Privacy: [PRIVACY.md](PRIVACY.md).
