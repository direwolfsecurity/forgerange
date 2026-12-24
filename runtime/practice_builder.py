# runtime/practice_builder.py
#
# Builds and destroys one Practice lab on a practice Proxmox server
# (range assets/white/practice-proxmox). Only Proxmox work happens here: the
# database side (which run, which bridge, states) is runtime/practice_worker.py.
#
# A lab is: linked clones of the lab's templates, all on one private bridge
# with no uplink, fixed addresses on 10.13.13.0/24 set by cloud-init, then
# the lab's setup (users, this run's flags) done inside the targets through
# the guest agent. Nothing is ever copied to a VM but the lab's own setup:
# no keys, no tokens.
#
# VMIDs are fixed per bridge, so a leftover VM can always be found and
# removed: machine i on vmbrN is VM 100000 + N*10 + i, named pr-N-<machine>.

from __future__ import annotations

import posixpath
import shlex
from dataclasses import dataclass, field
from typing import Any, Callable

from app.services.practice.lab import lab_addresses
from runtime import practice_environment
from runtime.guest_agent import GuestExecutor

VMID_BASE = 100_000
VM_NAME_PREFIX = "pr-"
PREFIX_LENGTH = 24
# A lab has no way out, so it has no DNS server either. Left empty, Proxmox would
# hand each VM the host's servers (1.1.1.1 ...): the VMs then keep asking for an
# address they can never reach, and nmap waits on every name lookup.
LAB_NAMESERVER = "127.0.0.1"
LAB_SEARCHDOMAIN = "lab"
PASSWORD_FILE = "/root/.forgerange-pw"

# Slow disks: a linked clone is quick, but first boot of three VMs at once on
# one HDD is not. These are upper bounds, not waits.
CLONE_TIMEOUT_S = 600
AGENT_TIMEOUT_S = 600
SETTLE_TIMEOUT_S = 600


class LabBuildError(RuntimeError):
    """A lab could not be built. The message is for the teacher, not the student."""


def bridge_number(bridge: str) -> int:
    if not bridge.startswith("vmbr") or not bridge[4:].isdigit():
        raise ValueError(f"not a practice bridge: {bridge!r}")
    return int(bridge[4:])


def vmid_for(bridge: str, index: int) -> int:
    """The VMID of machine number `index` (0-based) of the lab on this bridge."""
    if not 0 <= index <= 9:
        raise ValueError("a lab has at most 10 machines")
    return VMID_BASE + bridge_number(bridge) * 10 + index


def vm_name(bridge: str, machine_id: str) -> str:
    return f"{VM_NAME_PREFIX}{bridge_number(bridge)}-{machine_id}"


def bridge_of_vmid(vmid: int) -> int | None:
    """Which bridge number a practice VMID belongs to (None if not one)."""
    if vmid < VMID_BASE:
        return None
    return (vmid - VMID_BASE) // 10


@dataclass
class LabBuild:
    """What to build: copied from the run (plan + flags) by the worker."""

    bridge: str
    pool: str
    machines: list[dict]            # {"id", "role", "template"}
    setup: list[dict] = field(default_factory=list)
    flags: dict[str, str] = field(default_factory=dict)   # flag id -> value
    environment: dict | None = None  # the level's moved port, firewall and neighbors (practice_environment.py)

    def planned_vmids(self) -> dict[str, int]:
        return {m["id"]: vmid_for(self.bridge, i) for i, m in enumerate(self.machines)}


