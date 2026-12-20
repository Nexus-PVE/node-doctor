# Install Linux Node Doctor

Linux Node Doctor watches a Pi Node that runs on Linux and tells you, in plain words, whether it is
healthy. It only reads. It never asks for your seed phrase, passphrase or wallet keys.

## 1. Pick your setup

| Your situation | Follow |
| --- | --- |
| The node runs on a Linux machine and you check it there (or over SSH) | [A. Linux node](#a-linux-node) |
| The node runs on a Linux machine and you want to watch it from Pi Desktop on your Windows or Mac PC | [A](#a-linux-node) with the agent, then [B. Pi Desktop](#b-pi-desktop-watching-a-linux-node) |
| The node runs in Pi Desktop on Windows or Mac | You probably don't need this app: Pi Desktop's Troubleshooting page covers that node. [C](#c-pi-desktop-only) gives network checks only. |

You only need **one copy** per node. If you tried an older Node Doctor (0.1.x), remove it first:
uninstall it in Pi Desktop, and on the node run `sudo node-doctor uninstall --purge` if that
command exists.

## A. Linux node

**You need:** a Linux machine with systemd, the Pi Node running there in Docker, and `sudo`.
Python 3.8+ is installed for you if it is missing.

Tested on every change: Debian 12/13, Ubuntu 22.04/24.04, Rocky Linux 9, Fedora, Arch Linux and
openSUSE Tumbleweed (x86-64), plus Debian 12 and Ubuntu 24.04 on ARM64. Raspberry Pi OS 64-bit,
AlmaLinux/RHEL 9 and Ubuntu-based systems should work too. **Not supported:** Debian 11,
Ubuntu 20.04, RHEL/Rocky/Alma 8, openSUSE Leap 15 (Python too old), and systems without systemd.
Full list: [Supported Linux](../README.md#supported-linux).

1. **Install.** On the node, run one of these:

   ```sh
   # check the node on the node itself
   curl -fsSL https://raw.githubusercontent.com/Nexus-PVE/node-doctor/main/get.sh | sudo sh

   # ...or also let Pi Desktop on your PC watch it (replace with your PC's LAN IP)
   curl -fsSL https://raw.githubusercontent.com/Nexus-PVE/node-doctor/main/get.sh | sudo sh -s -- --agent --allow-from 192.168.1.30
   ```

   Want to read it first? `curl -fsSL .../get.sh -o get.sh && less get.sh`. It downloads this
   repository and runs `linux/install.sh`.

   With `--agent`, the installer prints an **agent token once**. Copy it into your password
   manager; Pi Desktop needs it. Lost it? `sudo node-doctor token`. Leaked it? `sudo node-doctor token --new`.

2. **Check it runs:**

   ```sh
   node-doctor status
   ```

   You should see `dashboard: active`, `helper timer: active` and the address to open.

3. **Open the dashboard.** It listens on the node only (it has no login).
   - On the node's own desktop: open http://127.0.0.1:18431
   - From your PC (Windows PowerShell, macOS or Linux terminal), keep this running:

     ```sh
     ssh -L 18441:127.0.0.1:18431 you@NODE-IP
     ```

     then open http://localhost:18441. (18441, not 18431, so it never clashes with a Pi Desktop
     copy on your PC.)

   The top bar should say **on this node** next to the version.

4. **Tell it about your node** (optional): press **Settings** or `s`. Give it a name; if your
   internet provider does not allow incoming connections (CGNAT, no port forwarding), set
   "Incoming connections" to "Not expected" so it stops warning about that.

5. **Keep the node's IP fixed** (recommended if you use the agent): in your router, add a DHCP
   reservation for the node's IP. The installer prints the IP it found.

## B. Pi Desktop watching a Linux node

First do [A](#a-linux-node) **with `--agent`** on the node and keep the token.

1. **Allow your PC through the node's firewall** (skip if you used `--allow-from` and the node
   uses ufw or firewalld). Only port 18432, only from your PC:

   ```sh
   sudo ufw allow from 192.168.1.30 to any port 18432 proto tcp
   ```

   Your PC's IP: Windows `ipconfig` (IPv4 Address), macOS `ipconfig getifaddr en0`.

2. **Install the app in Pi Desktop.** Open Pi Desktop, find **Linux Node Doctor** in SoloHost and
   install it. Pi Desktop needs Docker. On macOS, if it says "Docker isn't running" while Docker
   works in Terminal: Docker Desktop > Settings > Advanced, choose "System" for the CLI tools and
   allow the default Docker socket, then restart Pi Desktop.

3. **Open the app and connect it.** It first says "Can't reach your node" (it is not connected
   yet). Click **Connect to your Linux node** (or **⚙ Settings** in the app's top bar; not Pi
   Desktop's Config tab) and enter:
   - **Node address:** the Linux node's IP, e.g. `192.168.1.20`.
   - **Agent token:** the token from step A1. Keep it private: paste it only here, never into a
     chat, issue or screenshot. Leaked? `sudo node-doctor token --new` on the node, then paste again.
   - **Linux node agent:** leave it empty. Node Doctor uses the Node address on port 18432.

   Save. Changes apply at once and the old "can't reach" history is cleared.

4. **Check.** The top bar should say **via agent** and show the node's host name. If it says "can't reach the agent",
   check the IP (did it change?), the firewall rule from step 1 and the token.

## C. Pi Desktop only

Install **Linux Node Doctor** in Pi Desktop (SoloHost) and leave **Node address** as
`host.docker.internal`. It runs in a sealed container, so it can check sync, ports, Horizon and the
history archive, but not the computer's disk, memory or the node's container. The top bar says
**Pi Desktop app**.

## Update

**Settings › Software update › Check for updates** asks GitHub right away. If a newer version is
published, an **Update now** button appears: press it and the Linux node installs it within a
minute; the page reloads when it is done. This works on the Linux dashboard and from the Pi
Desktop app connected to the node (node 0.3.3 or newer). Settings and the agent token are kept.

The Pi Desktop copy (0.3.3 or newer) updates itself with the same button: it downloads the new
version into its own storage and restarts, with no uninstall and no new token. It only does this
when you press the button. To stay current without thinking about it, set **Automatic
updates** to On: the node checks once a day and installs only a newer published version.

Or on the node:

```sh
sudo node-doctor update
```

Settings, history and the agent token are kept. In Pi Desktop, reinstall the app to get a new
version once it is published.

## Uninstall

```sh
sudo node-doctor uninstall           # keeps /etc/node-doctor (your settings)
sudo node-doctor uninstall --purge   # removes everything
```

In Pi Desktop, uninstall the app from its page.

## Something wrong?

| You see | Do this |
| --- | --- |
| `curl: (22) ... 404` while installing | The download address is wrong or the project is not public yet. Copy the command again from this page. |
| `this installer needs systemd` | Use the Docker image instead (Unraid, Alpine and similar; see the README). |
| "Can't reach your node at X" | The node is stopped or the Node address is wrong (Settings). |
| "No Pi Node container found" | Set the container name in Settings (for example `mainnet`). |
| "Helper data is N min old" | `systemctl status node-doctor-collect.timer` and `journalctl -u node-doctor-collect` |
| Port 18431 already in use | The installer names it. Stop that program, or set another `PORT` in `/etc/node-doctor/node-doctor.env` and `sudo systemctl restart node-doctor`. |
| You see an old-looking page | You are looking at another copy (check the top bar label and version). |

| "the dashboard does not answer" at the end of the install | Run `sudo node-doctor report` and send us its text (below). |

Still stuck? Run `sudo node-doctor report` on the node and paste its text into the
[install problem form](https://github.com/Nexus-PVE/node-doctor/issues/new?template=install-problem.yml).
The report holds versions, service states and the last log lines; it never contains your agent
token, and addresses are masked.
