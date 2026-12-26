# app/services/practice/server_setup.py
#
# Set up a practice Proxmox server from ForgeRange, with the root password
# typed once (Admin -> Proxmox -> Set up a practice server). It does over the
# Proxmox API what the range repo's assets/white/practice-proxmox/setup.sh
# does in a shell, and then gets the lab templates there:
#
#   1. checks the version (8.0 or newer) and the lab storage
#   2. pool "practice", private bridges vmbr1001.. with no network card
#   3. role ForgeRangePractice, user forgerange@pve, its permissions
#   4. a NEW API token: ForgeRange keeps its secret, nobody copies it
#   5. the backup server as storage (if one is set in ForgeRange)
#   6. templates: if this server has them and the backup server does not,
#      back them up there; if this server lacks them, restore them from there
#
# The root password lives only in memory for the length of the setup: it is
# never written to the database, a file or a log. Every step is safe to run
# again (it only adds what is missing), so a server set up by setup.sh can be
# run through this too, to give it the backup server and a fresh token.

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol

POOL = "practice"
ROLE = "ForgeRangePractice"
PVE_USER = "forgerange@pve"
TOKEN_NAME = "practice"
TOKEN_ID = f"{PVE_USER}!{TOKEN_NAME}"
BACKUP_STORAGE = "forgerange-pbs"
BRIDGE_NOTE = "ForgeRange practice lab (private, no uplink)"
# The templates build-templates.sh makes: VMID and name.
# practice-sensor (the lab sensor, build-templates.sh --only sensor) is optional:
# labs run without it, they just get no solve profile.
TEMPLATES = {9001: "practice-kali", 9002: "practice-target", 9003: "practice-sensor"}
OPTIONAL_TEMPLATES = {"practice-sensor"}

BASE_PRIVS = [
    "VM.Allocate", "VM.Clone", "VM.Audit", "VM.Console", "VM.PowerMgmt",
    "VM.Config.CPU", "VM.Config.Memory", "VM.Config.Network", "VM.Config.Options",
    "VM.Config.Cloudinit", "VM.Config.Disk", "VM.Config.HWType",
    "Datastore.AllocateSpace", "Datastore.Audit", "Pool.Audit",
    # Back up lab templates to the backup server (template_sync.py).
    "VM.Backup",
]
# On the backup storage: back up, list and restore every template. Restoring a
# template onto a server that never had it needs Datastore.Allocate there
# (Proxmox only lets VM.Backup holders see backups of VMs that exist).
BACKUP_STORAGE_ROLE = "PVEDatastoreAdmin"
# Proxmox 9 split VM.Monitor into VM.GuestAgent.* privileges.
AGENT_PRIVS_9 = ["VM.GuestAgent.Audit", "VM.GuestAgent.FileRead", "VM.GuestAgent.FileWrite",
                 "VM.GuestAgent.Unrestricted"]
AGENT_PRIVS_8 = ["VM.Monitor"]


class SetupError(RuntimeError):
    """Setup stopped. The message says what to do, in plain words."""


class RootApi(Protocol):
    def get(self, path: str, /, **params) -> Any: ...
    def post(self, path: str, data: dict | None = None) -> Any: ...
    def put(self, path: str, data: dict | None = None) -> Any: ...
    def delete(self, path: str, **params) -> Any: ...
    def wait_task(self, node: str, upid: str, timeout_s: int) -> None: ...


@dataclass
class BackupServer:
    server: str
    port: int
    datastore: str
    username: str
    secret: str
    fingerprint: str


@dataclass
class SetupOptions:
    storage: str = "local-lvm"
    bridge_first: int = 1001
    bridge_count: int = 20
    backup: BackupServer | None = None


@dataclass
class SetupResult:
    node: str
    version: str
    token_secret: str
    templates: dict[int, str] = field(default_factory=dict)   # vmid -> "here" | "restored" | "missing"
    backed_up: list[int] = field(default_factory=list)


def bridge_names(options: SetupOptions) -> list[str]:
    return [f"vmbr{n}" for n in range(options.bridge_first, options.bridge_first + options.bridge_count)]


