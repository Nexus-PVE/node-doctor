# Publishing the SoloHost app (maintainers)

The Pi Desktop app is the same code as the Linux install, packaged as a container image.

## Release steps

1. Merge the change to `main` with CI green.
2. Publish the image: GitHub > Actions > CI > Run workflow, branch `main`, version `X.Y.Z`.
   This pushes `ghcr.io/nexus-pve/node-doctor:X.Y.Z` (amd64 + arm64). The package must be public.
3. Set `image:` in `solohost/docker-compose.yml` to that version (commit it).
4. In Pi Desktop > SoloHost > Manage app > Package: paste `solohost/docker-compose.yml` and
   `solohost/config_options.yml`, then **Validate package** (must say VALID).
5. Preview, then submit. Installed copies keep their own package: users reinstall to update.

## Listing text

- **Display name:** Linux Node Doctor
- **App id:** `node-doctor`
- **Category:** Utility
- **Icon:** `docs/brand/logo-512.png` (512 px, variant 6 of the Nexus by Winteric family, letters LND). No Pi logo, no Pi colours, no "Pi" in the name.
- **Short description:** Health dashboard for a Pi Node running on Linux. Read-only.
- **Description:**
  > Checks your Pi Node every minute and explains problems in plain words: sync against mainnet,
  > peer port and connections, Horizon, history archive. Pair it with the free Linux agent on your
  > node to also see the node's container, disk, memory and clock from Pi Desktop. Read-only: it
  > never asks for your seed phrase, passphrase or wallet keys, and sends nothing anywhere unless
  > you set up alerts or an AI model. Open source. Not affiliated with the Pi Core Team.
- **Privacy policy:** link to `PRIVACY.md` on GitHub.
- **Install guide:** link to `docs/INSTALL.md` on GitHub.
- **Screenshot:** `docs/screenshot.png` (demo data, 1280x800).

## Permissions SoloHost shows, and why

| Permission | Why |
| --- | --- |
| CPU and memory | Runs a small Python web server |
| One TCP port on 127.0.0.1 | The dashboard, local to the PC only |
| Container storage | Keeps 24 h of check history and settings |
| Outbound network | Reaches the node, the Pi mainnet API and, if set, the agent, alert link or AI model |
