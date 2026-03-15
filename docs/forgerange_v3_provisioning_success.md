# ForgeRange V3 Provisioning Success — 2026-03-15

## Summary

ForgeRange V3 successfully completed an end-to-end provisioning run for the canonical single-participant / single-target / single-sensor path on Proxmox node `pve18`.

This run proved that ForgeRange can:

- allocate a session
- clone and configure participant, target, and Zeek sensor VMs
- start all VMs
- discover the Zeek management IP via qemu-guest-agent
- apply host-side traffic mirroring on the Proxmox node
- configure Zeek over SSH
- start Zeek successfully
- return a clean provisioning result

This is the first working V3 provisioning loop with real infrastructure and real sensor observation.

---

## Successful Provisioning Result

- **Session ID:** `2dab744c-9a3b-4691-94cc-720f93af6c65`
- **Experience ID:** `4400c6d6-f33c-470e-a1c1-97976f8dcb81`
- **Participant ID:** `a0d50a52-3c97-4efd-9741-d15e04cf75f9`
- **Node Hostname:** `pve18`
- **Bridge:** `vmbr1_p01`

### Provisioned VMs

#### Participant
- **Template:** `kali-base-v3`
- **Name:** `fr-4400c6d6-participant-01`
- **VMID:** `104`
- **IP:** `10.13.13.10`

#### Target
- **Template:** `ubuntu-ssh`
- **Name:** `fr-4400c6d6-target-01`
- **VMID:** `106`
- **IP:** `10.13.13.50`

#### Sensor
- **Template:** `zeek-bridge-ens19`
- **Name:** `fr-4400c6d6-participant-01-sensor`
- **VMID:** `108`
- **Management IP:** dynamically discovered on `ens18`
- **Observation NIC:** `ens19`

---

## What Had To Be Fixed

### 1. Proxmox guest-agent IP parsing bug
**Problem:** provisioning timed out waiting for Zeek management IP even though the VM had an IP on `ens18`.

**Cause:** `get_guest_network_interfaces()` converted a dict response into `list(data)`, which produced string keys rather than interface dicts.

**Fix:** unwrap Proxmox API response correctly and return interface dicts, not dict keys.

---

### 2. Reset script was incomplete
**Problem:** repeated test runs failed with `UNIQUE(participant_id)` because old `experience_sessions` rows were still present.

**Cause:** reset script only cleared bridge allocations and did not delete session rows.

**Fix:** update reset script to:
- identify sessions for experience `4400c6d6-f33c-470e-a1c1-97976f8dcb81`
- clear `network_bridges.allocated_session_id`
- delete matching `experience_sessions`

---

### 3. UUID array casting bug in reset SQL
**Problem:** Postgres error:
`operator does not exist: uuid = text`

**Cause:** Python list passed into `ANY(%s)` was treated as `text[]`.

**Fix:** use explicit cast:
`ANY(%s::uuid[])`

---

### 4. Missing `sshpass` on ForgeRange host
**Problem:** Zeek SSH wait step failed with:
`No such file or directory: 'sshpass'`

**Fix:** install `sshpass` on `fr`.

---

### 5. Traffic mirror commands were running on the wrong machine
**Problem:** provisioning failed with:
`Cannot find device "tap104i0"`

**Cause:** `traffic_mirror.py` ran `tc` locally on `fr`, but tap devices exist on Proxmox node `pve18`.

**Fix:** refactor `TrafficMirrorManager` to execute remote commands over SSH to `root@pve18`.

---

### 6. Traffic mirror manager required remote execution refactor
**Changes made:**
- add `proxmox_host` to `TrafficMirrorManager`
- execute `ip` / `tc` commands via SSH
- remove reliance on local host having Proxmox tap devices
- improve error messages
- avoid `shell=True`

---

### 7. SSH key-based auth from `fr` to `pve18`
**Problem:** remote `tc` execution required non-interactive access.

**Fix:** configure passwordless SSH from `fr` to `root@pve18`.

Confirmed working with:

```bash
ssh root@pve18 hostname
ssh root@pve18 tc qdisc show dev tap104i0
8. Zeek log-path verification was too strict / wrong target

Problem: provisioning failed because /opt/zeek/logs/current/conn.log did not exist yet.

Cause: conn.log is traffic-dependent and is not guaranteed immediately after Zeek startup.

Fix: provisioning validation should check a startup-time log, not a traffic-time log.

Working validation target:

/opt/zeek/logs/current/loaded_scripts.log

Important distinction:

loaded_scripts.log = Zeek operational

conn.log = traffic observed

9. Zeek-owned paths required sudo -n

Problem: non-root checks against /opt/zeek/logs/... failed or were unreliable.

Fix: update Zeek helper methods to use sudo -n for:

log existence checks

tailing logs

tcpdump sampling

Known Good Runtime Topology
Proxmox tap layout

Participant: tap104i0

Target: tap106i0

Zeek mgmt: tap108i0

Zeek capture: tap108i1

Mirror direction

tap104i0 → tap108i1

tap106i0 → tap108i1

Bridge

vmbr1_p01

Files Touched

Likely modified during this debugging cycle:

runtime/proxmox_client.py

runtime/reset_experience_lab.py

runtime/traffic_mirror.py

runtime/session_provisioner.py

runtime/zeek_provisioner.py

Operational Notes
Reset before test

Use the reset script before repeated provisioning runs.

Clean mirror state

If needed on pve18:

tc qdisc del dev tap104i0 ingress 2>/dev/null
tc qdisc del dev tap106i0 ingress 2>/dev/null
Zeek logs

Zeek runtime logs are under:

/opt/zeek/logs/current

This path is a symlink to:

/opt/zeek/spool/zeek
Provisioning success criteria

Current provisioning success means:

VMs cloned and started

Zeek reachable

Zeek configured

Zeek started

startup log file present

It does not yet mean participant-target traffic has been validated in conn.log.

Immediate Next Steps
1. Validate observed traffic

From Kali participant:

ping target

run nmap -Pn -sV 10.13.13.50

Then on sensor:

confirm conn.log appears

tail conn.log

confirm participant IP and target IP are represented

2. Add post-provision evidence validation

Implement a validation step that:

generates known-good traffic

waits for conn.log

confirms Zeek observed the participant-target session

3. Preserve this state

Commit and push immediately before additional cleanup/refactor.

Conclusion

ForgeRange V3 now has a working real-world provisioning loop for:

one participant VM

one target VM

one Zeek sensor VM

one mirrored bridge

one Proxmox node

This is the first viable canonical V3 infrastructure path.