class PracticeServerSetup:
    def __init__(self, api: RootApi, options: SetupOptions, *, say: Callable[[str], None] = lambda text: None,
                 task_timeout_s: int = 3600):
        self.api = api
        self.options = options
        self.say = say
        self.task_timeout_s = task_timeout_s

    # -- the whole run ----------------------------------------------------------

    def run(self) -> SetupResult:
        version, major = self.version()
        node = self.node_name()
        self.say(f"Proxmox {version} on node {node}")
        self.check_storage(node)
        self.pool()
        self.bridges(node)
        self.role(major)
        self.user()
        self.permissions(node)
        secret = self.token()
        result = SetupResult(node=node, version=version, token_secret=secret)
        if self.options.backup:
            self.backup_storage(node)
            self.backup_permission()
        self.templates(node, result)
        self.say("Done")
        return result

    # -- steps --------------------------------------------------------------------

    def version(self) -> tuple[str, int]:
        info = self.api.get("version") or {}
        version = str(info.get("version") or "")
        try:
            major = int(version.split(".")[0])
        except ValueError:
            raise SetupError(f"Could not read the Proxmox version ({version!r})")
        if major < 8:
            raise SetupError(f"Proxmox {version} is too old: practice labs need 8.0 or newer")
        return version, major

    def node_name(self) -> str:
        nodes = self.api.get("nodes") or []
        if len(nodes) != 1:
            raise SetupError(
                f"This Proxmox answers for {len(nodes)} nodes. A practice server is one standalone node, not a cluster."
            )
        return str(nodes[0]["node"])

    def check_storage(self, node: str) -> None:
        names = {s.get("storage") for s in self.api.get(f"nodes/{node}/storage") or []}
        if self.options.storage not in names:
            raise SetupError(
                f"There is no storage called {self.options.storage} on {node} "
                f"(it has: {', '.join(sorted(n for n in names if n))})"
            )
        self.say(f"Lab disks go on {self.options.storage}")

    def pool(self) -> None:
        pools = {p.get("poolid") for p in self.api.get("pools") or []}
        if POOL in pools:
            self.say(f"Pool {POOL}: already there")
            return
        self.api.post("pools", {"poolid": POOL, "comment": "ForgeRange practice labs: templates and lab clones"})
        self.say(f"Pool {POOL}: made")

    def bridges(self, node: str) -> None:
        existing = {i.get("iface"): i for i in self.api.get(f"nodes/{node}/network") or []}
        wanted = bridge_names(self.options)
        made = 0
        for name in wanted:
            iface = existing.get(name)
            if iface is not None:
                if iface.get("bridge_ports"):
                    raise SetupError(
                        f"{name} already exists and is connected to {iface['bridge_ports']}. "
                        "A lab bridge must have no network card: pick another first bridge number."
                    )
                continue
            self.api.post(f"nodes/{node}/network",
                          {"iface": name, "type": "bridge", "autostart": 1, "comments": BRIDGE_NOTE})
            made += 1
        if made:
            # The same as "Apply Configuration" in the Proxmox web page.
            upid = self.api.put(f"nodes/{node}/network")
            if upid:
                self.api.wait_task(node, str(upid), 120)
            self.say(f"Bridges {wanted[0]}-{wanted[-1]}: made {made}")
        else:
            self.say(f"Bridges {wanted[0]}-{wanted[-1]}: already there")

    def role(self, major: int) -> None:
        privs = ",".join(BASE_PRIVS + (AGENT_PRIVS_9 if major >= 9 else AGENT_PRIVS_8))
        roles = {r.get("roleid") for r in self.api.get("access/roles") or []}
        if ROLE in roles:
            # Set it every time, so a newer ForgeRange can change the list.
            self.api.put(f"access/roles/{ROLE}", {"privs": privs})
            self.say(f"Role {ROLE}: updated")
        else:
            self.api.post("access/roles", {"roleid": ROLE, "privs": privs})
            self.say(f"Role {ROLE}: made")

    def user(self) -> None:
        users = {u.get("userid") for u in self.api.get("access/users") or []}
        if PVE_USER in users:
            self.say(f"User {PVE_USER}: already there")
            return
        self.api.post("access/users", {"userid": PVE_USER, "comment": "ForgeRange practice labs (API token only)"})
        self.say(f"User {PVE_USER}: made (no password: token only)")

    def permissions(self, node: str) -> None:
        have = {(a.get("path"), a.get("roleid"), a.get("ugid")) for a in self.api.get("access/acl") or []}
        grants = [(f"/pool/{POOL}", ROLE, 1), (f"/storage/{self.options.storage}", "PVEDatastoreUser", 0),
                  (f"/nodes/{node}", "PVEAuditor", 0)]
        grants += [(f"/sdn/zones/localnetwork/{b}", "PVESDNUser", 0) for b in bridge_names(self.options)]
        added = 0
        for path, role, propagate in grants:
            if (path, role, PVE_USER) in have:
                continue
            self.api.put("access/acl", {"path": path, "roles": role, "users": PVE_USER, "propagate": propagate})
            added += 1
        self.say(f"Permissions: {added} added, {len(grants) - added} already there")

    def token(self) -> str:
        tokens = {t.get("tokenid") for t in self.api.get(f"access/users/{PVE_USER}/token") or []}
        if TOKEN_NAME in tokens:
            self.api.delete(f"access/users/{PVE_USER}/token/{TOKEN_NAME}")
        answer = self.api.post(f"access/users/{PVE_USER}/token/{TOKEN_NAME}",
                               {"privsep": 0, "comment": "ForgeRange practice labs"}) or {}
        secret = answer.get("value")
        if not secret:
            raise SetupError("Proxmox made the token but did not return its secret")
        self.say(f"API token {TOKEN_ID}: {'replaced' if TOKEN_NAME in tokens else 'made'} (ForgeRange keeps it)")
        return str(secret)

    def backup_storage(self, node: str) -> None:
        backup = self.options.backup
        stores = {s.get("storage"): s for s in self.api.get("storage") or []}
        settings = {"server": backup.server, "port": backup.port, "datastore": backup.datastore,
                    "username": backup.username, "password": backup.secret, "fingerprint": backup.fingerprint,
                    "content": "backup", "nodes": node}
        current = stores.get(BACKUP_STORAGE)
        if current is not None and (current.get("server") != backup.server
                                    or current.get("datastore") != backup.datastore):
            # Server and datastore cannot be changed on a Proxmox storage: remove it and add it again.
            self.api.delete(f"storage/{BACKUP_STORAGE}")
            current = None
        if current is not None:
            update = {k: settings[k] for k in ("username", "password", "fingerprint", "nodes")}
            self.api.put(f"storage/{BACKUP_STORAGE}", update)
            self.say(f"Backup server: storage {BACKUP_STORAGE} updated")
        else:
            self.api.post("storage", {"storage": BACKUP_STORAGE, "type": "pbs", **settings})
            self.say(f"Backup server: storage {BACKUP_STORAGE} added ({backup.server}, {backup.datastore})")

    def backup_permission(self) -> None:
        path = f"/storage/{BACKUP_STORAGE}"
        have = {(a.get("path"), a.get("roleid"), a.get("ugid")) for a in self.api.get("access/acl") or []}
        if (path, BACKUP_STORAGE_ROLE, PVE_USER) in have:
            return
        self.api.put("access/acl", {"path": path, "roles": BACKUP_STORAGE_ROLE, "users": PVE_USER, "propagate": 0})
        self.say(f"Permissions: {PVE_USER} may copy templates through {BACKUP_STORAGE}")

    def _newest_backups(self, node: str) -> dict[int, str]:
        """vmid -> the newest backup's volid on the backup server, for the template VMIDs."""
        newest: dict[int, tuple[int, str]] = {}
        for item in self.api.get(f"nodes/{node}/storage/{BACKUP_STORAGE}/content", content="backup") or []:
            vmid = item.get("vmid")
            if vmid is None:
                continue
            vmid = int(vmid)
            if vmid in TEMPLATES and (vmid not in newest or int(item.get("ctime") or 0) > newest[vmid][0]):
                newest[vmid] = (int(item.get("ctime") or 0), str(item["volid"]))
        return {vmid: volid for vmid, (_, volid) in newest.items()}

    def templates(self, node: str, result: SetupResult) -> None:
        vms = {int(vm["vmid"]): vm for vm in self.api.get(f"nodes/{node}/qemu") or []}
        here = {}
        for vmid, name in TEMPLATES.items():
            vm = vms.get(vmid)
            if vm is None:
                continue
            if vm.get("name") != name or not vm.get("template"):
                raise SetupError(
                    f"VM {vmid} on {node} is {vm.get('name') or 'unnamed'}, not the template {name}. "
                    f"Move it to another number first."
                )
            here[vmid] = name

        backups = self._newest_backups(node) if self.options.backup else {}

        for vmid, name in TEMPLATES.items():
            if vmid in here:
                result.templates[vmid] = "here"
                if self.options.backup and vmid not in backups:
                    self.say(f"Backing up {name} to the backup server (a few minutes)")
                    upid = self.api.post(
                        f"nodes/{node}/vzdump",
                        {"vmid": str(vmid), "storage": BACKUP_STORAGE, "mode": "stop",
                         "notes-template": "ForgeRange practice template {{guestname}}"})
                    self.api.wait_task(node, str(upid), self.task_timeout_s)
                    result.backed_up.append(vmid)
                    self.say(f"{name}: backed up")
                else:
                    self.say(f"{name}: already here")
                continue
            if vmid not in backups:
                if name in OPTIONAL_TEMPLATES:
                    # Not built anywhere yet: nothing is wrong, so it is not reported as missing.
                    continue
                result.templates[vmid] = "missing"
                self.say(f"{name}: not here and no backup of it yet. Set up a server that has it first "
                         "(with the backup server set), or run build-templates.sh on this one.")
                continue
            self.say(f"Restoring {name} from the backup server (a few minutes on a hard disk)")
            upid = self.api.post(f"nodes/{node}/qemu", {"vmid": vmid, "archive": backups[vmid],
                                                        "storage": self.options.storage, "pool": POOL})
            self.api.wait_task(node, str(upid), self.task_timeout_s)
            config = self.api.get(f"nodes/{node}/qemu/{vmid}/config") or {}
            if not config.get("template"):
                self.api.post(f"nodes/{node}/qemu/{vmid}/template")
            result.templates[vmid] = "restored"
            self.say(f"{name}: restored")


