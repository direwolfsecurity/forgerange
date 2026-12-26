# app/services/lockdown/target.py
#
# What a locked-down team Proxmox server looks like (names from the lockdown spec).
# One place for the names, so the check and the later "apply" step can't drift.

from __future__ import annotations

GROUP = "students"
POOL = "team"
RANGE_POOL = "range"           # staff's own VMs: students can't see them, and lockdown leaves them alone
INSTRUCTOR = "instructor@pve"
SIGNIN_REALM = "forgerange"     # students are name@forgerange when the server has one login turned on
# With one login, Proxmox makes a student's account at their first sign-in and
# puts it in the group ForgeRange names. It adds "-forgerange" to that name.
SIGNIN_GROUP = f"{GROUP}-{SIGNIN_REALM}"
# Staff who use "Open as instructor" are in this one: every VM, no server settings.
STAFF_GROUP = "instructors"
STAFF_SIGNIN_GROUP = f"{STAFF_GROUP}-{SIGNIN_REALM}"
# Overwrite: the groups are set again at every sign-in, so someone who stops
# being a teacher doesn't keep a teacher's rights.
SELF_MADE_ACCOUNTS = {"autocreate": 1, "groups-claim": "groups", "groups-overwrite": 1}
SELF_MADE_SINCE = (8, 4)        # the first Proxmox VE that takes groups from a sign-in
STORAGE = "rangedata"          # VM and container disks, on servers with their own data disks
# Small servers with one disk use the installer's own storage instead (LVM or ZFS).
SMALL_SERVER_STORAGES = ("local-lvm", "local-zfs")
ISO_STORAGE = "local"          # installer ISOs and container templates

MGMT_BRIDGE = "vmbr0"          # the management network: never for students
TEAM_BRIDGE = "vmbr1"          # VLAN-aware, cabled to the team's firewall
VLANS = {10: "inside", 50: "DMZ", 100: "outside the firewall"}

SDN_ROOT = "/sdn/zones/localnetwork"

VM_ROLE = "StudentVMAdmin"
ISO_ROLE = "StudentISOReader"

# role -> its privileges
ROLES: dict[str, frozenset[str]] = {
    VM_ROLE: frozenset({
        "VM.Allocate", "VM.Audit", "VM.Clone", "VM.Config.CDROM", "VM.Config.CPU", "VM.Config.Disk",
        "VM.Config.HWType", "VM.Config.Memory", "VM.Config.Network", "VM.Config.Options", "VM.Console",
        "VM.PowerMgmt", "VM.Snapshot", "VM.GuestAgent.Audit", "Datastore.AllocateSpace", "Datastore.Audit",
        "Pool.Audit",
    }),
    ISO_ROLE: frozenset({"Datastore.Audit"}),
}

# Taken out of VM_ROLE while an event runs: it also lets students roll back.
EVENT_REMOVES = frozenset({"VM.Snapshot"})


def takes_self_made(version: str) -> bool:
    """Can this Proxmox ("8.4.1") make student accounts at first sign-in?"""
    parts = [int(p) if p.isdigit() else 0 for p in version.split("-")[0].split(".")[:2]]
    return tuple(parts) >= SELF_MADE_SINCE


def disk_storage(names) -> str | None:
    """Where students' disks go on a server that has these storages."""
    return next((s for s in (STORAGE, *SMALL_SERVER_STORAGES) if s in names), None)


def grants(storage: str = STORAGE) -> dict[str, str]:
    """What the students group is given: path -> role."""
    return {
        f"/pool/{POOL}": VM_ROLE,
        f"/storage/{storage}": VM_ROLE,
        f"/storage/{ISO_STORAGE}": ISO_ROLE,
        f"{SDN_ROOT}/{TEAM_BRIDGE}": "PVESDNUser",
    }


# On servers with no students (practice, grey, red): the same reach for staff.
STAFF_SERVER_GRANTS = {
    "/": "PVEAuditor",
    "/vms": "PVEVMAdmin",
    "/storage": "PVEDatastoreUser",
    SDN_ROOT: "PVESDNUser",
}


def staff_grants(storage: str = STORAGE, backups: str = "") -> dict[str, str]:
    """What the instructors group is given: path -> role. Roles that come with
    Proxmox. They reach every VM and container, and only read the rest: none of
    them can change accounts, permissions, storage or the server's network.
    backups: the storage with the nightly backups, so they can restore from it."""
    return {
        **({f"/storage/{backups}": "PVEDatastoreUser"} if backups else {}),
        "/": "PVEAuditor",
        "/vms": "PVEVMAdmin",
        f"/pool/{POOL}": "PVEPoolAdmin",
        f"/pool/{RANGE_POOL}": "PVEPoolAdmin",
        f"/storage/{storage}": "PVEDatastoreUser",
        f"/storage/{ISO_STORAGE}": "PVEDatastoreUser",
        SDN_ROOT: "PVESDNUser",
    }
