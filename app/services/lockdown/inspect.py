# app/services/lockdown/inspect.py
#
# "Check permissions" for a team's Proxmox server: read who can log in, what
# they may do, and where the VMs are connected, then compare that with what
# lockdown expects (target.py).
#
# READ ONLY. The api object has one method, get(path, **params), so nothing
# here can change a server. Two logins provide it: the one ForgeRange has
# saved, or root typed once.
#
# "I can't see" is never reported as "there is none": Proxmox answers a login
# without enough rights with an empty list, not an error. So we first ask what
# our own login may read, and stop if it is not enough.

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Optional, Protocol

from app.services.lockdown import setup, target
from app.services.lockdown.backups import JOB, STORAGE as BACKUP_STORAGE, TeamBackups

ROOT = "root@pam"

# What the login needs to see everything the check reads: path -> privileges.
NEEDS: dict[str, tuple[str, ...]] = {
    "/": ("Sys.Audit",),
    "/pool": ("Pool.Audit",),
    "/access": ("Sys.Audit",),
    "/vms": ("VM.Audit",),
    "/nodes": ("Sys.Audit",),
    "/storage": ("Datastore.Audit",),
}

# With any of these on "/", an account is an administrator, not a student.
ADMIN_PRIVS = ("Permissions.Modify", "Sys.Modify")

# Account kinds that are meant to have more rights than students.
STAFF_ADMINS = ("root", "forgerange", "instructor", "admin")
STAFF = (*STAFF_ADMINS, "helper")         # helper: a teacher's account from "Open as instructor"


class ReadApi(Protocol):
    def get(self, path: str, /, **params) -> Any: ...


class CannotSee(RuntimeError):
    """The login may not read enough for an honest answer."""


@dataclass
class Finding:
    level: str        # ok | fix | look | unknown
    area: str         # server | accounts | permissions | network | guests | storage | backups
    text: str
    by_hand: bool = False     # a person has to fix it: lockdown doesn't


@dataclass
class Report:
    node: str = ""
    version: str = ""
    login: str = ""
    findings: list[Finding] = field(default_factory=list)
    accounts: list[dict] = field(default_factory=list)
    grants: list[dict] = field(default_factory=list)
    guests: list[dict] = field(default_factory=list)

    def add(self, level: str, area: str, text: str, by_hand: bool = False) -> None:
        # Lockdown never touches the host's network, disks or cluster.
        self.findings.append(Finding(level, area, text, by_hand or area in ("server", "network", "storage")))

    @property
    def locked(self) -> bool:
        """Nothing to fix and nothing we failed to read."""
        return not any(f.level in ("fix", "unknown") for f in self.findings)


# ------------------------------------------------------------------ small readers

def as_list(value) -> list[str]:
    """Proxmox gives lists as JSON lists or as "a,b", depending on the call."""
    if not value:
        return []
    if isinstance(value, str):
        return [part.strip() for part in value.replace(";", ",").split(",") if part.strip()]
    return [str(part) for part in value]


def is_on(value, default: bool = False) -> bool:
    if value is None:
        return default
    return str(value).lower() in ("1", "true", "yes")


def cards_of(config: dict) -> list[dict]:
    """The network cards in a VM or container config.

    VM:        net0 = "virtio=AA:BB:..,bridge=vmbr1,tag=10"
    container: net0 = "name=eth0,bridge=vmbr1,tag=50,ip=.."
    """
    cards = []
    for key in sorted(config):
        if not (key.startswith("net") and key[3:].isdigit()):
            continue
        parts = dict(p.split("=", 1) for p in str(config[key]).split(",") if "=" in p)
        tag = parts.get("tag", "")
        cards.append({"card": key, "bridge": parts.get("bridge", ""), "tag": int(tag) if tag.isdigit() else None})
    return cards


def agent_on(config: dict) -> bool:
    """The guest agent option: "1", "enabled=1,fstrim_cloned_disks=1", or missing (off)."""
    first = str(config.get("agent") or "0").split(",")[0]
    return is_on(first.split("=", 1)[-1])


