"""Pretend Proxmox servers. FakeServer only answers reads, as a locked-down server would."""

from copy import deepcopy
from urllib.parse import unquote

from app.services.lockdown import target

BR0 = f"{target.SDN_ROOT}/vmbr0"
ALL_PRIVS = {p: 1 for p in ("Sys.Audit", "Sys.Modify", "Permissions.Modify", "VM.Audit", "Datastore.Audit",
                            "Pool.Audit", "SDN.Use")}


def grant(path, kind, who, role):
    return {"path": path, "type": kind, "ugid": who, "roleid": role, "propagate": 1}


class FakeServer:
    def __init__(self, students=("ana", "ben")):
        self.login_privs = dict(ALL_PRIVS)
        self.broken: set[str] = set()
        self.calls: list[str] = []
        self.nodes = ["pve-a"]
        self.version = "9.1.1"
        self.cluster = [{"type": "node", "name": "pve-a"}]
        self.roles = {"Administrator": set(ALL_PRIVS), "PVESDNUser": {"SDN.Use", "SDN.Audit"},
                      "PVEAuditor": {"Sys.Audit", "VM.Audit", "Datastore.Audit", "Pool.Audit", "SDN.Audit"},
                      "PVEVMAdmin": {"VM.Allocate", "VM.Audit", "VM.Console"},
                      "PVEPoolAdmin": {"Pool.Allocate", "Pool.Audit"},
                      "PVEDatastoreUser": {"Datastore.AllocateSpace", "Datastore.Audit"},
                      **{r: set(p) for r, p in deepcopy(target.ROLES).items()}}
        self.groups = ["students"]
        self.users = {
            "root@pam": {"enable": 1},
            "instructor@pve": {"enable": 1},
            **{f"{name}@pve": {"enable": 1, "groups": "students"} for name in students},
        }
        self.acl = [grant("/", "user", "instructor@pve", "Administrator")]
        self.acl += [grant(path, "group", "students", role) for path, role in target.grants().items()]
        self.reach: dict[str, dict] = {}       # user -> what access/permissions says
        self.network = [{"iface": "vmbr0", "type": "bridge", "address": "10.0.0.5", "bridge_ports": "nic0"},
                        {"iface": "vmbr1", "type": "bridge", "bridge_ports": "nic1", "bridge_vlan_aware": 1}]
        self.pools = ["team", "range"]
        self.guests = {
            101: ({"type": "qemu", "name": "dc", "pool": "team"},
                  {"net0": "virtio=AA:BB:CC:00:00:01,bridge=vmbr1,tag=10", "agent": "enabled=1"}),
            102: ({"type": "lxc", "name": "www", "pool": "team"}, {"net0": "name=eth0,bridge=vmbr1,tag=50"}),
        }
        self.storage = ["local", "rangedata"]
        self.storage_info: dict[str, dict] = {}
        self.realms = {"pam": {"type": "pam"}, "pve": {"type": "pve"}}
        self.stores: dict[str, dict] = {}      # storages as "storage" lists them, with their settings
        self.jobs: list[dict] = []
        self.content = {"iso": [{}], "vztmpl": [{}]}

    def get(self, path, /, **params):
        self.calls.append(path)
        if path in self.broken:
            raise RuntimeError("HTTP 500")
        if path == "access/permissions":
            if "userid" not in params:
                return {params["path"]: dict(self.login_privs)}
            found = self.reach.get(params["userid"], {})
            if "path" in params:
                return {params["path"]: found[params["path"]]} if params["path"] in found else {}
            return found
        if path.endswith("/config"):
            return self.guests[int(path.split("/")[-2])][1]
        if path.endswith("/content"):
            return self.content[params["content"]]
        if path.startswith("access/domains/"):
            return self.realms[path.split("/")[-1]]
        return {
            "version": {"version": self.version},
            "nodes": [{"node": n} for n in self.nodes],
            "cluster/status": self.cluster,
            "access/roles": [{"roleid": r, "privs": ",".join(sorted(p))} for r, p in self.roles.items()],
            "access/domains": [{"realm": r, "type": v["type"]} for r, v in self.realms.items()],
            "access/groups": [{"groupid": g} for g in self.groups],
            "access/users": [{"userid": u, **v} for u, v in self.users.items()],
            "access/acl": self.acl,
            "nodes/pve-a/network": self.network,
            "storage": [{"storage": s, **v} for s, v in self.stores.items()],
            "cluster/backup": self.jobs,
            "pools": [{"poolid": p} for p in self.pools],
            "cluster/resources": [{"vmid": i, "node": "pve-a", **g} for i, (g, _) in self.guests.items()],
            "nodes/pve-a/storage": [{"storage": s, **self.storage_info.get(s, {})} for s in self.storage],
        }[path]


