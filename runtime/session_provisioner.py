from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol
from uuid import UUID
import ipaddress

from runtime.proxmox_client import ProxmoxClient
from runtime.session_allocator import SessionAllocation
from runtime.session_teardown import SessionTeardownService
from runtime.traffic_mirror import TrafficMirrorManager
from runtime.zeek_provisioner import ZeekProvisioner, ZeekSSHConfig


def _sensor_ssh_password() -> str:
    """Password for the Zeek sensor template's SSH user.

    Read from FORGERANGE_SENSOR_SSH_PASSWORD (set it in .env), so the
    password is never in the code.
    """
    import os

    from dotenv import load_dotenv

    load_dotenv()
    password = os.environ.get("FORGERANGE_SENSOR_SSH_PASSWORD", "")
    if not password:
        raise RuntimeError(
            "FORGERANGE_SENSOR_SSH_PASSWORD is not set. Add the Zeek sensor "
            "template's SSH password to .env (see .env.example)."
        )
    return password


LOG = logging.getLogger(__name__)


# Proxmox storage types that support linked (CoW) clones. Anything else
# (dir/nfs/cifs, etc.) is rejected by the linked-clone preflight rather than
# left to fail deep inside a Proxmox lvcreate call.
CLONE_COMPATIBLE_STORAGE_TYPES = {"lvmthin", "zfspool", "rbd"}

# Boot-disk config keys checked, in priority order, when resolving a
# template's disk storage for the linked-clone preflight. Matches this
# project's templates, which are single-disk.
BOOT_DISK_KEYS = ("scsi0", "virtio0", "sata0", "ide0")

# Matches any Proxmox disk-slot config key, used to scan for a cloud-init
# drive (a disk slot whose value contains "media=cloudinit") regardless of
# which bus it's attached to.
DISK_KEY_RE = re.compile(r"^(ide|sata|scsi|virtio)\d+$")


class LinkedCloneUnsupportedError(RuntimeError):
    pass


class AgentIPFallbackError(RuntimeError):
    pass


def netmask_to_prefix(netmask: str | None) -> int:
    if not netmask:
        return 24
    return ipaddress.IPv4Network(f"0.0.0.0/{netmask}").prefixlen


@dataclass(frozen=True)
class ProvisionedVMResult:
    role: str
    template_name: str
    vm_name: str
    vmid: int
    proxmox_vm_id: UUID
    assigned_ip: str | None
    hostname: str | None
    bridge_name: str
    needs_agent_ip_fallback: bool = False


@dataclass(frozen=True)
class SessionProvisioningResult:
    session_id: UUID
    experience_id: UUID
    participant_id: UUID
    proxmox_node_id: UUID
    node_hostname: str
    bridge_name: str
    created_at: datetime
    vms: list[ProvisionedVMResult]


class SessionVMAllocationRepository(Protocol):
    def create_planned_vm(
        self,
        *,
        session_id: UUID,
        proxmox_vm_id: UUID,
        role: str,
        template_name: str,
        bridge_name: str,
        assigned_ip: str | None,
        hostname: str | None,
    ):
        ...

    def mark_cloning(self, allocation_id: UUID) -> None:
        ...

    def mark_configured(self, allocation_id: UUID) -> None:
        ...

    def mark_starting(self, allocation_id: UUID) -> None:
        ...

    def mark_running(self, allocation_id: UUID) -> None:
        ...

    def mark_error(self, allocation_id: UUID) -> None:
        ...

    def mark_destroyed(self, allocation_id: UUID) -> None:
        ...

    def list_for_session(self, session_id: UUID) -> list:
        ...

    def update_runtime_network(
        self,
        allocation_id: UUID,
        *,
        assigned_ip: str | None = None,
        hostname: str | None = None,
    ) -> None:
        ...


