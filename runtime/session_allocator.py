# runtime/session_allocator.py

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from runtime.config_loader import ConfigLoader


# =========================================================
# Exceptions
# =========================================================


class SessionAllocationError(RuntimeError):
    """Base class for allocation failures."""


class NoAvailableNetworkBridgeError(SessionAllocationError):
    """Raised when no bridge is available for allocation."""


class AllocationConflictError(SessionAllocationError):
    """Raised when a resource cannot be atomically reserved."""


# =========================================================
# Allocation result models
# =========================================================


@dataclass(frozen=True)
class ReservedNetworkBridge:
    id: UUID
    proxmox_node_id: UUID
    name: str


@dataclass(frozen=True)
class AllocatedVM:
    role: str
    template_name: str
    new_name: str
    static_ip: str | None
    hostname: str | None
    netmask: str | None
    gateway: str | None
    reset_policy: bool
    service_protocol: str | None = None
    service_port: int | None = None
    service_type: str | None = None


@dataclass(frozen=True)
class AllocatedSensor:
    template_name: str
    interface: str
    attach_on_start: bool
    management_dhcp: bool


@dataclass(frozen=True)
class SessionAllocation:
    session_id: UUID
    experience_id: UUID
    participant_id: UUID
    proxmox_node_id: UUID
    allocated_at: datetime

    network_bridge: ReservedNetworkBridge
    segment_name: str
    network_cidr: str
    gateway: str | None

    participant: AllocatedVM
    targets: list[AllocatedVM]
    sensor: AllocatedSensor


# =========================================================
# Repository contracts
# =========================================================


@dataclass(frozen=True)
class NetworkBridgeRecord:
    id: UUID
    proxmox_node_id: UUID
    name: str
    state: str
    allocated_session_id: UUID | None


@dataclass(frozen=True)
class ExperienceSessionRecord:
    id: UUID
    experience_id: UUID
    participant_id: UUID
    state: str
    proxmox_node_id: UUID | None
    created_at: datetime
    started_at: datetime | None = None


class SessionRepository(Protocol):
    def get_active_session_for_participant(
        self,
        participant_id: UUID,
    ) -> ExperienceSessionRecord | None:
        ...

    def create_starting_session(
        self,
        *,
        experience_id: UUID,
        participant_id: UUID,
        proxmox_node_id: UUID,
    ) -> ExperienceSessionRecord:
        ...


class NetworkBridgeRepository(Protocol):
    def get_available_bridge_for_node(
        self,
        proxmox_node_id: UUID,
    ) -> NetworkBridgeRecord | None:
        ...

    def allocate_bridge(self, bridge_id: UUID, session_id: UUID) -> bool:
        ...


class UnitOfWork(Protocol):
    sessions: SessionRepository
    network_bridges: NetworkBridgeRepository

    def commit(self) -> None:
        ...

    def rollback(self) -> None:
        ...


# =========================================================
# Allocator
# =========================================================


