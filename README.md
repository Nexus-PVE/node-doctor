# Node Doctor

A Pi Node health app for [SoloHost](https://github.com/pi-node/solohost) on Pi Desktop. Entry for the Pi Next hackathon (deadline 5 Jan 2027, 23:59 PT).

It checks a Pi Node every minute and explains problems in plain words, optionally with an AI model.

## What it checks

| Check | Source | Notes |
| --- | --- | --- |
| Sync | Node ledger vs public Pi mainnet ledger | OK at 10 ledgers or fewer behind, fail above 60 |
| Peer port | TCP connect to port 31402 | Closed means the node cannot reach other nodes |
| Node API | Horizon root on port 31401 | Optional in Pi Desktop; most accurate ledger |
| History archive | `/.well-known/stellar-history.json` on port 31403 | Fallback ledger (moves every 64 ledgers) |

## Security model

- SoloHost runs the app in a sealed container: no host folders, devices, Docker socket or host network.
  The app cannot read the node's files, including its identity seed.
- It never asks for a seed phrase, passphrase or wallet key. All checks are read-only network calls.
- The optional AI doctor receives only the check results. The API key stays in the local `.env`.
- Standard library only: no third-party Python packages.

## Run locally

```sh
python3 -m unittest discover -s tests
NODE_HOST=192.168.1.99 DATA_DIR=./data python3 -m nodedoctor.server   # then open http://localhost:8080
```

## Publish

1. Tag a release (`git tag v0.1.0 && git push origin v0.1.0`). CI tests, then pushes
   `ghcr.io/nexus-pve/node-doctor:0.1.0` for amd64 and arm64.
2. Make the package public in GitHub (Packages > node-doctor > Package settings > Change visibility).
3. Validate `solohost/` with the SoloHost validator, then paste both files into SoloHost in Pi Desktop.

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `NODE_HOST` | `host.docker.internal` | Where the node's ports can be reached. Works for a node on the same computer on Windows, macOS and Linux (on Linux without `host.docker.internal`, the app falls back to the Docker bridge gateway). For a node on another computer, use its LAN IP. |
| `CHECK_INTERVAL` | `60` | Seconds between checks (minimum 15) |
| `AI_MODE` | `rules` | `rules` or `openai` |
| `AI_BASE_URL`, `AI_MODEL`, `AI_API_KEY` | empty | Any OpenAI-compatible endpoint |
| `ALERT_WEBHOOK_URL` | empty | https ntfy, Discord or Slack webhook for down/recovered alerts |
| `PUBLIC_HORIZON_URL` | `https://api.mainnet.minepi.com` | Public reference ledger |

## Platforms and troubleshooting

Pi Node runs on Windows, macOS and Linux, and so does Node Doctor (image built for amd64 and arm64).

- **"Can't reach your node at X"**: the Node address is wrong or the node is stopped. Fix the address in the app's Config and restart it.
- **Pi Desktop says "Docker isn't running" on macOS while Docker works in Terminal**: Docker Desktop was installed per user. In Docker Desktop, Settings > Advanced, choose "System" for the CLI tools and turn on "Allow the default Docker socket to be used", then restart Pi Desktop.
- **Peer counts**: incoming and outgoing connection counts are only on stellar-core's admin port (11626), which the Pi Node keeps internal because it also accepts control commands. Node Doctor does not ask you to open it.
