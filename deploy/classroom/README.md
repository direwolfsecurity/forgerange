# ForgeRange on one classroom server

Everything ForgeRange needs on **one** Ubuntu 24.04 server: PostgreSQL, the backend, the web pages, and nginx as the
only way in (ports 80 and 443). No Docker. Analytics (the Yet Analytics LRS and Grafana) is not installed; it is an
option for later.

A development or research setup can still split these over three servers. This guide is the small version for a
classroom.

License: CC BY-SA 4.0 for this guide, AGPL-3.0 for the code. Dire Wolf Security.

## What you get

| Piece | Where | Who can reach it |
|---|---|---|
| nginx | ports 80 and 443 on every card | everyone allowed by your firewalls |
| Web pages (Next.js) | 127.0.0.1:3000, `forgerange-frontend.service` | nginx only |
| Backend (FastAPI) | 127.0.0.1:8000, `forgerange.service` | nginx only (`/api/`, `/uploads/`) |
| PostgreSQL 16 | 127.0.0.1:5432, database and role `forgerange` | this server only |

The pages and the API are **one site**, so logins work on whichever address a person uses.

## 1. The server

| What | Value |
|---|---|
| VM | Ubuntu Server 24.04 on pve5. 2 cores, 4 GB RAM (building the web pages needs it), 24 GB disk |
| 1st card (`ens18`) | Infrastructure network, **10.10.35.8**. Default route. Reaches Proxmox (10.10.35.x) and the Firepower management addresses (10.12.12.x) |
| 2nd card (`ens19`) | WHITECELL, VLAN 120 on `vmbr1`, **172.16.12.20**. Reaches greyctl (.40), the Oxidized API (.50) and the core-check targets, which only answer WHITECELL |
| Internet on the 1st card | For `apt`, `pip`, `npm` and the Node.js download |

Same layout as the Oxidized server (`range` repo, `assets/white/oxidized/`). In `/etc/netplan/50-cloud-init.yaml`:

```yaml
network:
  version: 2
  ethernets:
    ens18:                          # 1st card: infrastructure network
      addresses: [10.10.35.8/24]
      routes:
        - to: default
          via: <INFRA_GATEWAY>
      nameservers:
        addresses: [<INFRA_DNS>]
    ens19:                          # 2nd card: WHITECELL, VLAN 120
      addresses: [172.16.12.20/24]
      routes:                       # only the range goes this way
        - to: 172.16.0.0/12
          via: 172.16.12.254
        - to: 192.168.31.0/24
          via: 172.16.12.254
        - to: 192.168.32.0/24
          via: 172.16.12.254
        - to: 192.168.96.0/19       # team/seat networks 192.168.101-115
          via: 172.16.12.254
        - to: 192.168.192.0/19      # team/seat networks 192.168.201-215, TARGETS 200 and 220
          via: 172.16.12.254
```

The two `/19` routes send the team (seat) networks through the range too. ForgeRange does not need them yet, but
it will when it checks services on the teams' networks.

```bash
sudo chmod 600 /etc/netplan/50-cloud-init.yaml
sudo netplan apply
ip route get 172.16.12.40      # should say "dev ens19"
ip route get 192.168.105.1     # also "dev ens19"
```

**Never turn on IP forwarding on this server.** It must not become a path between the range and the building network.

**The firewall hole for players:** let 10.12.12.0/24 reach **10.10.35.8 on TCP 80 and 443 only**. Players then open
`https://10.10.35.8/` to see their profile and their team.

## 2. A certificate from ca.lab

On the CA server (`range` repo, `assets/grey/ca/`):

```bash
sudo bash install.sh --issue forgerange --san 10.10.35.8 --san 172.16.12.20 --san register.lab --days 365 --go
```

Copy `/root/direwolf-ca-issued/forgerange/forgerange.crt` and `forgerange.key` to the ForgeRange server (for example
into `/root/`), then delete them from the CA. Write the end date down: a hand-made certificate does not renew itself.

Copy the range root too, `/etc/step-ca/certs/root_ca.crt` on the CA, to `/root/root_ca.crt` on the ForgeRange
server. It is public (no key in it), so it can stay there.

Every browser that opens ForgeRange must trust the range root once. With `--ca-root`, ForgeRange hands it out
itself: the login page links to `http://10.10.35.8/trust/`, which has the file, its SHA-256 fingerprint and the
steps for Windows, Firefox, macOS and Linux. That page is plain HTTP on purpose, so it works before the root is
trusted. Show the class the fingerprint from `sudo bash install.sh --check` on the CA, so they can check that the
file they got is the real one.

## 3. Install