def free_space(store: dict) -> str:
    """", 120 GB free of 500 GB", or nothing when Proxmox doesn't say."""
    total, free = store.get("total"), store.get("avail")
    if not total or free is None:
        return ""
    return f", {int(free) // 10**9} GB free of {int(total) // 10**9} GB"


def names(items: Iterable[str]) -> str:
    return ", ".join(sorted(items))


# ------------------------------------------------------------------ what our login may see

def check_login(api: ReadApi) -> None:
    """Raise CannotSee when the login can't read all the check needs."""
    missing = []
    for path, privs in NEEDS.items():
        have = (api.get("access/permissions", path=path) or {}).get(path) or {}
        missing += [f"{p} on {path}" for p in privs if p not in have]
    if missing:
        raise CannotSee("This login can't read everything the check needs (" + ", ".join(missing) + ").")


# ------------------------------------------------------------------ the check

class Inspector:
    def __init__(self, api: ReadApi, *, team_users: Iterable[str] | None = None,
                 own_logins: Iterable[str] = (), assume_one_login: bool = False,
                 backups: Optional[TeamBackups] = None):
        """team_users: ForgeRange usernames on the server's team, or None when
        the server has no team. own_logins: accounts ForgeRange itself uses.
        assume_one_login: answer as if one login was turned on just before.
        backups: the backup server, when ForgeRange can connect this server to it."""
        self.backups = backups
        self.backup_storage: dict | None = None     # what the server has now
        self.backup_job: dict | None = None
        self.assume_one_login = assume_one_login
        self.api = api
        self.team_names = None if team_users is None else set(team_users)
        self.team_users: set[str] | None = None     # as accounts here: name@pve, or name@forgerange
        self.own = {login.split("!", 1)[0] for login in own_logins}
        self.report = Report()
        self.clustered = False
        self.one_login = False
        self.self_made = False           # Proxmox can make student accounts at their first sign-in
        self.realm_ready = False         # ...and one login is set up to do it
        self.group = target.GROUP        # the group that holds this server's students
        self.users: dict[str, dict] = {}
        self.groups: set[str] = set()
        self.roles: dict[str, set[str]] = {}
        self.pools: set[str] = set()
        self.acl: list[dict] = []
        self.disk_storage = target.STORAGE

    def run(self) -> Report:
        check_login(self.api)
        steps: list[tuple[str, str, Callable[[], None]]] = [
            ("server", "the server", self._server),
            ("storage", "the storage", self._storage),       # before the permissions: they depend on it
            ("backups", "the backups", self._backups),       # and on this
            ("accounts", "the accounts", self._accounts),
            ("permissions", "the permissions", self._permissions),
            ("network", "the network bridges", self._network),
            ("guests", "the VMs and containers", self._guests),
        ]
        for area, what, step in steps:
            try:
                step()
            except Exception as err:  # noqa: BLE001 - one unreadable part must not hide the rest
                self.report.add("unknown", area, f"Could not read {what}: {str(err)[:200]}")
        return self.report

    # -- server --

    def _server(self) -> None:
        r = self.report
        r.version = str((self.api.get("version") or {}).get("version") or "")
        nodes = [str(n.get("node")) for n in self.api.get("nodes") or []]
        r.node = nodes[0] if nodes else ""
        clusters = [c for c in self.api.get("cluster/status") or [] if c.get("type") == "cluster"]
        self.clustered = bool(clusters) or len(nodes) > 1
        if self.clustered:
            r.add("fix", "server", "This server is in a Proxmox cluster. Lockdown needs a standalone server.")
        else:
            r.add("ok", "server", "Standalone, not in a cluster.")

    # -- accounts --

    def _accounts(self) -> None:
        r = self.report
        self.one_login = self.assume_one_login or any(d.get("realm") == target.SIGNIN_REALM and d.get("type") == "openid"
                             for d in self.api.get("access/domains") or [])
        realm = target.SIGNIN_REALM if self.one_login else "pve"
        if self.one_login and target.takes_self_made(r.version):
            self.self_made, self.group = True, target.SIGNIN_GROUP
            options = (target.SELF_MADE_ACCOUNTS if self.assume_one_login
                       else self.api.get(f"access/domains/{target.SIGNIN_REALM}") or {})
            self.realm_ready = (is_on(options.get("autocreate"))
                                and options.get("groups-claim") == target.SELF_MADE_ACCOUNTS["groups-claim"]
                                and is_on(options.get("groups-overwrite")))
        self.team_users = None if self.team_names is None else {f"{n}@{realm}" for n in self.team_names}
        roles = {str(x["roleid"]): set(as_list(x.get("privs"))) for x in self.api.get("access/roles") or []}
        self.roles = roles
        self.acl = list(self.api.get("access/acl") or [])
        self.groups = {str(g["groupid"]) for g in self.api.get("access/groups") or []}
        admins_on_root = {(a["type"], a["ugid"]) for a in self.acl
                          if a["path"] == "/" and roles.get(a["roleid"], set()) & set(ADMIN_PRIVS)}
        for u in self.api.get("access/users", full=1) or []:
            userid = str(u["userid"])
            in_groups = as_list(u.get("groups"))
            admin = (userid == ROOT or ("user", userid) in admins_on_root
                     or any(("group", g) in admins_on_root for g in in_groups))
            student = (userid in (self.team_users or ())
                       or bool({target.GROUP, target.SIGNIN_GROUP} & set(in_groups)))
            # Only ForgeRange puts anyone in this group, and only through its own sign-in.
            helper = (self.self_made and target.STAFF_SIGNIN_GROUP in in_groups
                      and userid.endswith(f"@{target.SIGNIN_REALM}") and userid not in (self.team_users or ()))
            kind = ("root" if userid == ROOT else "forgerange" if userid in self.own
                    else "instructor" if userid == target.INSTRUCTOR else "admin" if admin and not student
                    else "helper" if helper and not admin
                    else "team" if self.team_users and userid in self.team_users else "other")
            expires = int(u.get("expire") or 0)     # 0 = never
            enabled = is_on(u.get("enable"), default=True) and not 0 < expires < time.time()
            self.users[userid] = {
                "userid": userid, "enabled": enabled, "groups": in_groups,
                "tokens": [str(t.get("tokenid")) for t in u.get("tokens") or []], "admin": admin, "kind": kind,
            }
        order = ("root", "forgerange", "instructor", "admin", "helper", "team", "other")
        r.accounts = sorted(self.users.values(), key=lambda a: (order.index(a["kind"]), a["userid"]))

        if self.group not in self.groups:
            r.add("fix", "accounts", f"The group {self.group} is missing.")
        if self.self_made and not self.realm_ready:
            r.add("fix", "accounts", "One login isn't set up yet to make accounts and set their group at each sign-in.")
        if self.self_made and target.STAFF_SIGNIN_GROUP not in self.groups:
            r.add("fix", "accounts", f"The group {target.STAFF_SIGNIN_GROUP} is missing. Open as instructor needs it.")
        instructor = self.users.get(target.INSTRUCTOR)
        if instructor is None:
            r.add("fix", "accounts", f"The backup instructor account {target.INSTRUCTOR} is missing.")
        elif not (instructor["admin"] and instructor["enabled"]):
            r.add("fix", "accounts", f"{target.INSTRUCTOR} is not a working administrator.")

        for a in r.accounts:
            who, live = a["userid"], a["enabled"]
            if live and a["admin"] and a["kind"] in ("team", "other"):
                r.add("fix", "accounts", f"{who} is a student account with full administrator rights.")
            if a["kind"] == "admin" and live:
                r.add("look", "accounts", f"{who} has full administrator rights. Is that expected?")
            elif a["kind"] == "other" and live:
                if self.team_users is None:
                    r.add("fix", "accounts", f"{who} can log in, but this server has no team in ForgeRange.")
                elif who.rsplit("@", 1)[0] in (self.team_names or ()):
                    now = "through ForgeRange now" if self.one_login else "with a Proxmox password now"
                    r.add("fix", "accounts", f"{who} is the student's old account. Students sign in {now}.")
                else:
                    r.add("fix", "accounts", f"{who} can log in, but is not on this team in ForgeRange.")
            elif a["kind"] == "team":
                if not live:
                    r.add("fix", "accounts", f"{who} is on the team, but the account is turned off or expired.")
                elif self.group not in a["groups"]:
                    r.add("fix", "accounts", f"{who} is not in the group {self.group}.")
                elif target.STAFF_SIGNIN_GROUP in a["groups"]:
                    r.add("fix", "accounts", f"{who} is a student in the group {target.STAFF_SIGNIN_GROUP}.")
            if a["tokens"] and a["kind"] != "forgerange":
                r.add("look", "accounts", f"{who} has API tokens: {names(a['tokens'])}. "
                      "A token works without the password.")
        missing = (self.team_users or set()) - set(self.users)
        if missing and self.self_made:
            r.add("ok", "accounts", f"No account here yet, made at their first sign-in: {names(missing)}.")
        else:
            for who in sorted(missing):
                r.add("fix", "accounts", f"{who} is on the team, but has no account here.")

    # -- permissions --

    def wanted_grants(self) -> dict[str, dict[str, str]]:
        """group -> path -> role, for the groups lockdown gives rights to."""
        wanted = {self.group: target.grants(self.disk_storage)}
        if self.self_made:
            wanted[target.STAFF_SIGNIN_GROUP] = target.staff_grants(
                self.disk_storage, BACKUP_STORAGE if self.backups or self.backup_storage else "")
        return wanted

    @property
    def own_role_outdated(self) -> bool:
        """The role "Add server" made for ForgeRange has other privileges than it should."""
        return setup.ROLE in self.roles and self.roles[setup.ROLE] != set(setup.PRIVS)

    def is_staff(self, userid: str) -> bool:
        return userid in self.own or self.users.get(userid, {}).get("kind") in STAFF

    def _is_admin(self, kind: str, who: str) -> bool:
        if kind in ("user", "token"):
            return self.is_staff(who.split("!", 1)[0])
        return any(a["type"] == "group" and a["ugid"] == who and a["path"] == "/"
                   and self.roles.get(a["roleid"], set()) & set(ADMIN_PRIVS) for a in self.acl)

    def _permissions(self) -> None:
        r = self.report
        have: set[tuple[str, str, str]] = set()
        wanted = self.wanted_grants()
        for a in sorted(self.acl, key=lambda a: (a["path"], a["type"], a["ugid"], a["roleid"])):
            path, kind, who, role = str(a["path"]), str(a["type"]), str(a["ugid"]), str(a["roleid"])
            expected = False
            if kind == "group" and who in wanted:
                have.add((who, path, role))
                expected = wanted[who].get(path) == role
                if not expected:
                    r.add("fix", "permissions", f"The group {who} has {role} on {path}, which lockdown doesn't give.")
            elif self._is_admin(kind, who):
                expected = True
            else:
                r.add("fix", "permissions", f"{who} has its own permission: {role} on {path}. "
                      f"Students should only get theirs through the group {self.group}.")
            r.grants.append({"path": path, "type": kind, "who": who, "role": role,
                             "propagate": is_on(a.get("propagate"), default=True), "expected": expected})
        for group, paths in wanted.items():
            for path, role in paths.items():
                if (group, path, role) not in have:
                    r.add("fix", "permissions", f"The group {group} is missing {role} on {path}.")

        if self.own_role_outdated:
            r.add("fix", "permissions", "ForgeRange's own login can't take the snapshots an event starts with.")
        for role, privs in target.ROLES.items():
            if role not in self.roles:
                r.add("fix", "permissions", f"The role {role} is missing.")
                continue
            extra, missing = self.roles[role] - privs, privs - self.roles[role]
            if extra:
                r.add("fix", "permissions", f"The role {role} allows more than it should: {names(extra)}.")
            if missing and missing <= target.EVENT_REMOVES:
                r.add("look", "permissions", f"The role {role} has no {names(missing)}. "
                      "That is right during an event and wrong while building.")
            elif missing:
                r.add("fix", "permissions", f"The role {role} is missing: {names(missing)}.")

        self._management_bridge()

    def _management_bridge(self) -> None:
        """Ask Proxmox itself, so inherited and group permissions count too."""
        r = self.report
        base = f"{target.SDN_ROOT}/{target.MGMT_BRIDGE}"
        reach, one_vlan = [], []
        for who, a in self.users.items():
            if self.is_staff(who) or not a["enabled"]:
                continue
            # The one path covers inherited rights; the whole list covers single VLANs (vmbr0/15).
            found = dict(self.api.get("access/permissions", userid=who, path=base) or {})
            found.update(self.api.get("access/permissions", userid=who) or {})
            paths = [path for path, privs in found.items() if "SDN.Use" in (privs or {})]
            if base in paths:
                reach.append(who)
            elif any(path.startswith(base + "/") for path in paths):
                one_vlan.append(who)
        if reach:
            r.add("fix", "permissions", f"These accounts can connect a VM to {target.MGMT_BRIDGE}, "
                  f"the management side: {names(reach)}.")
        if one_vlan:
            r.add("fix", "permissions", f"These accounts can connect a VM to a VLAN on {target.MGMT_BRIDGE}, "
                  f"which skips the team's firewall: {names(one_vlan)}.")
        if not reach and not one_vlan:
            r.add("ok", "permissions", f"No student account can connect a VM to {target.MGMT_BRIDGE}.")

    # -- network --

    def _network(self) -> None:
        r = self.report
        cards = {str(i.get("iface")): i for i in self.api.get(f"nodes/{r.node}/network") or []}
        bridge = cards.get(target.TEAM_BRIDGE)
        if bridge is None:
            r.add("fix", "network", f"The bridge {target.TEAM_BRIDGE} is missing.")
            return
        problems = []
        if bridge.get("cidr") or bridge.get("address") or bridge.get("cidr6") or bridge.get("address6"):
            problems.append("it has an IP address, so VMs could reach Proxmox through it")
        if not str(bridge.get("bridge_ports") or "").strip():
            problems.append("no network port is connected to it")
        if not is_on(bridge.get("bridge_vlan_aware")):
            problems.append(f"it is not VLAN-aware (tags {', '.join(str(t) for t in target.VLANS)} are needed)")
        for p in problems:
            r.add("fix", "network", f"{target.TEAM_BRIDGE}: {p}.")
        if not problems:
            r.add("ok", "network", f"{target.TEAM_BRIDGE} is VLAN-aware, on {bridge['bridge_ports']}, with no address.")

    # -- VMs and containers --

    def _guests(self) -> None:
        r = self.report
        self.pools = {str(p.get("poolid")) for p in self.api.get("pools") or []}
        if target.POOL not in self.pools:
            r.add("fix", "guests", f"The pool {target.POOL} is missing.")
        if target.RANGE_POOL not in self.pools:
            r.add("fix", "guests", f"The pool {target.RANGE_POOL}, for staff VMs, is missing.")
        for g in sorted(self.api.get("cluster/resources", type="vm") or [], key=lambda g: int(g["vmid"])):
            kind = "container" if g.get("type") == "lxc" else "VM"
            label = f"{kind} {g['vmid']} ({g.get('name') or 'no name'})"
            row = {"vmid": int(g["vmid"]), "name": str(g.get("name") or ""), "kind": kind,
                   "status": str(g.get("status") or ""), "template": is_on(g.get("template")),
                   "pool": str(g.get("pool") or ""), "cards": None, "agent": None}
            r.guests.append(row)
            if row["pool"] == target.RANGE_POOL:
                r.add("ok", "guests", f"{label} is in the pool {target.RANGE_POOL}: staff only, students can't see it.")
                continue
            try:
                api_kind = "lxc" if kind == "container" else "qemu"
                config = self.api.get(f"nodes/{g.get('node') or r.node}/{api_kind}/{g['vmid']}/config") or {}
            except Exception as err:  # noqa: BLE001
                r.add("unknown", "guests", f"Could not read {label}: {str(err)[:120]}")
                continue
            row["cards"] = cards_of(config)
            if kind == "VM":
                row["agent"] = agent_on(config)
            if row["template"]:
                continue
            wrong = {(c["bridge"] or "nothing") + ("" if c["tag"] is None else f" (tag {c['tag']})") for c in row["cards"] if c["bridge"] != target.TEAM_BRIDGE}
            if wrong:
                r.add("fix", "guests", f"{label} is connected to {names(wrong)}, not {target.TEAM_BRIDGE}. "
                      "It stays connected until someone changes it.", by_hand=True)
            if row["pool"] != target.POOL:
                r.add("fix", "guests", f"{label} is not in the pool {target.POOL}, so students can't see it.")
            # Kali boxes are attack machines. They never hold event flags, so they don't need the agent.
            if kind == "VM" and not row["agent"] and "kali" not in row["name"].lower():
                r.add("look", "guests", f"{label} has its guest agent option turned off. Event flags need it.")

    # -- storage --

    def _storage(self) -> None:
        r = self.report
        stores = {str(s.get("storage")): s for s in self.api.get(f"nodes/{r.node}/storage") or []
                  if is_on(s.get("enabled"), default=True)}
        disk = target.disk_storage(stores)
        if disk is None:
            r.add("fix", "storage", "There is no storage for students' disks, so they can't make VMs or containers. "
                  f"Lockdown looks for {target.STORAGE}, {' or '.join(target.SMALL_SERVER_STORAGES)}.")
        else:
            self.disk_storage = disk
            r.add("ok", "storage", f"Students' disks go on {disk}{free_space(stores[disk])}.")
            holds = as_list(stores[disk].get("content"))
            if holds and not {"images", "rootdir"} <= set(holds):
                r.add("look", "storage", f"{disk} doesn't take both VM and container disks. In Proxmox, under "
                      "Datacenter, Storage, set its content to Disk image and Container.")
        if target.ISO_STORAGE not in stores:
            r.add("fix", "storage", f"The storage {target.ISO_STORAGE} is missing.")
            return
        for content, what in (("iso", "installer ISOs"), ("vztmpl", "container templates")):
            files = self.api.get(f"nodes/{r.node}/storage/{target.ISO_STORAGE}/content", content=content) or []
            if files:
                r.add("ok", "storage", f"{what[0].upper()}{what[1:]} on {target.ISO_STORAGE}: {len(files)}.")
            else:
                r.add("fix", "storage", f"No {what} on {target.ISO_STORAGE}.")

    # -- backups --

    def _backups(self) -> None:
        r = self.report
        self.backup_storage = next((s for s in self.api.get("storage") or []
                                    if s.get("storage") == BACKUP_STORAGE), None)
        if self.backups is None:
            return                       # no backup server in ForgeRange: nothing to compare with
        self.backup_job = next((j for j in self.api.get("cluster/backup") or [] if j.get("id") == JOB), None)
        connected = self.backups.connected(self.backup_storage)
        if not connected:
            r.add("fix", "backups", "This server isn't connected to the backup server.")
        if self.backup_job is None:
            r.add("fix", "backups", "There is no nightly backup of the VMs and containers.")
        elif not is_on(self.backup_job.get("enabled"), default=True):
            r.add("look", "backups", f"The nightly backup {JOB} is turned off. Is that expected?")
        elif connected:
            r.add("ok", "backups", "Every VM and container is backed up each night "
                  f"({self.backup_job.get('schedule')}). Students can't see the backups.")


def inspect_server(api: ReadApi, *, team_users: Iterable[str] | None, own_logins: Iterable[str] = (),
                   login: str = "", assume_one_login: bool = False,
                   backups: Optional[TeamBackups] = None) -> Inspector:
    """Read everything. The answer is in .report; lockdown plans from the rest."""
    seen = Inspector(api, team_users=team_users, own_logins=own_logins, assume_one_login=assume_one_login,
                     backups=backups)
    seen.run()
    seen.report.login = login
    return seen
