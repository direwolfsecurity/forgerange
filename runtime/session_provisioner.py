from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID
import ipaddress

from runtime.proxmox_client import ProxmoxClient
from runtime.session_allocator import SessionAllocation
from runtime.traffic_mirror import TrafficMirrorManager
from runtime.zeek_provisioner import ZeekProvisioner, ZeekSSHConfig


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


class SessionRepository(Protocol):
    def mark_running(self, session_id: UUID) -> None:
        ...

    def mark_error(self, session_id: UUID) -> None:
        ...


class ProvisioningUnitOfWork(Protocol):
    session_vm_allocations: SessionVMAllocationRepository
    proxmox_vms: ProxmoxVMRepository
    sessions: SessionRepository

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

    This version does NOT yet:
    - destroy partial clones on failure
    - remove tc mirroring automatically on teardown
    """

    def __init__(self, uow: ProvisioningUnitOfWork, proxmox_client: ProxmoxClient):
        self.uow = uow
        self.proxmox = proxmox_client

    def provision(self, allocation: SessionAllocation) -> SessionProvisioningResult:
        node_hostname = self.proxmox.discover_node_hostname()

        results: list[ProvisionedVMResult] = []
        start_queue: list[tuple[int, UUID, UUID]] = []
        allocation_ids_by_role: dict[str, UUID] = {}

        planned_vms = self._build_planned_vms(allocation)

        try:
            self._clone_and_configure_vms(
                allocation=allocation,
                node_hostname=node_hostname,
                planned_vms=planned_vms,
                results=results,
                start_queue=start_queue,
                allocation_ids_by_role=allocation_ids_by_role,
            )

            self._start_vms(
                node_hostname=node_hostname,
                start_queue=start_queue,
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

        except Exception:
            self.uow.rollback()
            try:
                self.uow.sessions.mark_error(allocation.session_id)
                self.uow.commit()
            except Exception:
                self.uow.rollback()
            raise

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
    ) -> None:
        for vm in planned_vms:
            template = self.proxmox.find_vm_by_name(
                vm["template_name"],
                node_hostname=node_hostname,
            )
            template_vmid = int(template["vmid"])

            new_vmid = self.proxmox.clone_vm(
                template_vmid=template_vmid,
                new_name=vm["vm_name"],
                node_hostname=node_hostname,
                full=True,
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
                )
            )

        self.uow.commit()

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

        mirror = TrafficMirrorManager(proxmox_host="pve18")

        bootstrap_zeek = ZeekProvisioner(
            proxmox=self.proxmox,
            ssh_config=ZeekSSHConfig(
                host="",
                username="sadmin",
                password="REMOVED",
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
                password="REMOVED",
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