class PracticeBuilder:
    def __init__(
        self,
        pve: Any,
        *,
        node_hostname: str,
        progress: Callable[[str], None] = lambda text: None,
        executor: GuestExecutor | None = None,
    ):
        self.pve = pve
        self.node = node_hostname
        self.progress = progress
        self.guest = executor or GuestExecutor(pve, node_hostname=node_hostname)
        # fact name -> value, from run-facts steps and the environment, during build().
        self.facts: dict[str, str] = {}

    # -- build ----------------------------------------------------------------

    def build(self, lab: LabBuild) -> dict[str, int]:
        """Clone, address, start and set up every machine. Returns machine id -> VMID.
        On failure it raises; the caller then calls destroy() with the planned VMIDs."""
        vms = self.pve.list_vms(node_hostname=self.node)
        templates = {vm.get("name"): int(vm["vmid"]) for vm in vms if vm.get("template")}
        existing = {int(vm["vmid"]): vm for vm in vms}
        addresses = lab_addresses(lab.machines)
        vmids = lab.planned_vmids()

        for machine in lab.machines:
            if machine["template"] not in templates:
                raise LabBuildError(
                    f"template {machine['template']} is not on this server, or not in pool {lab.pool} "
                    "(range assets/white/practice-proxmox/build-templates.sh makes it)"
                )

        for machine in lab.machines:
            vmid = vmids[machine["id"]]
            if vmid in existing:
                self._remove_leftover(vmid, existing[vmid])
            self.progress(f"Copying {machine['id']}")
            self.pve.clone_vm(
                templates[machine["template"]], vm_name(lab.bridge, machine["id"]),
                node_hostname=self.node, full=False, newid=vmid, pool=lab.pool,
                wait=True, timeout_s=CLONE_TIMEOUT_S,
            )
            self.pve.set_vm_net_bridge(vmid, bridge_name=lab.bridge, node_hostname=self.node, wait_after_s=0)
            self.pve.set_vm_cloudinit_ipconfig(
                vmid, ip_address=addresses[f"{machine['id']}_ip"], prefix=PREFIX_LENGTH,
                node_hostname=self.node, wait_after_s=0,
                nameserver=LAB_NAMESERVER, searchdomain=LAB_SEARCHDOMAIN,
            )

        for machine in lab.machines:
            self.progress(f"Starting {machine['id']}")
            self.pve.start_vm(vmids[machine["id"]], node_hostname=self.node, wait=True)

        environment = lab.environment
        changes = bool(environment and (environment.get("moved_port") or environment.get("neighbors")))
        targets_with_setup = [m["id"] for m in lab.machines
                              if any(step["machine"] == m["id"] for step in lab.setup)
                              or (changes and environment["machine"] == m["id"])]
        self.facts = {}
        for machine_id in targets_with_setup:
            vmid = vmids[machine_id]
            self.progress(f"Waiting for {machine_id} to boot")
            self.guest.wait_for_agent(vmid, timeout_s=AGENT_TIMEOUT_S)
            self.guest.wait_until_settled(vmid, timeout_s=SETTLE_TIMEOUT_S)
            self.progress(f"Setting up {machine_id}")
            for step in lab.setup:
                if step["machine"] == machine_id:
                    captured = self._apply(vmid, step, lab.flags)
                    if captured:
                        self.facts.update(captured)

        if environment:
            machine_id = environment["machine"]
            if changes:
                self.progress("Setting up the network")
            self.facts.update(practice_environment.build(
                self.guest, vmids[machine_id], environment,
                target_ip=addresses[f"{machine_id}_ip"], facts=self.facts))

        self.progress("Ready")
        return vmids

    def _remove_leftover(self, vmid: int, vm: dict) -> None:
        name = str(vm.get("name") or "")
        if vm.get("template") or not name.startswith(VM_NAME_PREFIX):
            raise LabBuildError(
                f"VM {vmid} ({name or 'no name'}) is in the practice VMID range but is not a lab VM; "
                "move it, then try again"
            )
        self.progress("Removing an old copy")
        self._destroy_one(vmid)

    def _apply(self, vmid: int, step: dict, flags: dict[str, str]) -> dict[str, str] | None:
        """Run one setup step. A run-facts step returns the facts it captured; others return None."""
        if step["do"] == "user":
            name = shlex.quote(step["name"])
            self.guest.run(vmid, f"id -u {name} >/dev/null 2>&1 || useradd -m -s /bin/bash {name}")
            secret = step.get("password_hash") or step.get("password")
            if secret:
                # Through a root-only file, never on a command line (ps shows those).
                self.guest.run(vmid, f"install -m 600 /dev/null {PASSWORD_FILE}")
                self.guest.write_file(vmid, PASSWORD_FILE, f"{step['name']}:{secret}\n")
                encrypted = "-e " if step.get("password_hash") else ""
                self.guest.run(
                    vmid,
                    f"chpasswd {encrypted}< {PASSWORD_FILE}; rc=$?; rm -f {PASSWORD_FILE}; exit $rc",
                )
        elif step["do"] == "flag":
            value = flags.get(step["id"])
            if not value:
                raise LabBuildError(f"no flag value made for {step['id']}")
            path = step["path"]
            owner = shlex.quote(step.get("owner") or "root")
            self.guest.run(vmid, f"mkdir -p {shlex.quote(posixpath.dirname(path))}")
            self.guest.write_file(vmid, path, value + "\n")
            self.guest.run(vmid, f"chown {owner}:{owner} {shlex.quote(path)} && chmod 0400 {shlex.quote(path)}")
        elif step["do"] == "run-facts":
            # Run the command on the target and read its key=value lines. The randomization
            # lives in the command (a baked script); we only capture what it declares.
            wanted = step.get("facts") or []
            result = self.guest.run(vmid, step["command"], timeout_s=60)
            captured: dict[str, str] = {}
            for line in (result.out or "").splitlines():
                key, sep, val = line.partition("=")
                key = key.strip()
                if sep and key in wanted:
                    captured[key] = val.strip()
            missing = [f for f in wanted if f not in captured]
            if missing:
                raise LabBuildError(f"run-facts did not produce: {', '.join(missing)}")
            return captured
        else:
            raise LabBuildError(f"unknown setup step {step['do']!r}")
        return None

    # -- destroy --------------------------------------------------------------

    def destroy(self, vmids: list[int]) -> list[str]:
        """Stop and delete these VMs if they exist. Returns problems (empty = all gone)."""
        present = {int(vm["vmid"]): vm for vm in self.pve.list_vms(node_hostname=self.node)}
        problems: list[str] = []
        for vmid in vmids:
            vm = present.get(int(vmid))
            if vm is None:
                continue
            if vm.get("template") or not str(vm.get("name") or "").startswith(VM_NAME_PREFIX):
                problems.append(f"VM {vmid} is not a lab VM; left alone")
                continue
            try:
                self._destroy_one(int(vmid), running=vm.get("status") == "running")
            except Exception as e:  # noqa: BLE001 - reported, retried by the worker
                problems.append(f"VM {vmid}: {e}")
        return problems

    def _destroy_one(self, vmid: int, running: bool = True) -> None:
        if running:
            try:
                self.pve.stop_vm(vmid, node_hostname=self.node, wait=True)
            except Exception:  # noqa: BLE001 - already stopped is fine; destroy decides
                pass
        self.pve.destroy_vm(vmid, node_hostname=self.node, wait=True)