class ProxmoxVMRepository(Protocol):
    def create_managed_vm(
        self,
        *,
        node_id: UUID,
        vm_id: int,
        vm_type: str,
        name: str,
        hostname: str | None,
        role: str,
        assigned_ip: str | None,
        power_state: str | None = None,
    ):
        ...

    def update_power_state(self, proxmox_vm_id: UUID, power_state: str) -> None:
        ...

    def get_by_id(self, proxmox_vm_id: UUID):
        ...

    def mark_unmanaged(self, proxmox_vm_id: UUID) -> None:
        ...


class SessionEventRepository(Protocol):
    def record_event(self, session_id: UUID, event_type: str, *, actor_type=None, metadata=None) -> Any:
        ...


class SessionRepository(Protocol):
    def get_framing(self, session_id: UUID) -> dict | None:
        """The difficulty framing recorded when the session started (None if none)."""
        ...

    def mark_running(self, session_id: UUID) -> None:
        ...

    def mark_error(self, session_id: UUID) -> None:
        ...

    def mark_stopped(self, session_id: UUID) -> None:
        ...


class NetworkBridgeRepository(Protocol):
    def release_bridge_for_session(self, session_id: UUID) -> int:
        ...


class ProvisioningUnitOfWork(Protocol):
    session_vm_allocations: SessionVMAllocationRepository
    proxmox_vms: ProxmoxVMRepository
    sessions: SessionRepository
    network_bridges: NetworkBridgeRepository
    session_events: SessionEventRepository

    def commit(self) -> None:
        ...

    def rollback(self) -> None:
        ...