# -- the real API, logged in as root with a ticket ------------------------------------


class RootLoginFailed(SetupError):
    pass


class ProxmoxRootApi:
    """Proxmox's REST API as root, over a pinned TLS connection. The password
    is used for the ticket and then dropped; the ticket lasts two hours."""

    COOKIE = "PVEAuthCookie"

    def __init__(self, api_url: str, fingerprint: str, username: str, password: str, *, timeout_s: int = 30):
        import requests

        from runtime.proxmox_tls import PinnedAdapter, normalize_fingerprint

        self.base = api_url.rstrip("/")
        self.timeout_s = timeout_s
        self.session = requests.Session()
        self.session.mount("https://", PinnedAdapter(normalize_fingerprint(fingerprint)))
        resp = self._send("POST", "access/ticket", data={"username": username, "password": password})
        del password
        if resp.status_code in (401, 403):
            raise RootLoginFailed("Proxmox refused that username and password")
        body = self._json(resp, "log in")
        if body.get("NeedTFA") or "!tfa!" in str(body.get("ticket", "")):
            raise RootLoginFailed("This login uses two-factor sign-in, which this setup cannot answer. "
                                  "Use a user without it, or run setup.sh on the server instead.")
        self.session.cookies.set(self.COOKIE, body["ticket"])
        self.session.headers["CSRFPreventionToken"] = body["CSRFPreventionToken"]

    def _send(self, method: str, path: str, **kwargs):
        import requests

        try:
            return self.session.request(method, f"{self.base}/{path}", timeout=self.timeout_s, verify=False, **kwargs)
        except requests.exceptions.SSLError as e:
            raise SetupError(f"The server's certificate is not the one you confirmed ({e.__class__.__name__})")
        except requests.exceptions.RequestException as e:
            raise SetupError(f"Could not reach Proxmox: {e.__class__.__name__}")

    @staticmethod
    def _json(resp, what: str) -> Any:
        if resp.status_code >= 400:
            detail = resp.text.strip()[:300]
            raise SetupError(f"Proxmox refused to {what}: HTTP {resp.status_code} {detail}")
        return (resp.json() or {}).get("data")

    def get(self, path: str, /, **params) -> Any:
        return self._json(self._send("GET", path, params=params), f"read {path}")

    def post(self, path: str, data: dict | None = None) -> Any:
        return self._json(self._send("POST", path, data=data or {}), f"change {path}")

    def put(self, path: str, data: dict | None = None) -> Any:
        return self._json(self._send("PUT", path, data=data or {}), f"change {path}")

    def delete(self, path: str, **params) -> Any:
        return self._json(self._send("DELETE", path, params=params), f"remove {path}")

    def pending_network(self, node: str) -> bool:
        """Network changes someone made and never applied. Proxmox puts them beside the data."""
        resp = self._send("GET", f"nodes/{node}/network")
        self._json(resp, "read the network")
        return bool((resp.json() or {}).get("changes"))

    def wait_task(self, node: str, upid: str, timeout_s: int) -> None:
        from urllib.parse import quote

        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            status = self.get(f"nodes/{node}/tasks/{quote(upid, safe='')}/status") or {}
            if status.get("status") == "stopped":
                if status.get("exitstatus") != "OK":
                    raise SetupError(f"A Proxmox task failed: {status.get('exitstatus')}")
                return
            time.sleep(2)
        raise SetupError("A Proxmox task took too long")