```bash
sudo apt install -y git
sudo git clone https://github.com/direwolfsecurity/forgerange.git /opt/forgerange
cd /opt/forgerange

# Dry run: shows every step, changes nothing.
sudo bash deploy/classroom/install.sh --single-org "Dire Wolf Security" \
     --cert /root/forgerange.crt --key /root/forgerange.key --ca-root /root/root_ca.crt

# Do it.
sudo bash deploy/classroom/install.sh --go --single-org "Dire Wolf Security" \
     --cert /root/forgerange.crt --key /root/forgerange.key --ca-root /root/root_ca.crt
```

It takes a few minutes (most of it is building the web pages). It:

1. installs PostgreSQL, nginx and Python from Ubuntu, and Node.js 22 into `/opt/node` (checksum checked)
2. makes the `forgerange` service user and gives it `/opt/forgerange`
3. writes `/opt/forgerange/.env` with a new database password, JWT secret and encryption key. They are made on this
   server, are readable only by `forgerange`, and are never printed. **Never copy `.env` into git or to another server.**
4. creates the database and loads the schema (`db/fresh_install.sh`), or, on an existing database, applies only new
   migrations (`db/apply.sh`)
5. creates the one organization (single-org) and records it in `.env`
6. builds the web pages and starts both services
7. sets up nginx: HTTPS on 443, and port 80 redirects to it (except `/trust/`, the range root and its install steps)

Without `--cert`/`--key` it serves plain HTTP on port 80. Logins then cross the network readable, so use that only
for a first test.

`--firewall` also turns on ufw: 80/443 open, SSH only from 10.10.35.0/24 and 172.16.12.0/24 (change with
`--ssh-from "NETS"`). Check that your own SSH comes from one of those before you use it.

### Your first login

```bash
cd /opt/forgerange
sudo -u forgerange venv/bin/python scripts/create_user.py tim
```

It asks for the password twice, at least 12 characters, and never takes it on the command line. The first login is
a `super_admin`. Add `--role instructor` for another teacher.

Optional: under **My account**, a teacher or admin can turn on a **phone code**, so logging in also asks for a code
from an authenticator app. It works without internet. For a lost phone, use a recovery code. When those are gone too:

```bash
sudo -u forgerange venv/bin/python scripts/turn_off_phone_code.py tim
```

### Players, teams and equipment

0. **Classes, New class**: a name and start and end dates (Period 3, Networking 1). You become its instructor.
   Only a class's own instructors or a super admin can change it.
1. **Users, Import roster**: a CSV with `alias,team,role,class` (aliases only, no real names; `class` names a class
   from step 0 and is optional). It shows what it will do
   first. "Make N logins" then shows each player's **setup code once**: download or write them down.
2. A player opens `https://10.10.35.8/start` (write it on the board; the login page also has a "Start here"
   link), types their alias and setup code, and must choose their own password before anything else. The code
   is forgiving about capitals and dashes, and it is filled in for them on the password form. A lost code: the key button next to the player makes a new one.
3. **Teams, a team, Choose equipment**: tick the seat firewalls the team uses. A device belongs to one team.
4. **Teams, teams.csv for rangeplay**: copy it to `/etc/direwolf-ansible/teams.csv` on the Oxidized server
   (`range` repo, `assets/white/ansible/`). Then `sudo rangeplay hosts` shows the `team_` groups.
5. Players see their team, teammates and devices under **My team**.

### Servers that register themselves (dw-register)

Team servers and red Kali boxes add themselves to the Range inventory with a
range package from mirror.lab (range repo: `assets/grey/mirrors/packages`).

**Team servers need no code.** ForgeRange picks the team from the address the
box connects from. A box inside a team firewall goes out through the firewall's
NAT, so it comes from the team's company network (192.168.105.x for team 1),
and the team's equipment on the Teams page has that seat network.

1. Give each team its equipment first (Admin > Teams > the team > Equipment):
   at least its seat firewall, so the team owns its company network.
2. On the box: `sudo apt install direwolf-register`, then `dw-register`
   (containers log in as root, so no `sudo`).