class SessionProvisioner:
    """
    Config + start provisioner.

    This version:
    - resolves template VM names on Proxmox
    - clones participant / target / sensor VMs
    - records real vm_id values in proxmox_vms
    - creates session_vm_allocations rows
    - configures participant/target bridge + cloud-init IP
    - configures sensor observation NIC to the allocated bridge
    - starts all provisioned VMs
    - discovers Zeek sensor management IP
    - persists discovered sensor management IP into session_vm_allocations.assigned_ip
    - applies tc mirroring from participant/target taps to sensor tap
    - configures Zeek node.cfg over SSH
    - starts Zeek and verifies it is running
    - marks session running
    - on failure, tears down whatever was already provisioned via
      SessionTeardownService (destroys cloned VMs, removes tc mirrors, frees
      the network bridge, marks the session errored) instead of leaving it
      orphaned
    """

    def __init__(
        self,
        uow: ProvisioningUnitOfWork,
        proxmox_client: ProxmoxClient,
        *,
        full_clone: bool = False,
        transform_engine=None,
    ):
        self.uow = uow
        self.proxmox = proxmox_client
        self.full_clone = full_clone
        # Applies a session's recorded difficulty transforms (runtime/
        # transform_engine.py). None: sessions are provisioned exactly as before.
        self.engine = transform_engine

    def provision(self, allocation: SessionAllocation) -> SessionProvisioningResult:
        node_hostname = self.proxmox.discover_node_hostname()

        results: list[ProvisionedVMResult] = []
        start_queue: list[tuple[int, UUID, UUID]] = []
        allocation_ids_by_role: dict[str, UUID] = {}
        agent_ip_fallbacks: list[dict] = []

        planned_vms = self._build_planned_vms(allocation)

        try:
            # Plan and check the session's recorded framing BEFORE any VM exists:
            # a level that cannot be built costs nothing and leaves nothing behind.
            prepared = None
            framing = self.uow.sessions.get_framing(allocation.session_id) if self.engine else None
            if framing:
                prepared = self.engine.prepare(framing)

            self._clone_and_configure_vms(
                allocation=allocation,
                node_hostname=node_hostname,
                planned_vms=planned_vms,
                results=results,
                start_queue=start_queue,
                allocation_ids_by_role=allocation_ids_by_role,
                agent_ip_fallbacks=agent_ip_fallbacks,
            )

            self._start_vms(
                node_hostname=node_hostname,
                start_queue=start_queue,
            )

            self._apply_agent_ip_fallback(
                specs=agent_ip_fallbacks,
                node_hostname=node_hostname,
            )

            if prepared is not None:
                self._apply_transforms(
                    prepared=prepared,
                    allocation=allocation,
                    node_hostname=node_hostname,
                    results=results,
                )

            results = self._bring_up_sensor_and_enable_capture(
                allocation=allocation,
                node_hostname=node_hostname,
                results=results,
                allocation_ids_by_role=allocation_ids_by_role,
            )

            self.uow.sessions.mark_running(allocation.session_id)
            self.uow.commit()

            return SessionProvisioningResult(
                session_id=allocation.session_id,
                experience_id=allocation.experience_id,
                participant_id=allocation.participant_id,
                proxmox_node_id=allocation.proxmox_node_id,
                node_hostname=node_hostname,
                bridge_name=allocation.network_bridge.name,
                created_at=allocation.allocated_at,
                vms=results,
            )

        except Exception as exc:
            self.uow.rollback()
            self._record_failure(allocation.session_id, exc)
            try:
                SessionTeardownService(self.uow, self.proxmox).teardown_session(
                    allocation.session_id,
                    node_hostname=node_hostname,
                    terminal_state="error",
                )
            except Exception:
                LOG.exception(
                    "Teardown-on-failure also failed for session %s; falling back "
                    "to marking it errored without cleanup",
                    allocation.session_id,
                )
                try:
                    self.uow.rollback()
                    self.uow.sessions.mark_error(allocation.session_id)
                    self.uow.commit()
                except Exception:
                    self.uow.rollback()
            raise

    def _apply_transforms(self, *, prepared, allocation, node_hostname, results) -> None:
        """Run the transform engine against the started target VMs. Targets are
        matched to the profile's ids (target-01, target-02, ...) by position."""
        from runtime.transform_engine import HostInfo

        targets = [r for r in results if r.role == "target"]
        hosts = {
            f"target-{i:02d}": HostInfo(vmid=r.vmid, ip=r.assigned_ip)
            for i, r in enumerate(targets, start=1)
        }
        session_id = allocation.session_id

        def record(event_type: str, metadata: dict) -> None:
            # Committed at once: the failure path below rolls back, which would
            # otherwise erase the evidence of what was built and why it failed.
            self.uow.session_events.record_event(
                session_id, event_type, actor_type="system", metadata=metadata
            )
            self.uow.commit()

        self.engine.apply(
            prepared,
            client=self.proxmox,
            node_hostname=node_hostname,
            hosts=hosts,
            record=record,
        )

    def _record_failure(self, session_id: UUID, exc: Exception) -> None:
        """Best effort: note why provisioning failed on the session timeline.
        Never raises; the original error is what the caller must see."""
        try:
            events = getattr(self.uow, "session_events", None)
            if events is None:
                return
            events.record_event(
                session_id,
                "error",
                actor_type="system",
                metadata={
                    "stage": "provisioning",
                    "error": type(exc).__name__,
                    "detail": str(exc)[:500],
                },
            )
            self.uow.commit()
        except Exception:
            LOG.exception("Could not record the provisioning failure for session %s", session_id)
            try:
                self.uow.rollback()
            except Exception:
                pass

    def _build_planned_vms(self, allocation: SessionAllocation) -> list[dict]:
        planned_vms = [
            {
                "role": allocation.participant.role,
                "template_name": allocation.participant.template_name,
                "vm_name": allocation.participant.new_name,
                "assigned_ip": allocation.participant.static_ip,
                "hostname": allocation.participant.hostname,
                "netmask": allocation.participant.netmask,
                "gateway": allocation.participant.gateway,
                "kind": "participant",
            }
        ]

        for target in allocation.targets:
            planned_vms.append(
                {
                    "role": target.role,
                    "template_name": target.template_name,
                    "vm_name": target.new_name,
                    "assigned_ip": target.static_ip,
                    "hostname": target.hostname,
                    "netmask": target.netmask,
                    "gateway": target.gateway,
                    "kind": "target",
                }
            )

        planned_vms.append(
            {
                "role": "sensor",
                "template_name": allocation.sensor.template_name,
                "vm_name": f"{allocation.participant.new_name}-sensor",
                "assigned_ip": None,
                "hostname": f"{allocation.participant.new_name}-sensor",
                "netmask": None,
                "gateway": None,
                "kind": "sensor",
            }
        )

        return planned_vms

    def _clone_and_configure_vms(
        self,
        *,
        allocation: SessionAllocation,
        node_hostname: str,
        planned_vms: list[dict],
        results: list[ProvisionedVMResult],
        start_queue: list[tuple[int, UUID, UUID]],
        allocation_ids_by_role: dict[str, UUID],
        agent_ip_fallbacks: list[dict],
    ) -> None:
        for vm in planned_vms:
            template = self.proxmox.find_vm_by_name(
                vm["template_name"],
                node_hostname=node_hostname,
            )
            template_vmid = int(template["vmid"])
            template_config = self.proxmox.get_vm_config(
                template_vmid, node_hostname=node_hostname
            )

            if not self.full_clone:
                self._preflight_linked_clone(
                    template, config=template_config, node_hostname=node_hostname
                )

            needs_agent_ip_fallback = (
                vm["kind"] in ("participant", "target")
                and vm["assigned_ip"] is not None
                and not self._has_cloudinit_drive(template_config)
            )

            new_vmid = self.proxmox.clone_vm(
                template_vmid=template_vmid,
                new_name=vm["vm_name"],
                node_hostname=node_hostname,
                full=self.full_clone,
            )

            if needs_agent_ip_fallback:
                agent_ip_fallbacks.append(
                    {
                        "vmid": new_vmid,
                        "ip_address": vm["assigned_ip"],
                        "prefix": netmask_to_prefix(vm["netmask"]),
                        "gateway": vm["gateway"],
                    }
                )

            # Clones inherit `protection` from their template; templates are
            # deliberately protected, but an ephemeral session clone must not
            # be, or it can never be destroyed on teardown.
            self.proxmox.set_vm_protection(
                new_vmid,
                protected=False,
                node_hostname=node_hostname,
            )

            proxmox_vm = self.uow.proxmox_vms.create_managed_vm(
                node_id=allocation.proxmox_node_id,
                vm_id=new_vmid,
                vm_type="qemu",
                name=vm["vm_name"],
                hostname=vm["hostname"],
                role=vm["role"],
                assigned_ip=vm["assigned_ip"],
                power_state="cloned",
            )

            allocation_row = self.uow.session_vm_allocations.create_planned_vm(
                session_id=allocation.session_id,
                proxmox_vm_id=proxmox_vm.id,
                role=vm["role"],
                template_name=vm["template_name"],
                bridge_name=allocation.network_bridge.name,
                assigned_ip=vm["assigned_ip"],
                hostname=vm["hostname"],
            )

            allocation_ids_by_role[vm["role"]] = allocation_row.id

            self.uow.session_vm_allocations.mark_cloning(allocation_row.id)

            # Commit immediately: the clone already happened for real on
            # Proxmox, so its DB record must be durable before the
            # network-configuration calls below run — if one of those throws,
            # a later rollback() must not erase the row for a VM that already
            # exists.
            self.uow.commit()

            if vm["kind"] in ("participant", "target"):
                self._configure_static_exercise_vm(
                    vmid=new_vmid,
                    bridge_name=allocation.network_bridge.name,
                    ip_address=vm["assigned_ip"],
                    netmask=vm["netmask"],
                    gateway=vm["gateway"],
                    node_hostname=node_hostname,
                )
            elif vm["kind"] == "sensor":
                self._configure_sensor_observation_nic(
                    vmid=new_vmid,
                    bridge_name=allocation.network_bridge.name,
                    node_hostname=node_hostname,
                )

            self.uow.session_vm_allocations.mark_configured(allocation_row.id)
            self.uow.proxmox_vms.update_power_state(proxmox_vm.id, "configured")

            start_queue.append((new_vmid, proxmox_vm.id, allocation_row.id))

            results.append(
                ProvisionedVMResult(
                    role=vm["role"],
                    template_name=vm["template_name"],
                    vm_name=vm["vm_name"],
                    vmid=new_vmid,
                    proxmox_vm_id=proxmox_vm.id,
                    assigned_ip=vm["assigned_ip"],
                    hostname=vm["hostname"],
                    bridge_name=allocation.network_bridge.name,
                    needs_agent_ip_fallback=needs_agent_ip_fallback,
                )
            )

            # Commit per-VM (not once at the end of the loop): a clone that
            # already happened on Proxmox must be durably recorded before
            # moving to the next VM, so a later failure's rollback can't erase
            # bookkeeping for VMs that were already created for real.
            self.uow.commit()

    def _preflight_linked_clone(
        self,
        template: dict,
        *,
        config: dict,
        node_hostname: str,
    ) -> None:
        if not template.get("template"):
            raise LinkedCloneUnsupportedError(
                f"VM '{template.get('name')}' (vmid={template.get('vmid')}) is not "
                "marked as a Proxmox template; a linked clone requires a template "
                "source. Use full_clone=True or convert it to a template."
            )

        template_vmid = int(template["vmid"])

        storage_id = None
        for key in BOOT_DISK_KEYS:
            value = config.get(key)
            if value:
                storage_id = str(value).split(":", 1)[0]
                break

        if storage_id is None:
            raise LinkedCloneUnsupportedError(
                f"Could not determine boot-disk storage for template "
                f"'{template.get('name')}' (vmid={template_vmid}) while "
                f"preflighting a linked clone (checked {BOOT_DISK_KEYS})."
            )

        storages = self.proxmox.list_node_storage(node_hostname=node_hostname)
        storage = next(
            (s for s in storages if s.get("storage") == storage_id),
            None,
        )

        if storage is None:
            raise LinkedCloneUnsupportedError(
                f"Could not resolve storage '{storage_id}' referenced by template "
                f"'{template.get('name')}' (vmid={template_vmid}) while "
                "preflighting a linked clone."
            )

        storage_type = storage.get("type")
        if storage_type not in CLONE_COMPATIBLE_STORAGE_TYPES:
            raise LinkedCloneUnsupportedError(
                f"Template '{template.get('name')}' (vmid={template_vmid}) disk is "
                f"on storage '{storage_id}' (type={storage_type}), which does not "
                f"support linked clones. Supported types: "
                f"{sorted(CLONE_COMPATIBLE_STORAGE_TYPES)}. Use full_clone=True for "
                "this template, or move it to thin-provisioned storage."
            )

    @staticmethod
    def _has_cloudinit_drive(config: dict) -> bool:
        for key, value in config.items():
            if not DISK_KEY_RE.match(key):
                continue
            if "media=cloudinit" in str(value):
                return True
        return False

    def _start_vms(
        self,
        *,
        node_hostname: str,
        start_queue: list[tuple[int, UUID, UUID]],
    ) -> None:
        for vmid, proxmox_vm_id, allocation_row_id in start_queue:
            self.uow.session_vm_allocations.mark_starting(allocation_row_id)
            self.uow.proxmox_vms.update_power_state(proxmox_vm_id, "starting")
            self.uow.commit()

            self.proxmox.start_vm(
                vmid,
                node_hostname=node_hostname,
                wait=True,
            )

            self.uow.session_vm_allocations.mark_running(allocation_row_id)
            self.uow.proxmox_vms.update_power_state(proxmox_vm_id, "running")
            self.uow.commit()

    def _bring_up_sensor_and_enable_capture(
        self,
        *,
        allocation: SessionAllocation,
        node_hostname: str,
        results: list[ProvisionedVMResult],
        allocation_ids_by_role: dict[str, UUID],
    ) -> list[ProvisionedVMResult]:
        participant_result = self._find_participant_result(results, allocation)
        target_results = self._find_target_results(results, allocation)
        sensor_result = self._find_sensor_result(results)

        mirror = TrafficMirrorManager(proxmox_host=self.proxmox.ssh_host)

        bootstrap_zeek = ZeekProvisioner(
            proxmox=self.proxmox,
            ssh_config=ZeekSSHConfig(
                host="",
                username="sadmin",
                password=_sensor_ssh_password(),
            ),
        )

        sensor_management_ip = bootstrap_zeek.discover_management_ip(
            sensor_vmid=sensor_result.vmid,
            node_hostname=node_hostname,
        )

        self._persist_sensor_management_ip(
            allocation_id=allocation_ids_by_role["sensor"],
            sensor_management_ip=sensor_management_ip,
            sensor_hostname=sensor_result.hostname,
        )

        results = self._replace_result_ip(
            results,
            role="sensor",
            assigned_ip=sensor_management_ip,
        )
        sensor_result = self._find_sensor_result(results)

        zeek = ZeekProvisioner(
            proxmox=self.proxmox,
            ssh_config=ZeekSSHConfig(
                host=sensor_management_ip,
                username="sadmin",
                password=_sensor_ssh_password(),
            ),
        )

        zeek.wait_for_ssh(management_ip=sensor_management_ip)

        mirror.ensure_session_mirrors(
            participant_vmid=participant_result.vmid,
            target_vmids=[vm.vmid for vm in target_results],
            sensor_vmid=sensor_result.vmid,
        )

        zeek.configure_sensor(
            management_ip=sensor_management_ip,
            runtime_interface="ens19",
        )
        zeek.start_zeek(management_ip=sensor_management_ip)
        zeek.assert_zeek_running(management_ip=sensor_management_ip)
        zeek.verify_logs_path(
            management_ip=sensor_management_ip,
            required_file="loaded_scripts.log",
        )

        return results

    def _apply_agent_ip_fallback(
        self,
        *,
        specs: list[dict],
        node_hostname: str,
    ) -> None:
        """
        For participant/target clones whose template has no cloud-init drive
        (set_vm_cloudinit_ipconfig would be a no-op there), set the static IP
        directly in the guest via the qemu guest agent once it's booted and
        reachable — the design doc's stated durable primitive for in-guest
        control.
        """
        for spec in specs:
            self.proxmox.wait_for_guest_agent(spec["vmid"], node_hostname=node_hostname)

            interfaces = self.proxmox.get_guest_network_interfaces(
                spec["vmid"], node_hostname=node_hostname
            )
            iface_name = self._pick_guest_interface_name(interfaces)

            script = (
                f"ip addr flush dev {iface_name} && "
                f"ip addr add {spec['ip_address']}/{spec['prefix']} dev {iface_name} && "
                f"ip link set {iface_name} up"
            )
            if spec["gateway"]:
                script += f" && ip route replace default via {spec['gateway']}"

            pid = self.proxmox.guest_exec(
                spec["vmid"],
                ["/bin/bash", "-c", script],
                node_hostname=node_hostname,
            )
            self.proxmox.wait_for_guest_exec(
                spec["vmid"], pid, node_hostname=node_hostname
            )

    @staticmethod
    def _pick_guest_interface_name(
        interfaces: list[dict],
        preferred: tuple[str, ...] = ("ens18", "eth0"),
    ) -> str:
        by_name = {
            iface.get("name"): iface
            for iface in interfaces
            if isinstance(iface, dict) and iface.get("name")
        }

        for name in preferred:
            if name in by_name:
                return name

        for name in by_name:
            if name != "lo":
                return name

        raise AgentIPFallbackError(
            "Guest agent reported no usable non-loopback network interface"
        )

    def _persist_sensor_management_ip(
        self,
        *,
        allocation_id: UUID,
        sensor_management_ip: str,
        sensor_hostname: str | None,
    ) -> None:
        self.uow.session_vm_allocations.update_runtime_network(
            allocation_id,
            assigned_ip=sensor_management_ip,
            hostname=sensor_hostname,
        )
        self.uow.commit()

    def _configure_static_exercise_vm(
        self,
        *,
        vmid: int,
        bridge_name: str,
        ip_address: str | None,
        netmask: str | None,
        gateway: str | None,
        node_hostname: str,
    ) -> None:
        self.proxmox.set_vm_net_bridge(
            vmid,
            bridge_name=bridge_name,
            nic="net0",
            node_hostname=node_hostname,
        )

        if ip_address:
            prefix = netmask_to_prefix(netmask)
            self.proxmox.set_vm_cloudinit_ipconfig(
                vmid,
                ip_address=ip_address,
                prefix=prefix,
                gateway=gateway,
                slot="ipconfig0",
                node_hostname=node_hostname,
            )

    def _configure_sensor_observation_nic(
        self,
        *,
        vmid: int,
        bridge_name: str,
        node_hostname: str,
    ) -> None:
        current = self.proxmox.get_vm_config(vmid, node_hostname=node_hostname)

        if current.get("net1"):
            self.proxmox.set_vm_net_bridge(
                vmid,
                bridge_name=bridge_name,
                nic="net1",
                node_hostname=node_hostname,
            )
        else:
            self.proxmox.set_vm_net_bridge(
                vmid,
                bridge_name=bridge_name,
                nic="net0",
                node_hostname=node_hostname,
            )

    def _replace_result_ip(
        self,
        results: list[ProvisionedVMResult],
        *,
        role: str,
        assigned_ip: str,
    ) -> list[ProvisionedVMResult]:
        updated: list[ProvisionedVMResult] = []

        for vm in results:
            if vm.role == role:
                updated.append(
                    ProvisionedVMResult(
                        role=vm.role,
                        template_name=vm.template_name,
                        vm_name=vm.vm_name,
                        vmid=vm.vmid,
                        proxmox_vm_id=vm.proxmox_vm_id,
                        assigned_ip=assigned_ip,
                        hostname=vm.hostname,
                        bridge_name=vm.bridge_name,
                    )
                )
            else:
                updated.append(vm)

        return updated

    def _find_participant_result(
        self,
        results: list[ProvisionedVMResult],
        allocation: SessionAllocation,
    ) -> ProvisionedVMResult:
        for vm in results:
            if vm.role == allocation.participant.role:
                return vm
        raise RuntimeError("Participant VM not found in provisioning results")

    def _find_target_results(
        self,
        results: list[ProvisionedVMResult],
        allocation: SessionAllocation,
    ) -> list[ProvisionedVMResult]:
        return [
            vm
            for vm in results
            if vm.role not in ("sensor", allocation.participant.role)
        ]

    def _find_sensor_result(
        self,
        results: list[ProvisionedVMResult],
    ) -> ProvisionedVMResult:
        for vm in results:
            if vm.role == "sensor":
                return vm
        raise RuntimeError("Sensor VM not found in provisioning results")


def print_provisioning_result(result: SessionProvisioningResult) -> None:
    print("=== ForgeRange V3 Session Provisioning Result ===")
    print(f"Session ID:    {result.session_id}")
    print(f"Experience ID: {result.experience_id}")
    print(f"Participant:   {result.participant_id}")
    print(f"Node ID:       {result.proxmox_node_id}")
    print(f"Node Hostname: {result.node_hostname}")
    print(f"Bridge:        {result.bridge_name}")

    print("\nProvisioned VMs:")
    for vm in result.vms:
        print(f"  Role:        {vm.role}")
        print(f"  Template:    {vm.template_name}")
        print(f"  Name:        {vm.vm_name}")
        print(f"  VMID:        {vm.vmid}")
        print(f"  Proxmox VM:  {vm.proxmox_vm_id}")
        print(f"  Hostname:    {vm.hostname}")
        print(f"  IP:          {vm.assigned_ip}")
        print(f"  Bridge:      {vm.bridge_name}")
        print("")