class PbsRootApi(ProxmoxRootApi):
    """The Proxmox Backup Server's REST API (port 8007) as root: the same
    ticket login as Proxmox VE, with its own cookie."""

    COOKIE = "PBSAuthCookie"


class PbsTokenApi(ProxmoxRootApi):
    """The same API with the token ForgeRange saved, for reading."""

    def __init__(self, api_url: str, fingerprint: str, token_id: str, secret: str, *, timeout_s: int = 10):
        import requests

        from runtime.proxmox_tls import PinnedAdapter, normalize_fingerprint

        self.base = api_url.rstrip("/")
        self.timeout_s = timeout_s
        self.session = requests.Session()
        self.session.mount("https://", PinnedAdapter(normalize_fingerprint(fingerprint)))
        self.session.headers["Authorization"] = f"PBSAPIToken={token_id}:{secret}"


# -- The backup server, connected with the root password typed once --------------
#
# Admin -> Proxmox -> Backup server -> Connect: like a
# practice server, the root password is used once over the PBS API and dropped.
# On the backup server this makes the user forgerange@pbs, lets its API token
# back up and read the chosen datastore, and makes the token; ForgeRange keeps
# the secret. Nobody copies a certificate, a fingerprint or a secret.

PBS_USER = "forgerange@pbs"
PBS_TOKEN_NAME = "practice"
PBS_TOKEN_ID = f"{PBS_USER}!{PBS_TOKEN_NAME}"
# DatastoreBackup: back up and restore; DatastoreReader: see and restore every
# backup in the datastore, also ones another login made.
PBS_ROLES = ("DatastoreBackup", "DatastoreReader")


