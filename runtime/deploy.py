# runtime/deploy.py

from __future__ import annotations

import sys
from uuid import UUID

from runtime.config_loader import ConfigLoader, InfrastructureConfigError
from runtime.proxmox_client import ProxmoxClient


DEFAULT_NODE_ID = "a3a34068-fa9c-4077-9854-41e4e25b74ad"


def validate_templates_on_proxmox(
    client: ProxmoxClient,
    node_hostname: str,
    templates: dict,
):
    print("\nValidating required Proxmox templates...\n")

    all_required = []

    all_required.append(("participant", templates["participant"]))
    all_required.append(("sensor", templates["sensor"]))

    for t in templates["targets"]:
        all_required.append(("target", t))

    for role, template_name in all_required:
        vm = client.find_vm_by_name(
            template_name,
            node_hostname=node_hostname,
        )

        if not vm:
            raise RuntimeError(
                f"Template '{template_name}' not found on Proxmox node"
            )

        if vm.get("template") != 1:
            raise RuntimeError(
                f"VM '{template_name}' exists but is NOT marked as template"
            )

        print(
            f"  ✔ {role:<12} → {template_name} "
            f"(VMID {vm['vmid']})"
        )


def run_validation(experience_id: UUID, node_id: str):
    print("=== ForgeRange V3 Infrastructure Validation ===")
    print(f"Experience ID: {experience_id}\n")

    # -------------------------------------------------
    # Step 1: Load Experience + Filesystem Validation
    # -------------------------------------------------

    loader = ConfigLoader(experience_id)
    loader.validate_profiles()

    print("✅ Experience found.")
    print("\nInfrastructure contract validated.")

    resolved_paths = loader.resolve_paths()

    print("Resolved infrastructure profiles:\n")
    print(f"  network_segment      → {resolved_paths['network_segment']}")
    print(f"  participant_profile  → {resolved_paths['participant_profile']}")
    print(f"  sensor_profile       → {resolved_paths['sensor_profile']}")
    print("  targets:")
    for t in resolved_paths["targets"]:
        print(f"    → {t}")

    # -------------------------------------------------
    # Step 2: Extract Required Template Names
    # -------------------------------------------------

    templates = loader.resolve_templates()

    print("\nRequired templates:")
    print(f"  participant → {templates['participant']}")
    print(f"  sensor      → {templates['sensor']}")
    for t in templates["targets"]:
        print(f"  target      → {t}")

    # -------------------------------------------------
    # Step 3: Connect to Proxmox
    # -------------------------------------------------

    client = ProxmoxClient(node_id)

    node_hostname = client.discover_node_hostname()

    print(f"\nConnected to Proxmox node: {node_hostname}")

    # -------------------------------------------------
    # Step 4: Validate Templates Exist
    # -------------------------------------------------

    validate_templates_on_proxmox(
        client=client,
        node_hostname=node_hostname,
        templates=templates,
    )

    print("\n✔ Proxmox template validation complete.")
    print("\nValidation complete. No infrastructure changes performed.")
    plan = loader.build_deployment_plan()

    print("\nDeployment Plan:")
    print(f"\nNetwork: {plan.network_cidr}")

    print("\nParticipant:")
    print(f"  Template: {plan.participant.template_name}")
    print(f"  New Name: {plan.participant.new_name}")
    print(f"  IP:       {plan.participant.static_ip}")

    print("\nTargets:")
    for t in plan.targets:
        print(f"  Template: {t.template_name}")
        print(f"  New Name: {t.new_name}")
        print(f"  IP:       {t.static_ip}")
        print("")

    print("\nSensor:")
    print(f"  Template: {plan.sensor.template_name}")
    print(f"  Interface: {plan.sensor.interface}")



if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m runtime.deploy <experience_id>")
        sys.exit(1)

    experience_id = UUID(sys.argv[1])
    run_validation(experience_id, DEFAULT_NODE_ID)
