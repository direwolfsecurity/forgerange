# runtime/deployment_plan.py

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
from uuid import UUID


@dataclass(frozen=True)
class PlannedVM:
    role: str
    template_name: str
    new_name: str
    static_ip: Optional[str]
    hostname: Optional[str]
    reset_policy: bool

    # Network config
    netmask: Optional[str] = None
    gateway: Optional[str] = None

    # Service metadata (mainly for targets)
    service_protocol: Optional[str] = None
    service_port: Optional[int] = None
    service_type: Optional[str] = None


@dataclass(frozen=True)
class PlannedSensor:
    template_name: str
    interface: str
    attach_on_start: bool

    # Zeek management NIC should use DHCP unless later overridden
    management_dhcp: bool = True


@dataclass(frozen=True)
class DeploymentPlan:
    experience_id: UUID

    # Network segment metadata
    segment_name: str
    network_cidr: str
    gateway: Optional[str]

    participant: PlannedVM
    targets: list[PlannedVM]
    sensor: PlannedSensor