@dataclass
class BackupConnectResult:
    datastore: str
    version: str
    secret: str | None            # None: the token was kept, use the secret ForgeRange has
    lines: list[str] = field(default_factory=list)


PBS_NODE = "localhost"          # the backup server's API names its own node this way
DATASTORE_NAME = r"^[A-Za-z0-9_][A-Za-z0-9._-]{0,31}$"
DATASTORE_PATH = r"^/(?!.*\.\.)[A-Za-z0-9._/-]{1,200}$"
DEFAULT_DATASTORE = "forgerange"


@dataclass
class NewDatastore:
    """A datastore ForgeRange makes on the backup server.
    kind "folder": a folder on a disk the server already has (path).
    kind "disk": a whole empty disk, formatted ext4 and mounted at /mnt/datastore/<name>.
    The disk is ERASED; only a disk the server reports as unused can be picked."""
    name: str = DEFAULT_DATASTORE
    kind: str = "folder"
    path: str | None = None
    disk: str | None = None


def datastore_names(api: RootApi) -> list[str]:
    return sorted(str(d.get("store") or d.get("name")) for d in api.get("admin/datastore") or [])


def unused_disks(api: RootApi) -> list[dict]:
    """Disks with nothing on them (no partitions, LVM, ZFS or filesystem): name, size in bytes, model."""
    disks = api.get(f"nodes/{PBS_NODE}/disks/list", skipsmart=1) or []
    return [
        {"name": str(d.get("name")), "size": int(d.get("size") or 0), "model": str(d.get("model") or ""),
         "type": str(d.get("disk-type") or "")}
        for d in disks if str(d.get("used") or "") == "unused"
    ]


def inspect_backup_server(api: RootApi) -> dict:
    """What the Connect form needs to offer: version, datastores, empty disks."""
    info = api.get("version") or {}
    return {"version": str(info.get("version") or ""), "datastores": datastore_names(api),
            "disks": unused_disks(api)}