class ChangingServer(FakeServer):
    """Also takes the changes lockdown makes, with Proxmox's own rules about them."""

    def __init__(self, students=("ana", "ben")):
        super().__init__(students)
        self.changes: list[tuple] = []
        self.passwords: dict[str, str] = {}
        self.consoles: list[dict] = []
        self.fail_on = ""                     # a path that Proxmox refuses

    def _change(self, method, path, data):
        if self.fail_on and path.startswith(self.fail_on):
            raise RuntimeError("Proxmox refused: HTTP 500")
        self.changes.append((method, path, {k: v for k, v in data.items() if k != "password"}))

    def get(self, path, /, **params):
        if path.endswith("/tasks"):
            assert params == {"source": "active"}
            return self.consoles
        if path == "access/permissions" and "userid" in params and params["userid"] not in self.reach:
            return self._permissions(params["userid"])
        return super().get(path, **params)

    def _permissions(self, who):
        groups = str(self.users[who].get("groups") or "").split(",")
        paths = {}
        for a in self.acl:
            if (a["type"] == "user" and a["ugid"] == who) or (a["type"] == "group" and a["ugid"] in groups):
                privs = {p: 1 for p in self.roles[a["roleid"]]}
                paths.setdefault(a["path"], {}).update(privs)
                if a["path"] == "/":
                    paths.setdefault(BR0, {}).update(privs)
        return paths

    def post(self, path, data=None):
        self._change("post", path, data)
        if path == "access/groups":
            assert data["groupid"] not in self.groups
            self.groups.append(data["groupid"])
        elif path == "access/roles":
            assert data["roleid"] not in self.roles
            self.roles[data["roleid"]] = set(data["privs"].split(","))
        elif path == "storage":
            assert data["storage"] not in self.stores
            self.stores[data["storage"]] = {k: v for k, v in data.items() if k not in ("storage", "password")}
        elif path == "cluster/backup":
            assert data["storage"] in self.stores
            self.jobs.append(dict(data))
        elif path == "pools":
            self.pools.append(data["poolid"])
        elif path == "access/users":
            assert data["userid"] not in self.users
            assert data["userid"].endswith("@forgerange") or 8 <= len(data["password"]) <= 64
            assert data.get("groups", self.groups[0]) in self.groups
            self.users[data["userid"]] = {"enable": 1, "groups": data.get("groups", "")}
            if "password" in data:
                self.passwords[data["userid"]] = data["password"]
        elif path == "access/domains":
            assert data["realm"] not in self.realms
            self.realms[data["realm"]] = data
        elif path == "access/openid/auth-url":
            return self.auth_url(data)
        else:
            raise AssertionError(path)

    def auth_url(self, data):
        """Like Proxmox, only without fetching ForgeRange's details first."""
        realm = self.realms[data["realm"]]
        return f"{realm['issuer-url']}/authorize?client_id={realm['client-id']}"

    def put(self, path, data=None):
        self._change("put", path, data)
        if path == "access/acl":
            (kind,) = {"users", "groups", "tokens"} & set(data)
            row = grant(data["path"], kind[:-1], data[kind], data["roles"])
            assert data["roles"] in self.roles
            if data.get("delete"):
                self.acl = [a for a in self.acl if {**a, "propagate": 1} != row]
            else:
                self.acl.append(row)
        elif path.startswith("storage/"):
            assert not {"server", "datastore", "type"} & set(data)       # Proxmox can't change these
            self.stores[path.split("/")[-1]].update({k: v for k, v in data.items() if k != "password"})
        elif path.startswith("access/domains/"):
            assert "username-claim" not in data and "type" not in data
            self.realms[path.split("/")[-1]].update(data)
        elif path == "pools":
            assert data["poolid"] in self.pools
            guest = self.guests[int(data["vms"])][0]
            assert guest.get("pool") != data["poolid"], "already a pool member"
            assert not guest.get("pool") or data.get("allow-move")
            guest["pool"] = data["poolid"]
        elif path.startswith("access/roles/"):
            self.roles[path.split("/")[-1]] = set(data["privs"].split(","))
        elif path.startswith("access/users/"):
            self.users[unquote(path.split("/")[-1])].update(data)
        else:
            raise AssertionError(path)

    def delete(self, path, **params):
        self._change("delete", path, params)
        if path.startswith("access/domains/"):
            del self.realms[path.split("/")[-1]]
            return
        if path.startswith("storage/"):
            del self.stores[path.split("/")[-1]]
            return
        self.consoles = [c for c in self.consoles if c["upid"] != unquote(path.split("/")[-1])]


def untouched_server():
    """As the first real team server looked before lockdown (names made up)."""
    server = ChangingServer(students=())
    server.pools = []
    for role in target.ROLES:
        del server.roles[role]
    server.users = {"root@pam": {"enable": 1}, "teacher@pam": {"enable": 1},
                    "old1@pve": {"enable": 1, "groups": "students"}, "old2@pve": {"enable": 1, "groups": "students"}}
    server.acl = [grant("/", "group", "students", "Administrator"), grant("/", "user", "teacher@pam", "Administrator"),
                  *(grant(f"{target.SDN_ROOT}/{p}", "group", "students", "PVESDNUser")
                    for p in ("vmbr0/15", "vmbr1/100", "vmbr1/50"))]
    server.guests = {
        100: ({"type": "lxc", "name": "web", "status": "running"}, {"net0": "name=eth0,bridge=vmbr1,tag=50"}),
        101: ({"type": "qemu", "name": "kali", "status": "running"}, {"net0": "virtio=A,bridge=vmbr1,tag=10"}),
        103: ({"type": "qemu", "name": "kali-2", "status": "running"}, {"net0": "virtio=B,bridge=vmbr0,tag=15"}),
    }
    server.consoles = [{"upid": "UPID:pve-a:1:vncshell::old1@pve:", "type": "vncshell", "user": "old1@pve"},
                       {"upid": "UPID:pve-a:2:qmclone:101:old1@pve:", "type": "qmclone", "user": "old1@pve"},
                       {"upid": "UPID:pve-a:3:vncproxy:101:root@pam:", "type": "vncproxy", "user": "root@pam"}]
    return server
