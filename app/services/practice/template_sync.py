# app/services/practice/template_sync.py
#
# Copy lab templates to every practice server, through the Proxmox Backup
# Server (PBS). The backup server is the template library:
#
#   1. A lab's template is built ONCE, on any practice server (build.sh).
#   2. ForgeRange backs it up to the backup server.
#   3. ForgeRange restores it on every practice server that lacks it.
#
# Labs find their templates by NAME (practice-kali, apache-path-traversal ...),
# so a server can hold a template under any VM number. But the backup server
# files backups by VM number (vm/9101), so each template gets ONE fixed number
# that is the same everywhere:
#
#   9001-9099  the base templates from range build-templates.sh (9001, 9002)
#   9100-9999  lab templates; ForgeRange picks the next free one
#
# A lab template built with a number outside that range (build.sh used to take
# the next free number, like 100) is moved to a fixed number first: a full
# clone to the new number, then the old one is removed. That only happens on
# a server with no labs on it right now, so nobody's lab breaks.
#
# Everything here runs with the forgerange@pve API token each server already
# has (no root password). The token needs VM.Backup and the backup storage;
# "Run setup again" on a server gives it those (server_setup.py).
#
# Every step is safe to run again: it only does what is missing.

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Protocol

from app.services.practice.server_setup import BACKUP_STORAGE, OPTIONAL_TEMPLATES, POOL, TEMPLATES

BACKUP_NOTE = "ForgeRange practice template "
BASE_FIRST, BASE_LAST = 9001, 9099
LAB_FIRST, LAB_LAST = 9100, 9999
LAB_VM_PREFIX = "pr-"            # lab clones (runtime/practice_builder.py VM_NAME_PREFIX)
BASE_NUMBERS = {name: vmid for vmid, name in TEMPLATES.items()}


class ServerApi(Protocol):
    """The few Proxmox API calls the copy needs, as the forgerange token."""

    def get(self, path: str, **params) -> Any: ...
    def post(self, path: str, data: dict | None = None) -> Any: ...
    def delete(self, path: str, **params) -> Any: ...
    def wait_task(self, node: str, upid: str, timeout_s: int) -> None: ...


@dataclass
class Server:
    name: str            # the name shown in ForgeRange
    node: str            # the Proxmox node name used in API paths
    api: ServerApi
    # Filled in by read():
    templates: dict[str, int] = field(default_factory=dict)       # template name -> VM number
    numbers: set[int] = field(default_factory=set)                 # every VM number it shows us
    has_labs: bool = False                                         # lab clones (pr-...) on it now
    storage: str = "local-lvm"                                     # where its templates' disks live
    backup_ok: bool = False                                        # it can see the backup server
    error: str | None = None


@dataclass
class Backup:
    vmid: int
    name: str | None     # from the backup's notes; None when it has no ForgeRange note
    volid: str
    ctime: int


@dataclass
class SyncReport:
    """What happened, per template name: server name -> what it is now."""
    templates: dict[str, dict[str, str]] = field(default_factory=dict)
    numbers: dict[str, int] = field(default_factory=dict)
    backed_up: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    def mark(self, template: str, server: str, state: str) -> None:
        self.templates.setdefault(template, {})[server] = state


def backup_name(notes: str | None) -> str | None:
    text = (notes or "").strip()
    if text.startswith(BACKUP_NOTE):
        return text[len(BACKUP_NOTE):].strip() or None
    return None


def disk_storage(config: dict) -> str | None:
    """The storage of a VM's first disk, from its config (scsi0: local-lvm:base-9001-disk-0,...)."""
    for key in ("scsi0", "virtio0", "sata0", "ide0"):
        value = config.get(key)
        if isinstance(value, str) and ":" in value and "media=cdrom" not in value:
            return value.split(":", 1)[0]
    return None


def number_is_fixed(name: str, vmid: int) -> bool:
    if name in BASE_NUMBERS:
        return vmid == BASE_NUMBERS[name]
    return LAB_FIRST <= vmid <= LAB_LAST