class SessionAllocator:
    def __init__(self, uow: UnitOfWork, default_node_id: UUID):
        self.uow = uow
        self.default_node_id = default_node_id

    def allocate(
        self,
        *,
        experience_id: UUID,
        participant_id: UUID,
    ) -> SessionAllocation:
        loader = ConfigLoader(experience_id)
        loader.validate_profiles()
        plan = loader.build_deployment_plan()

        existing_session = self.uow.sessions.get_active_session_for_participant(
            participant_id
        )
        if existing_session is not None:
            raise AllocationConflictError(
                f"Participant already has an active session: {existing_session.id}"
            )

        bridge_record = self._get_available_bridge(self.default_node_id)

        try:
            session_record = self.uow.sessions.create_starting_session(
                experience_id=experience_id,
                participant_id=participant_id,
                proxmox_node_id=self.default_node_id,
            )
            self._reserve_bridge(bridge_record, session_record.id)
            self.uow.commit()
        except Exception:
            self.uow.rollback()
            raise

        return self._build_allocation(
            plan,
            session_id=session_record.id,
            experience_id=experience_id,
            participant_id=participant_id,
            proxmox_node_id=self.default_node_id,
            allocated_at=session_record.created_at,
            bridge_record=bridge_record,
        )

    def allocate_for_existing_session(
        self,
        session_record: ExperienceSessionRecord,
    ) -> SessionAllocation:
        """
        Build a SessionAllocation for a session that already exists and has
        already been claimed (queued -> starting) elsewhere — e.g. by
        SessionRepository.claim_next_queued via the queue worker. Same
        config-load + bridge-reservation allocate() does, minus creating the
        session row (it already exists, and is already 'starting').
        """
        loader = ConfigLoader(session_record.experience_id)
        loader.validate_profiles()
        plan = loader.build_deployment_plan()

        bridge_record = self._get_available_bridge(session_record.proxmox_node_id)

        try:
            self._reserve_bridge(bridge_record, session_record.id)
            self.uow.commit()
        except Exception:
            self.uow.rollback()
            raise

        return self._build_allocation(
            plan,
            session_id=session_record.id,
            experience_id=session_record.experience_id,
            participant_id=session_record.participant_id,
            proxmox_node_id=session_record.proxmox_node_id,
            allocated_at=session_record.created_at,
            bridge_record=bridge_record,
        )

    def _get_available_bridge(self, proxmox_node_id: UUID) -> ReservedNetworkBridge:
        bridge_record = self.uow.network_bridges.get_available_bridge_for_node(
            proxmox_node_id
        )

        if bridge_record is None:
            raise NoAvailableNetworkBridgeError(
                f"No available network bridge for node {proxmox_node_id}"
            )

        if bridge_record.state != "available":
            raise AllocationConflictError(
                f"Bridge {bridge_record.name} is not in available state"
            )

        return bridge_record

    def _reserve_bridge(self, bridge_record, session_id: UUID) -> None:
        allocated = self.uow.network_bridges.allocate_bridge(
            bridge_id=bridge_record.id,
            session_id=session_id,
        )
        if not allocated:
            raise AllocationConflictError(
                f"Bridge {bridge_record.name} could not be reserved atomically"
            )

    def _build_allocation(
        self,
        plan,
        *,
        session_id: UUID,
        experience_id: UUID,
        participant_id: UUID,
        proxmox_node_id: UUID,
        allocated_at,
        bridge_record,
    ) -> SessionAllocation:
        participant = AllocatedVM(
            role=plan.participant.role,
            template_name=plan.participant.template_name,
            new_name=plan.participant.new_name,
            static_ip=plan.participant.static_ip,
            hostname=plan.participant.hostname,
            netmask=plan.participant.netmask,
            gateway=plan.participant.gateway,
            reset_policy=plan.participant.reset_policy,
            service_protocol=plan.participant.service_protocol,
            service_port=plan.participant.service_port,
            service_type=plan.participant.service_type,
        )

        targets = [
            AllocatedVM(
                role=t.role,
                template_name=t.template_name,
                new_name=t.new_name,
                static_ip=t.static_ip,
                hostname=t.hostname,
                netmask=t.netmask,
                gateway=t.gateway,
                reset_policy=t.reset_policy,
                service_protocol=t.service_protocol,
                service_port=t.service_port,
                service_type=t.service_type,
            )
            for t in plan.targets
        ]

        sensor = AllocatedSensor(
            template_name=plan.sensor.template_name,
            interface=plan.sensor.interface,
            attach_on_start=plan.sensor.attach_on_start,
            management_dhcp=plan.sensor.management_dhcp,
        )

        return SessionAllocation(
            session_id=session_id,
            experience_id=experience_id,
            participant_id=participant_id,
            proxmox_node_id=proxmox_node_id,
            allocated_at=allocated_at,
            network_bridge=ReservedNetworkBridge(
                id=bridge_record.id,
                proxmox_node_id=bridge_record.proxmox_node_id,
                name=bridge_record.name,
            ),
            segment_name=plan.segment_name,
            network_cidr=plan.network_cidr,
            gateway=plan.gateway,
            participant=participant,
            targets=targets,
            sensor=sensor,
        )


# =========================================================
# Pretty printer helper
# =========================================================


def print_allocation(allocation: SessionAllocation) -> None:
    print("=== ForgeRange V3 Session Allocation ===")
    print(f"Session ID:     {allocation.session_id}")
    print(f"Experience ID:  {allocation.experience_id}")
    print(f"Participant ID: {allocation.participant_id}")
    print(f"Node ID:        {allocation.proxmox_node_id}")
    print(f"Allocated At:   {allocation.allocated_at.isoformat()}")

    print("\nReserved Network:")
    print(f"  Bridge ID: {allocation.network_bridge.id}")
    print(f"  Name:      {allocation.network_bridge.name}")
    print(f"  Node ID:   {allocation.network_bridge.proxmox_node_id}")
    print(f"  Segment:   {allocation.segment_name}")
    print(f"  CIDR:      {allocation.network_cidr}")
    print(f"  Gateway:   {allocation.gateway}")

    print("\nParticipant:")
    print(f"  Template:  {allocation.participant.template_name}")
    print(f"  Name:      {allocation.participant.new_name}")
    print(f"  Hostname:  {allocation.participant.hostname}")
    print(f"  IP:        {allocation.participant.static_ip}")
    print(f"  Netmask:   {allocation.participant.netmask}")
    print(f"  Gateway:   {allocation.participant.gateway}")

    print("\nTargets:")
    for target in allocation.targets:
        print(f"  Template:  {target.template_name}")
        print(f"  Name:      {target.new_name}")
        print(f"  Hostname:  {target.hostname}")
        print(f"  IP:        {target.static_ip}")
        print(f"  Netmask:   {target.netmask}")
        print(f"  Gateway:   {target.gateway}")
        print(f"  Service:   {target.service_protocol}/{target.service_port} ({target.service_type})")
        print("")

    print("Sensor:")
    print(f"  Template:       {allocation.sensor.template_name}")
    print(f"  Interface:      {allocation.sensor.interface}")
    print(f"  Attach on run:  {allocation.sensor.attach_on_start}")
    print(f"  Mgmt via DHCP:  {allocation.sensor.management_dhcp}")