def make_datastore(api: RootApi, new: NewDatastore, *, task_timeout_s: int = 1800) -> str:
    """Make the datastore and wait for the backup server to finish. Returns a line for the admin."""
    import re

    if not re.match(DATASTORE_NAME, new.name or ""):
        raise SetupError("A datastore name may use letters, digits, . _ and -, up to 32 characters.")
    if new.name in datastore_names(api):
        return f"Datastore {new.name} is already there: using it"
    if new.kind == "folder":
        path = new.path or f"/mnt/datastore/{new.name}"
        if not re.match(DATASTORE_PATH, path):
            raise SetupError("The folder must be a full path like /mnt/datastore/forgerange.")
        upid = api.post("config/datastore", {"name": new.name, "path": path,
                                             "comment": "ForgeRange practice lab templates"})
        where = f"folder {path}"
    elif new.kind == "disk":
        names = {d["name"] for d in unused_disks(api)}
        if not new.disk or new.disk not in names:
            raise SetupError(f"Disk {new.disk or '(none)'} is not an empty disk on this server. "
                             f"Empty disks: {', '.join(sorted(names)) or 'none'}")
        upid = api.post(f"nodes/{PBS_NODE}/disks/directory",
                        {"disk": new.disk, "name": new.name, "filesystem": "ext4", "add-datastore": 1})
        where = f"disk {new.disk} (formatted ext4, /mnt/datastore/{new.name})"
    else:
        raise SetupError(f"Unknown kind of datastore {new.kind!r}")
    if isinstance(upid, str) and upid.startswith("UPID:"):
        api.wait_task(PBS_NODE, upid, task_timeout_s)
    if new.name not in datastore_names(api):
        raise SetupError(f"The backup server did not make datastore {new.name}. Look at its Tasks list for why.")
    return f"Datastore {new.name} made on {where}"


def connect_backup_server(api: RootApi, *, datastore: str | None, keep_token: bool,
                          create: NewDatastore | None = None) -> BackupConnectResult:
    """Prepare a Proxmox Backup Server for ForgeRange. keep_token: ForgeRange
    already has this server's token secret, so an existing token is kept (the
    practice servers keep working). create: make this datastore first.
    Safe to run again."""
    lines: list[str] = []
    info = api.get("version") or {}
    version = str(info.get("version") or "")
    lines.append(f"Proxmox Backup Server {version}".strip())

    if create is not None:
        lines.append(make_datastore(api, create))
        datastore = create.name

    stores = datastore_names(api)
    if not stores:
        raise SetupError("This backup server has no datastore yet. Choose Make a new datastore, then connect again.")
    if datastore:
        if datastore not in stores:
            raise SetupError(f"There is no datastore {datastore} here. It has: {', '.join(stores)}")
    elif len(stores) == 1:
        datastore = stores[0]
    else:
        raise SetupError(f"This backup server has {len(stores)} datastores: {', '.join(stores)}. Type the one to use.")
    lines.append(f"Datastore {datastore}")

    users = {str(u.get("userid")) for u in api.get("access/users") or []}
    if PBS_USER not in users:
        api.post("access/users", {"userid": PBS_USER, "comment": "ForgeRange practice lab templates"})
        lines.append(f"User {PBS_USER} added")

    tokens = {str(t.get("tokenid")) for t in api.get(f"access/users/{PBS_USER}/token") or []}
    secret: str | None = None
    if PBS_TOKEN_ID in tokens and keep_token:
        lines.append(f"Token {PBS_TOKEN_ID} kept (ForgeRange has its secret)")
    else:
        if PBS_TOKEN_ID in tokens:
            api.delete(f"access/users/{PBS_USER}/token/{PBS_TOKEN_NAME}")
            lines.append(f"Old token {PBS_TOKEN_ID} replaced (its secret was not in ForgeRange)")
        made = api.post(f"access/users/{PBS_USER}/token/{PBS_TOKEN_NAME}",
                        {"comment": "ForgeRange practice servers"}) or {}
        secret = str(made.get("value") or "")
        if not secret:
            raise SetupError("The backup server made the token but did not return its secret")
        lines.append(f"Token {PBS_TOKEN_ID} made")

    have = {(a.get("path"), a.get("roleid"), a.get("ugid")) for a in api.get("access/acl") or []}
    path = f"/datastore/{datastore}"
    for auth_id in (PBS_USER, PBS_TOKEN_ID):
        for role in PBS_ROLES:
            if (path, role, auth_id) not in have:
                api.put("access/acl", {"path": path, "role": role, "auth-id": auth_id, "propagate": 1})
    lines.append(f"{PBS_TOKEN_ID} may back up and restore on {datastore}")
    return BackupConnectResult(datastore=datastore, version=version, secret=secret, lines=lines)
