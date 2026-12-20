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
- Updates: the dashboard can only leave an empty request file (Update now) or save
  AUTO_UPDATE=on. A root service (`node-doctor-update.service`, started by a path unit and a daily
  timer) then installs a newer version from the project's GitHub main branch over HTTPS, the same
  as `sudo node-doctor update`. Automatic updates are off by default because they trust whoever
  controls the repository with root on your node. The request file is deleted, never read or
  followed; status is written to a root-owned folder.
- Updates in the container copy (Pi Desktop / Docker, 0.3.3+): only when you press Update now,
  the app downloads the project's GitHub main branch over HTTPS, unpacks only plain files under
  `nodedoctor/` into its own data volume, accepts them only if their version is newer, and
  restarts into them. It runs as the same unprivileged user inside the same container limits;
  nothing on your computer outside the container changes. If the new code does not start, the
  image's own version runs instead. There is no automatic mode for this copy. Like any update, it
  trusts whoever controls the repository. Removing the app's data volume returns it to the image.
- Peer details (0.3.4+): the helper asks the node from inside its own container
  (`docker exec <container> curl http://127.0.0.1:11626/info` and `/peers`), so stellar-core's
  admin port never has to be opened. That port has no password and also accepts control
  commands: keep it closed to the network. Node Doctor calls only those two read-only paths,
  keeps counts, versions, connection age and delay, and drops peer addresses and node ids.
  `CORE_PEERS=off` in `/etc/node-doctor/node-doctor.env` turns it off. The old Pi Desktop option
  that asked you to open port 11626 has been removed.
- Terminal: the dashboard only shows an `ssh` command and an `ssh://` link for your own terminal.
  It has no shell, holds no SSH key and runs no commands. The SSH login setting rejects options and
  spaces, so a saved value can't smuggle `-o` flags into the command.
- Agent: separate listener with two paths, bearer token of at least 24 characters, compared in
  constant time. `GET /api/agent/facts` is read-only. `POST /api/agent/update` (0.3.3+) leaves the
  same empty request file as Update now, so the Pi Desktop app can update the node. It takes no
  version, URL or command: the root service installs only a newer release from the project's
  GitHub main branch. So the token can read facts and trigger that update, nothing else. Plain
  HTTP on the LAN: keep it firewalled to your own PC and keep the token private.