class TemplateSync:
    def __init__(self, servers: list[Server], wanted: set[str], *,
                 say: Callable[[str], None] = lambda text: None, task_timeout_s: int = 3600):
        self.servers = servers
        self.wanted = set(wanted) | set(BASE_NUMBERS)
        self.say = say
        self.task_timeout_s = task_timeout_s
        self.report = SyncReport()
        self.backups: dict[int, Backup] = {}

    # -- the whole run ---------------------------------------------------------------

    def run(self, *, copy: bool = True) -> SyncReport:
        """copy=False only looks: it fills the report and changes nothing."""
        for server in self.servers:
            self.read(server)
        self.read_backups()
        for name in sorted(self.wanted):
            self.one(name, copy=copy)
        return self.report

    # -- reading ---------------------------------------------------------------------

    def read(self, server: Server) -> None:
        try:
            vms = server.api.get(f"nodes/{server.node}/qemu") or []
        except Exception as e:  # noqa: BLE001 - one unreachable server must not stop the rest
            server.error = f"cannot be read ({e.__class__.__name__})"
            self.report.problems.append(f"{server.name}: {server.error}")
            return
        server.numbers = {int(vm["vmid"]) for vm in vms if vm.get("vmid") is not None}
        server.has_labs = any(str(vm.get("name") or "").startswith(LAB_VM_PREFIX)
                              and not vm.get("template") for vm in vms)
        for vm in vms:
            if vm.get("template") and vm.get("name"):
                # Two templates with one name: keep the fixed-number one.
                name, vmid = str(vm["name"]), int(vm["vmid"])
                old = server.templates.get(name)
                if old is None or (not number_is_fixed(name, old) and number_is_fixed(name, vmid)):
                    server.templates[name] = vmid
        kali = server.templates.get("practice-kali")
        if kali is not None:
            try:
                config = server.api.get(f"nodes/{server.node}/qemu/{kali}/config") or {}
                server.storage = disk_storage(config) or server.storage
            except Exception:  # noqa: BLE001 - keep the default storage
                pass
        try:
            server.api.get(f"nodes/{server.node}/storage/{BACKUP_STORAGE}/status")
            server.backup_ok = True
        except Exception:  # noqa: BLE001
            server.backup_ok = False

    def read_backups(self) -> None:
        """Every backup on the backup server, newest per VM number. Any server
        that sees the backup server sees the same list."""
        self.backups = {}
        for server in self.servers:
            if server.error or not server.backup_ok:
                continue
            try:
                items = server.api.get(f"nodes/{server.node}/storage/{BACKUP_STORAGE}/content",
                                       content="backup") or []
            except Exception:  # noqa: BLE001
                server.backup_ok = False
                continue
            for item in items:
                if item.get("vmid") is None or not item.get("volid"):
                    continue
                vmid, ctime = int(item["vmid"]), int(item.get("ctime") or 0)
                if vmid not in self.backups or ctime > self.backups[vmid].ctime:
                    self.backups[vmid] = Backup(vmid, backup_name(item.get("notes")), str(item["volid"]), ctime)
        if not any(s.backup_ok for s in self.servers):
            self.report.problems.append(
                "No practice server can reach the backup server, so templates cannot be copied. "
                "Connect the backup server (Admin > Proxmox), then Run setup again on each practice server.")

    def backup_of(self, name: str) -> Backup | None:
        found = [b for b in self.backups.values() if b.name == name]
        if not found:
            return None
        fixed = [b for b in found if number_is_fixed(name, b.vmid)] or found
        return max(fixed, key=lambda b: b.ctime)

    # -- numbers ---------------------------------------------------------------------

    def number_taken(self, vmid: int, name: str) -> bool:
        """Used on the backup server by another template, or by any VM a server shows."""
        backup = self.backups.get(vmid)
        if backup is not None and backup.name != name:
            return True
        for server in self.servers:
            if vmid in server.numbers and server.templates.get(name) != vmid:
                return True
        return False

    def free_number(self, name: str) -> int | None:
        for vmid in range(LAB_FIRST, LAB_LAST + 1):
            if not self.number_taken(vmid, name):
                return vmid
        return None

    # -- one template ------------------------------------------------------------------

    def one(self, name: str, *, copy: bool) -> None:
        holders = [s for s in self.servers if not s.error and name in s.templates]
        for server in self.servers:
            if server.error:
                self.report.mark(name, server.name, "unknown")
            elif name in server.templates:
                self.report.mark(name, server.name, "here")
            else:
                self.report.mark(name, server.name, "missing")

        backup = self.backup_of(name)
        if backup is None:
            if not holders and name in OPTIONAL_TEMPLATES:
                return            # an optional template nobody built: nothing to copy, nothing wrong
            if not holders:
                self.report.problems.append(
                    f"{name}: no practice server has it and there is no backup. Build it on one server "
                    f"(the lab's target/build.sh, or range build-templates.sh for the base templates).")
                return
            if not copy:
                return
            backup = self.back_up(name, holders)
            if backup is None:
                return
        self.report.numbers[name] = backup.vmid
        if not copy:
            return
        for server in self.servers:
            if server.error or name in server.templates:
                continue
            self.restore(name, server, backup)

    def back_up(self, name: str, holders: list[Server]) -> Backup | None:
        usable = [s for s in holders if s.backup_ok] or holders
        # Prefer a server where it already has its fixed number.
        usable.sort(key=lambda s: (not number_is_fixed(name, s.templates[name]), not s.backup_ok))
        source = usable[0]
        if not source.backup_ok:
            self.report.problems.append(f"{name}: {source.name} has it but cannot reach the backup server. "
                                        f"Run setup again on {source.name}.")
            return None
        vmid = source.templates[name]
        if not number_is_fixed(name, vmid) or self.number_taken(vmid, name):
            vmid = self.renumber(name, source)
            if vmid is None:
                return None
        self.say(f"{name}: backing up from {source.name} (VM {vmid}), a few minutes")
        try:
            upid = source.api.post(f"nodes/{source.node}/vzdump",
                                   {"vmid": str(vmid), "storage": BACKUP_STORAGE, "mode": "stop",
                                    "notes-template": BACKUP_NOTE + "{{guestname}}"})
            source.api.wait_task(source.node, str(upid), self.task_timeout_s)
            items = source.api.get(f"nodes/{source.node}/storage/{BACKUP_STORAGE}/content",
                                   content="backup", vmid=vmid) or []
        except Exception as e:  # noqa: BLE001
            self.report.problems.append(f"{name}: backup from {source.name} failed: {str(e)[:200]}")
            return None
        newest = max((i for i in items if i.get("volid")), key=lambda i: int(i.get("ctime") or 0), default=None)
        if newest is None:
            self.report.problems.append(f"{name}: backed up from {source.name}, but the backup is not listed")
            return None
        backup = Backup(vmid, name, str(newest["volid"]), int(newest.get("ctime") or 0))
        self.backups[vmid] = backup
        self.report.backed_up.append(name)
        self.say(f"{name}: backed up as VM {vmid}")
        return backup

    def renumber(self, name: str, server: Server) -> int | None:
        """Move a template to its fixed number: full clone, then remove the old one."""
        old = server.templates[name]
        if name in BASE_NUMBERS:
            self.report.problems.append(
                f"{name} on {server.name} is VM {old}, not {BASE_NUMBERS[name]}. Move it to "
                f"{BASE_NUMBERS[name]} (or rebuild it with build-templates.sh) so it can be copied.")
            return None
        if server.has_labs:
            self.report.problems.append(
                f"{name} on {server.name} is VM {old}; it needs a number from {LAB_FIRST} up before it can "
                f"be copied. ForgeRange will move it when no labs are running on {server.name}.")
            return None
        new = self.free_number(name)
        if new is None:
            self.report.problems.append(f"{name}: no free VM number between {LAB_FIRST} and {LAB_LAST}")
            return None
        self.say(f"{name}: moving it on {server.name} from VM {old} to VM {new} (same template, fixed number)")
        try:
            upid = server.api.post(f"nodes/{server.node}/qemu/{old}/clone",
                                   {"newid": new, "name": name, "full": 1, "pool": POOL,
                                    "storage": server.storage})
            server.api.wait_task(server.node, str(upid), self.task_timeout_s)
            server.api.post(f"nodes/{server.node}/qemu/{new}/template")
            upid = server.api.delete(f"nodes/{server.node}/qemu/{old}", purge=1)
            if upid:
                server.api.wait_task(server.node, str(upid), self.task_timeout_s)
        except Exception as e:  # noqa: BLE001
            self.report.problems.append(f"{name}: moving it on {server.name} to VM {new} failed: {str(e)[:200]}")
            return None
        server.templates[name] = new
        server.numbers.discard(old)
        server.numbers.add(new)
        return new

    def restore(self, name: str, server: Server, backup: Backup) -> None:
        if not server.backup_ok:
            self.report.problems.append(f"{name}: {server.name} cannot reach the backup server. "
                                        f"Run setup again on {server.name}.")
            return
        if backup.vmid in server.numbers:
            self.report.problems.append(
                f"{name}: {server.name} already uses VM {backup.vmid} for something else. "
                f"Move that VM so the template can come in.")
            self.report.mark(name, server.name, "blocked")
            return
        self.say(f"{name}: restoring on {server.name} as VM {backup.vmid} (a few minutes on a hard disk)")
        try:
            upid = server.api.post(f"nodes/{server.node}/qemu",
                                   {"vmid": backup.vmid, "archive": backup.volid,
                                    "storage": server.storage, "pool": POOL})
            server.api.wait_task(server.node, str(upid), self.task_timeout_s)
            config = server.api.get(f"nodes/{server.node}/qemu/{backup.vmid}/config") or {}
            if not config.get("template"):
                server.api.post(f"nodes/{server.node}/qemu/{backup.vmid}/template")
        except Exception as e:  # noqa: BLE001
            self.report.problems.append(f"{name}: restore on {server.name} failed: {str(e)[:200]}")
            self.report.mark(name, server.name, "failed")
            return
        server.templates[name] = backup.vmid
        server.numbers.add(backup.vmid)
        self.report.mark(name, server.name, "restored")
        self.say(f"{name}: ready on {server.name}")


def wanted_templates(lab_settings: list[dict]) -> set[str]:
    """Every template name the active labs are built from."""
    names: set[str] = set()
    for settings in lab_settings:
        for machine in (settings or {}).get("machines") or []:
            template = machine.get("template") if isinstance(machine, dict) else None
            if isinstance(template, str) and template:
                names.add(template)
    return names
