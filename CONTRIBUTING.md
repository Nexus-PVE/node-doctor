# Contributing

Thanks for helping Pi Node operators.

- **Keep it read-only.** No feature may start, stop or change the node, its container or the
  firewall, or read the node's data folder.
- **Standard library only.** No third-party Python packages; no external fonts, scripts or CDNs in
  the UI.
- **One page.** The dashboard must fit 1280x800 with no page scroll. Check with demo data:
  `DEMO=on DATA_DIR=/tmp/nd BIND=127.0.0.1 PORT=18431 python3 -m nodedoctor.server`.
- **Tests.** `python3 -m unittest discover -s tests` must pass; add tests for new checks.
- **Plain words.** Check details and doctor steps are for non-experts. Commands in steps must be
  safe to copy (nothing that deletes data).
- **Trademarks.** Do not add Pi Network logos or brand colours, or "Pi" in the app name.

Open an issue before a large change so we can agree on the approach.
