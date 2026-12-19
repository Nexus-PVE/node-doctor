# Node Doctor privacy policy

Last updated: 19 December 2026

Node Doctor is a SoloHost app that runs entirely on your own computer, inside a sandboxed Docker
container started by Pi Desktop. It has no account, no sign-in and no server of its own.

## What it reads
- Your Pi Node's public network ports, at the address you enter: the Horizon API (31401), the peer port (31402) and the history archive (31403).
- The public Pi mainnet API (api.mainnet.minepi.com), to compare ledgers.
- Only if you turn on "Peer details": the `/info` and `/peers` pages of your node's stellar-core admin port. Peer addresses are counted and then discarded, never stored or shown.

It never asks for, reads or stores your seed phrase, passphrase, wallet keys or node files. The SoloHost sandbox does not let it read your computer's files.

## What it stores
Check results (ledger numbers, scores, check statuses) for the last 7 days, in the app's own Docker volume on your computer. Uninstalling the app deletes them.

## What it sends, and only if you choose to
- **Alerts:** if you paste an alert link (ntfy, Discord or Slack), a short message such as "Node Doctor: your Pi Node has a problem" is sent to that link.
- **AI explainer:** if you pick an AI model, the latest check results are sent to the endpoint you entered. Nothing else is sent. With a local model (Ollama, LM Studio, Docker Model Runner) nothing leaves your computer.

## What it does not do
No analytics, no tracking, no ads, no cookies, and no data sent to the developer.

## Contact
Open an issue on the project's GitHub page, or contact the publisher through Pi Desktop.
