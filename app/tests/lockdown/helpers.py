"""A pretend Proxmox server that only answers reads, as a locked-down server would."""

from copy import deepcopy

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
        self.cluster = [{"type": "node", "name": "pve-a"}]
        self.roles = {"Administrator": set(ALL_PRIVS), "PVESDNUser": {"SDN.Use", "SDN.Audit"},
                      **{r: set(p) for r, p in deepcopy(target.ROLES).items()}}
        self.groups = ["students"]
        self.users = {
            "root@pam": {"enable": 1},
            "instructor@pve": {"enable": 1},
            **{f"{name}@pve": {"enable": 1, "groups": "students"} for name in students},
        }
        self.acl = [grant("/", "user", "instructor@pve", "Administrator")]
        self.acl += [grant(path, "group", "students", role) for path, role in target.GRANTS.items()]
        self.reach: dict[str, dict] = {}       # user -> what access/permissions says
        self.network = [{"iface": "vmbr0", "type": "bridge", "address": "10.0.0.5", "bridge_ports": "nic0"},
                        {"iface": "vmbr1", "type": "bridge", "bridge_ports": "nic1", "bridge_vlan_aware": 1}]
        self.pools = ["team"]
        self.guests = {
            101: ({"type": "qemu", "name": "dc", "pool": "team"},
                  {"net0": "virtio=AA:BB:CC:00:00:01,bridge=vmbr1,tag=10", "agent": "enabled=1"}),
            102: ({"type": "lxc", "name": "www", "pool": "team"}, {"net0": "name=eth0,bridge=vmbr1,tag=50"}),
        }
        self.storage = ["local", "rangedata"]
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
        return {
            "version": {"version": "9.1.1"},
            "nodes": [{"node": n} for n in self.nodes],
            "cluster/status": self.cluster,
            "access/roles": [{"roleid": r, "privs": ",".join(sorted(p))} for r, p in self.roles.items()],
            "access/groups": [{"groupid": g} for g in self.groups],
            "access/users": [{"userid": u, **v} for u, v in self.users.items()],
            "access/acl": self.acl,
            "nodes/pve-a/network": self.network,
            "pools": [{"poolid": p} for p in self.pools],
            "cluster/resources": [{"vmid": i, "node": "pve-a", **g} for i, (g, _) in self.guests.items()],
            "nodes/pve-a/storage": [{"storage": s} for s in self.storage],
        }[path]
