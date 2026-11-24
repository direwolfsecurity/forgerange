# runtime/config_loader.py

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict
from uuid import UUID

from app.db import SessionLocal
from app.models import Experience
from runtime.deployment_plan import (
    DeploymentPlan,
    PlannedVM,
    PlannedSensor,
)


BASE_CONFIG_PATH = Path("config/infra")


class InfrastructureConfigError(Exception):
    pass


class ConfigLoader:
    """
    Minimal filesystem-backed infrastructure resolver.

    Responsibilities:
    - Load Experience from DB
    - Extract metadata_json.infrastructure
    - Verify referenced profile files exist
    - Validate profile alignment
    - Build deterministic deployment plan

    Does NOT:
    - Provision anything
    - Modify infrastructure
    """

    def __init__(self, experience_id: UUID):
        self.experience_id = experience_id
        self.experience = self._load_experience()
        self.infrastructure = self._extract_infrastructure()

    # ----------------------------------------------------
    # DB Load
    # ----------------------------------------------------

    def _load_experience(self) -> Experience:
        with SessionLocal() as db:
            exp = (
                db.query(Experience)
                .filter(Experience.id == self.experience_id)
                .first()
            )

        if not exp:
            raise InfrastructureConfigError(
                f"Experience {self.experience_id} not found"
            )

        return exp

    # ----------------------------------------------------
    # Metadata Extraction
    # ----------------------------------------------------

    @staticmethod
    def _infrastructure_from_profile(key: str) -> Dict[str, object]:
        from app.services.experience_profile import DescriptorError
        from app.services.session_framing import load_descriptors

        try:
            profile, _scales = load_descriptors(key)
        except DescriptorError as e:
            raise InfrastructureConfigError(f"Experience profile '{key}': {e}") from e

        base = profile["base"]
        return {
            "network_segment": base["network_segment"],
            "participant_profile": base["participant_profile"],
            "sensor_profile": base["sensor_profile"],
            "targets": [t["profile"] for t in base["targets"]],
        }

    def _extract_infrastructure(self) -> Dict[str, object]:
        metadata = self.experience.metadata_json or {}

        # An experience with a difficulty profile takes its infrastructure from
        # the profile's `base` block: one source of truth (docs/design/
        # difficulty_and_perspective.md). The legacy `infrastructure` block is
        # still honoured for experiences without a profile.
        profile_key = metadata.get("profile")
        if profile_key:
            infra = self._infrastructure_from_profile(profile_key)
        else:
            infra = metadata.get("infrastructure")
        if not infra:
            raise InfrastructureConfigError(
                "Experience metadata_json has neither a 'profile' nor an "
                "'infrastructure' block"
            )

        required_keys = [
            "network_segment",
            "participant_profile",
            "sensor_profile",
            "targets",
        ]

        for key in required_keys:
            if key not in infra:
                raise InfrastructureConfigError(
                    f"Infrastructure block missing required key: {key}"
                )

        if not isinstance(infra["targets"], list) or not infra["targets"]:
            raise InfrastructureConfigError(
                "'targets' must be a non-empty list"
            )

        return infra

    # ----------------------------------------------------
    # File Resolution
    # ----------------------------------------------------

    def resolve_paths(self) -> Dict[str, object]:
        paths = {
            "network_segment": BASE_CONFIG_PATH
            / "networks"
            / f"{self.infrastructure['network_segment']}.json",

            "participant_profile": BASE_CONFIG_PATH
            / "participants"
            / f"{self.infrastructure['participant_profile']}.json",

            "sensor_profile": BASE_CONFIG_PATH
            / "sensors"
            / f"{self.infrastructure['sensor_profile']}.json",
        }

        # Validate base profiles
        for name, path in paths.items():
            if not path.exists():
                raise InfrastructureConfigError(
                    f"{name} file not found: {path}"
                )

        # Resolve targets
        target_paths = []
        for target_name in self.infrastructure["targets"]:
            target_path = (
                BASE_CONFIG_PATH
                / "targets"
                / f"{target_name}.json"
            )

            if not target_path.exists():
                raise InfrastructureConfigError(
                    f"Target profile not found: {target_path}"
                )

            target_paths.append(target_path)

        paths["targets"] = target_paths

        return paths

    # ----------------------------------------------------
    # Load JSON Profiles
    # ----------------------------------------------------

    def load_json(self) -> Dict[str, object]:
        resolved = self.resolve_paths()
        loaded = {}

        for key, value in resolved.items():
            if key == "targets":
                loaded["targets"] = []
                for path in value:
                    with open(path, "r") as f:
                        loaded["targets"].append(json.load(f))
            else:
                with open(value, "r") as f:
                    loaded[key] = json.load(f)

        return loaded

    # ----------------------------------------------------
    # Profile Consistency Validation
    # ----------------------------------------------------

    def validate_profiles(self) -> None:
        loaded = self.load_json()
        network_name = self.infrastructure["network_segment"]

        # 1️⃣ Participant network alignment
        if loaded["participant_profile"].get("network_segment") != network_name:
            raise InfrastructureConfigError(
                "Participant profile network mismatch"
            )

        # 2️⃣ Target network alignment
        for target in loaded["targets"]:
            if target.get("network_segment") != network_name:
                raise InfrastructureConfigError(
                    "Target profile network mismatch"
                )

        # 3️⃣ Sensor sanity check
        if "interface" not in loaded["sensor_profile"]:
            raise InfrastructureConfigError(
                "Sensor profile missing required 'interface'"
            )

        # 4️⃣ Required target fields
        for target in loaded["targets"]:
            required = ["template_name", "service", "reset_on_start"]
            for key in required:
                if key not in target:
                    raise InfrastructureConfigError(
                        f"Target profile missing required field: {key}"
                    )

        # 5️⃣ Duplicate targets
        names = self.infrastructure["targets"]
        if len(names) != len(set(names)):
            raise InfrastructureConfigError(
                "Duplicate target profiles defined in experience"
            )

    # ----------------------------------------------------
    # Deployment Plan (Dry Run)
    # ----------------------------------------------------

    def build_plan(self) -> dict:
        loaded = self.load_json()

        return {
            "network": loaded["network_segment"],
            "participant": loaded["participant_profile"],
            "sensor": loaded["sensor_profile"],
            "targets": loaded["targets"],
        }

    # ----------------------------------------------------
    # Template Extraction
    # ----------------------------------------------------

    def resolve_templates(self) -> dict:
        loaded = self.load_json()

        return {
            "participant": loaded["participant_profile"]["template_name"],
            "sensor": loaded["sensor_profile"]["template_name"],
            "targets": [
                t["template_name"] for t in loaded["targets"]
            ],
        }

    # ----------------------------------------------------
    # Deployment Plan
    # ----------------------------------------------------

    def build_deployment_plan(self) -> DeploymentPlan:
        loaded = self.load_json()
        exp_short = str(self.experience_id)[:8]

        network_segment = loaded["network_segment"]
        participant_profile = loaded["participant_profile"]
        sensor_profile = loaded["sensor_profile"]

        segment_name = network_segment.get(
            "segment_name",
            self.infrastructure["network_segment"],
        )
        network_cidr = network_segment["cidr"]
        network_gateway = network_segment.get("gateway")

        # Default assumptions for current flat /24 lab segments
        default_netmask = "255.255.255.0"

        # ------------------------
        # Participant
        # ------------------------
        participant_vm = PlannedVM(
            role="participant",
            template_name=participant_profile["template_name"],
            new_name=f"fr-{exp_short}-participant-01",
            static_ip=participant_profile.get("static_ip"),
            hostname=participant_profile.get("hostname")
            or f"fr-{exp_short}-participant-01",
            reset_policy=False,
            netmask=participant_profile.get("netmask", default_netmask),
            gateway=participant_profile.get("gateway", network_gateway),
        )

        # ------------------------
        # Targets
        # ------------------------
        targets = []
        for idx, target_profile in enumerate(loaded["targets"], start=1):
            service = target_profile.get("service", {})

            targets.append(
                PlannedVM(
                    role="target",
                    template_name=target_profile["template_name"],
                    new_name=f"fr-{exp_short}-target-{idx:02}",
                    static_ip=target_profile.get("static_ip"),
                    hostname=target_profile.get("hostname")
                    or f"fr-{exp_short}-target-{idx:02}",
                    reset_policy=target_profile.get("reset_on_start", True),
                    netmask=target_profile.get("netmask", default_netmask),
                    gateway=target_profile.get("gateway", network_gateway),
                    service_protocol=service.get("protocol"),
                    service_port=service.get("port"),
                    service_type=service.get("service_type"),
                )
            )

        # ------------------------
        # Sensor
        # ------------------------
        sensor = PlannedSensor(
            template_name=sensor_profile["template_name"],
            interface=sensor_profile["interface"],
            attach_on_start=sensor_profile.get(
                "attach_on_experience_start",
                True,
            ),
            management_dhcp=True,
        )

        return DeploymentPlan(
            experience_id=self.experience_id,
            segment_name=segment_name,
            network_cidr=network_cidr,
            gateway=network_gateway,
            participant=participant_vm,
            targets=targets,
            sensor=sensor,
        )