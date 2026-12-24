# Practice levels: instructions and environment

Decided by Tim, 2026-12-24 (thread "Design environment levels for Practice labs",
design doc https://claude.ai/artifact/Rk3mMg7FkgXTiBf8325RSF). This is the second
Dreyfus axis for **Practice labs**. It replaces `transform_engine.md` for them; that
engine belongs to the frozen Experience pages.

| Level | Instructions | Environment (labs that opt in) |
|---|---|---|
| 1 Novice | goal, tool, command, what to expect | one target, normal port |
| 3 Competent | goal; the hint gives the tool line, then the nudge | the service moves to a random port, the normal port is closed |
| 5 Expert | the objective only | moved port, a firewall that drops everything else (ping stays), up to 3 other machines, target address not shown |

Levels 2 and 4 can't be started any more. Runs played at them keep their level and
name, and nothing was converted.

## A lab opts in

```json
"environment": {"machine": "target", "port": 22, "neighbors": ["web", "mail", "printer"]}
```

- `port`: the service's normal TCP port, or the name of a `run-facts` fact that holds it.
- `neighbors`: `web`, `mail`, `ftp`, `printer`; optional. Leave out any kind that could be mistaken for the target.
- The port question uses `"fact": "port"` at every level. The loader refuses the normal port as a fixed answer.
- The objective, intro and questions may not show the target's address.

No entry: only the instructions change. That suits labs whose work starts after login.

## How it is built

Everything runs **inside the target VM**, through the guest agent, so a lab still costs
4 GB and two VMs. With one target, a filtering firewall VM in the middle would look the
same from Kali.

| Part | Where |
|---|---|
| Checking the entry, picking the port and addresses, the words people see | `app/services/practice/environment.py` (pure) |
| nftables rules, neighbors, checks inside the target | `runtime/practice_environment.py` |
| The choice made for one run | `practice_runs.plan["environment"]` (server only) |
| The port to find | `practice_runs.facts["port"]` |

- **Moved port:** nftables redirects it to the real one, so no service is reconfigured. TCP only.
- **Neighbors:** network namespaces on macvlan cards, each with its own MAC and address.
- The moved port is always one of nmap's default 1,000. A full 65,535-port scan through the firewall takes over 4 minutes.
- Templates need nftables, iproute2, python3 and systemd; `practice-target` and its clones have them.

`scripts/practice_environment_e2e.py` builds it for real on Linux namespaces and scans it with nmap (root, no Proxmox needed).

## Limits

- A student who gets into the target can see the service on its normal port.
- FTP file transfers and listings open extra ports, so they fail behind the Expert firewall. Logins and banners work.
- Some IDS rules only watch ports 22 and 80, so alert counts can't be compared between levels.

## Later

A lab with a real layer 3 firewall VM between two networks, for labs where the firewall is the lesson.