3. The box appears on Range Inventory ("Registered itself"), on the team's
   Equipment list, and in `GET /api/range/services` (team x service x address
   + the team's marker) for the service checker.

If the box's address names no team, or two teams have the same seat network,
it is refused with the address it came from. Fix the team's equipment, or make
a code on the team's page (**Register a server** > **New code**, shown once)
and run `dw-register CODE`. A code always wins over the address.

Red Kali boxes always use a code: Admin > Range > red codes, then
`sudo apt install direwolf-redcell` and `sudo dw-redcell enroll CODE`.

The box reaches ForgeRange on plain HTTP port 80 (`http://register.lab/api/enroll`):
with HTTPS on, port 80 still answers `/trust/` and `POST /api/enroll` and redirects
everything else. Point the range name `register.lab` at the address game boxes
reach (the WHITECELL address 172.16.12.20 on the classroom server). nginx passes
the real source address to ForgeRange (`X-Forwarded-For $remote_addr`, which a
box cannot fake). No token or key is left on the box; to update its record, run
`dw-register` again. Ten wrong codes from one address in ten minutes get "wait
ten minutes".

### Which code is running

The footer of every page shows `ForgeRange v<version>`, the **server** commit (the backend, from
`GET /api/version`) and the **pages** commit (the web pages, fixed when `npm run build` ran). Click a
commit to open it on GitHub. After an update both should be the newest commit on `main`. If the footer
says they differ, the backend was not restarted or the pages were not rebuilt. From a shell:
`git -C /opt/forgerange log -1 --oneline` and `curl -s http://127.0.0.1:8000/api/version`.

### Live status on Range Inventory

The **Live** column shows whether each device answers (a ping, or a connect to SSH, HTTPS, 8006 or 80 when ping
is blocked) and, for network gear, its last config backup. The server checks at most once a minute; **Check now**
checks again. Devices marked *not deployed* or *retired* are skipped. The inventory also refuses a second device on
an address another device already has.

Backups come from the Oxidized server's API (`range` repo, `assets/white/oxidized/docs/api.md`). On the Oxidized
server, make a read-only token:

```bash
sudo bash install.sh --token forgerange control  # shown once; control = it may send the device list and run rangeplay
```

Then on this server add two lines to `/opt/forgerange/.env` and restart the backend:

```bash
FORGERANGE_OXIDIZED_URL=http://172.16.12.50
FORGERANGE_OXIDIZED_TOKEN=oxi_...
```
```bash
sudo systemctl restart forgerange
```

A device's backup is found by its **Oxidized name** in the inventory. The Oxidized server only lets WHITECELL
addresses in (`API_ALLOW`), which is why this server has its second address there.

### Learn, Practice, Compete

Players see three menus: **Learn** (flash cards and other short activities in the browser), **Practice**
(hands-on labs) and **Compete** (events).

Learn's activities come from the public `learn` repo. **Content library** (under Content) checks the newest
release of every repo for you (again with **Check for updates**) and lists every pack in one list. Use **Show**
(Installed, New, Updates, Has problems, Hidden), type, repo, search and sort to find what you need, tick the packs
and **Load** (**Pick all shown** ticks every pack the filters show). To see an older release or a test branch,
pick it and **Check this release**. On the air gap, download the release zip on
another computer and use **Upload a release zip**. Packs are for every class. **Hide** takes one away from
students without losing their progress. Students can redo an activity as often as they like; **Learning
progress** (under Teams) shows each student's best and latest score and tries, for the school or one class.

**Your own packs.** You (or your AI tool) can write packs too: the learn repo's README, "Your own packs",
has the steps. Either fork the repo and set `FORGERANGE_LEARN_REPO=yourname/learn` in `/opt/forgerange/.env`
(then `sudo systemctl restart forgerange`), or zip your copy and use **Upload a release zip**. Every pack shows
who put it out, who wrote it, its version and release date, and its license; an update shows its change notes
before you load it.

**Practice labs** come from the public `labs` repo, which the Content library also checks for you. A lab shows
under Practice, never under Learn. A student picks a level (Novice to Expert) and presses **Play**: the lab is
built on a practice Proxmox server, the Kali screen opens in its own tab, and **Stop** (or the end of the 60
minutes, or 90 with **+30 min**) destroys the machines. One lab at a time per student. Writing your own: the
labs repo's `LAB-PACKS.md` (set `FORGERANGE_LABS_REPO=yourname/labs` for a fork).

**Every Proxmox server is added the same way: Admin → Proxmox → Add server.** It asks what the server is for
first, and the rest follows from that.

To add a **student team's** server (standalone, Proxmox VE 8 or 9):

1. Pick **A student team**, then type the server's address. Pick its team, or leave **No team yet**.
2. Compare the certificate with the server's own page, and type the root password. It is used for this setup
   only and never saved.
3. Read the list of changes and press **Set it up**. ForgeRange makes the team's network `vmbr1` if it is
   missing, makes its own login to read and take snapshots, turns on One login (students open the server from ForgeRange
   without a second password; needs HTTPS and `--ca-root`), and locks the server down.
4. Write down the `instructor@pve` password. It is shown once.

The server also downloads the Ubuntu Server 24.04 installer and container template, and Kali if you tick it.
ForgeRange and the server both need the internet for that; without it, setup still finishes and says so.

No VM or container is stopped or deleted. **Just add it** only puts the server in the list, and **Set up** in its
row does the rest later. Check permissions and One login are in the row's **⋯** menu.

**Nightly backups of the teams' servers.** With a Proxmox Backup Server, press **Connect** (or **Connect again**)
under **Admin → Proxmox → White** and type its root password once. From then on, setting up a team's
server, or running Lock down on it, connects it: every VM and container is backed up each night, and a server
that was off catches up when it is on again. Each server has a section of its own there and can't read or delete
the others'. Students don't see the backups. To restore one, open the server as instructor, pick the storage
`range-backups`, the backup, then **Restore**. The backup server keeps 7 daily, 4 weekly and 12 monthly backups.

**Event flags on the teams' boxes.** The flag helper is a small service on a team's Proxmox server. In a defense
event it writes the flags into the team's VMs and containers, changes them, and puts back any that were deleted,
without using the team's network. **Add server** installs it; on a server you already have, use **Install the flag
helper…** in its **⋯** menu (root's password, used once, never saved). It needs ForgeRange on HTTPS. VMs need the QEMU
guest agent, and Windows VMs still get their flags by hand. If an update of ForgeRange brings a newer helper, the row
says so: install it again.

When the helper can't write (the guest agent was stopped, or the Proxmox server is unreachable), a box that ran
`dw-register` fetches the same flags itself over HTTPS. It is also the way for boxes that aren't on Proxmox, such as
Pis: pick them from the same list. `dw-register` gives the box a key only root can read, and running it again changes
the key. ForgeRange's certificate must cover the name the boxes use (`register.lab`). Get the key before the box holds flags in
an event. After that the white cell has to press **Allow a box key** on the Defense scoring page first.

**One login for the range's own servers.** On **Admin → Proxmox**, open the **⋯** menu of each
practice, grey and red server and of the backup server, press **One login…** once, and type its root password (used once, never saved).
After that a platform admin presses **Open as instructor** and types their ForgeRange password. On a Proxmox server
they can work on every VM and container; on the backup server they can look and download. Accounts, storage, the
network and deleting backups stay with root.

To add a practice server (a freshly installed, standalone Proxmox VE 8 or 9):

1. Once: **Admin → Proxmox → White → Connect**: its address, check the certificate, then its root
   password, used once and never saved. This is how the lab templates get from one practice
   server to the next, instead of being rebuilt on each.
2. **Add server → Practice labs**: the server's IP, check its certificate against the server's own page (the
   node → System → Certificates), then the root password. The password is used for that setup only and never
   saved. ForgeRange makes the `practice` pool, the private bridges vmbr1001-vmbr1020, its own user and role,
   and an API token it keeps itself (nobody copies it). Then the templates: a server that has them backs them
   up to the backup server; a server that does not gets them restored from there. It ends up in the node list
   as a practice server.
3. The very first server still needs its templates built: run the range repo's
   `assets/white/practice-proxmox/build-templates.sh --go` on it (about 30 minutes), then run **Run setup
   again** on it so they are backed up. Every server after that only needs step 2.

**Lab templates on every server.** A lab starts only on a server that holds all its templates (the base
`practice-kali` and `practice-target`, plus a lab's own target such as `apache-path-traversal`). Build a lab's
own template ONCE, on any practice server (`packs/lab/<id>/target/build.sh --go` from the labs repo). The lab
worker then backs it up to the backup server and restores it on every other practice server, every 15 minutes;
**Admin → Proxmox → Practice → Copy to every server now** does it at once and shows where each template
is. Each template keeps one VM number on every server: 9001 and 9002 for the base templates, 9100-9999 for lab
templates (a template built with another number, like 100, is moved to a free one in that range, but only
while no lab runs on that server). This needs each practice server to have been set up
(or Run setup again) with this version, which lets its token back up and restore templates.

To replace a template you rebuilt (a fixed lab), remove the old template from the other practice servers and
its old backup from the backup server's datastore, then Copy now: the new one is backed up and copied again.

Labs at once (default 7) is about RAM: a lab is a 3 GB Kali plus a 1 GB target. Labs booting at once (default
2) is about the disk: on a hard disk, more than two first boots at once is slow for everyone. Change them with
the node's Edit button. **Run setup again** on a server is safe: it adds only what is
missing and gives ForgeRange a fresh token. (The range repo's `setup.sh` still works for a server you would
rather set up by hand.)

The worker that builds and removes labs is `forgerange-practice` (`sudo systemctl status forgerange-practice`,
log: `journalctl -u forgerange-practice`). Run only one. If it restarts while a lab is starting, that lab is
removed and the student presses Play again. Lab VMs are numbered 100000 + bridge × 10 (vmbr1001 → 110010,
110011, ...) and named `pr-<bridge>-<machine>`; the worker removes any it finds that no lab owns.

### MITRE frameworks

**Frameworks** (under Content) loads the MITRE catalogs that learning content and labs map to: ATT&CK
(Enterprise, Mobile, ICS, with mitigations, detections and procedure examples), D3FEND, CAR, Engage, ATLAS,
CAPEC and CWE. **Check for update** (or **Check all**) fetches the newest release and shows what would change;
**Load it** applies it. Do this once after the install, then whenever you like. Nothing is ever deleted: an
item MITRE retires stays, marked.

The server needs to reach `raw.githubusercontent.com`, `d3fend.mitre.org` and `cwe.mitre.org` for this. On the
air gap, download the files on another computer (the page says which, per catalog) and use **Upload files**.

### Economy (ClassCoin)

Optional. The `classcoin` repo builds one small server per resource (ClassCoin, Electricity, Water ...). To connect
them, build with `FORGERANGE="yes"` in `economy.conf`, then load the file it writes
(`/root/classcoin-economy/forgerange.json` on the Proxmox host) under **Range > Economy servers**. From then on:

- ForgeRange owns the player list and sends it to every resource a few seconds after a login is made, renamed or
  removed. A player who is removed here stays on the resources, because they may own coins.
- Players open a resource from **Play > Economy**, signed in, with no second password.
- A player links a wallet on one resource, and ForgeRange copies the address to the others.
- **Add a Pi** gives one line to run on that Pi.

A handle on a resource has 2 to 20 letters, numbers, `_` or `-` and starts with a letter. The page names every
player whose handle does not fit. This server's WHITECELL address must be in `ADMIN_IPS` in `economy.conf`.

## Single-org or multi-org

ForgeRange is built for many organizations on one server (a hosted range, a datacenter). A classroom has one.

| | `--single-org "NAME"` | (default) multi-org |
|---|---|---|
| Organizations | One, made by the installer | As many as you create |
| `.env` | `FORGERANGE_ORG_MODE=single`, `FORGERANGE_ORG_ID=<its id>` | `FORGERANGE_ORG_MODE` unset (multi) |
| New logins | Go into the one organization | You choose the organization |

Changing the mode later is an `.env` edit plus a restart. Going from single to multi is safe; going from multi to
single is only sensible while there is one organization.

## Updating

```bash
cd /opt/forgerange
sudo -u forgerange git pull
sudo bash deploy/classroom/install.sh --go --cert /root/forgerange.crt --key /root/forgerange.key --ca-root /root/root_ca.crt
```

The installer is safe to run again: it keeps `.env` and the data, applies new migrations, rebuilds the pages and
restarts the services. (`--single-org` is remembered in `.env`; you do not have to give it again. The certificate
is remembered too: a later `install.sh --go` without `--cert`/`--key` keeps the one in `/etc/forgerange/tls/`, so HTTPS
never turns off by accident. Browsers remember HTTPS for a year and stop loading a site that drops it.)

## Check it

```bash
systemctl status forgerange forgerange-frontend nginx postgresql
curl -s http://127.0.0.1:8000/health          # {"status":"ok","db":"reachable"}
journalctl -u forgerange -n 50                 # backend log
journalctl -u forgerange-frontend -n 50        # web pages log
sudo nginx -t
```

## If something is wrong

| Symptom | Check |
|---|---|
| Browser says the connection is not private | The browser does not trust the range root yet (step 2), or you opened a name the certificate does not list. It lists only 10.10.35.8 and 172.16.12.20. |
| Login works, then every page says "unauthorized" | Over plain HTTP with `FORGERANGE_COOKIE_SECURE=true` the browser drops the cookie. Install with a certificate, or set it to `false` in `.env` and restart `forgerange`. |
| `502 Bad Gateway` | A service is down: `systemctl status forgerange forgerange-frontend`. |
| Players time out | The firewall hole (10.12.12.0/24 to 10.10.35.8 TCP 80/443), or ufw on this server. |
| Install stops at the web pages with `SELF_SIGNED_CERT_IN_CHAIN` | A web proxy on the way out inspects HTTPS. Run it as `sudo NODE_EXTRA_CA_CERTS=/path/proxy-ca.pem PIP_CERT=/path/proxy-ca.pem bash deploy/classroom/install.sh ...` (proxy settings such as `https_proxy=` go the same way). The file must be readable by the `forgerange` user. |
