# app/orchestrator/provider_registry.py

from __future__ import annotations

from uuid import UUID
from typing import Protocol, Dict, Any

from sqlalchemy.orm import Session

from app.models.target_instance import TargetInstance
from app.models.target_template import TargetTemplate
from app.models.proxmox_node import ProxmoxNode
from app.orchestrator.proxmox_provider import ProxmoxProvider, ProxmoxProvisionError


class Provider(Protocol):
    def provision_instance(
        self,
        instance: TargetInstance,
        template: TargetTemplate,
    ) -> Dict[str, Any]:
        ...


def get_provider_for_instance(
    db: Session,
    instance: TargetInstance,
    template: TargetTemplate,
) -> Provider:
    """
    Determine provider based on template.category.
    Extract proxmox_node_id from template.settings or instance.settings.
    """

    # Handle enum or plain string
    category = template.category.value if hasattr(template.category, "value") else template.category

    if category in ("vm", "container"):
        settings = dict(template.default_settings or {})
        settings.update(instance.metadata_json or {})

        node_id_str = settings.get("proxmox_node_id")
        if not node_id_str:
            raise ProxmoxProvisionError(
                "proxmox_node_id is required in default_settings or metadata_json"
            )

        try:
            node_id = UUID(node_id_str)
        except Exception:
            raise ProxmoxProvisionError("Invalid proxmox_node_id format (must be UUID)")

        node = db.query(ProxmoxNode).filter(ProxmoxNode.id == node_id).first()
        if not node:
            raise ProxmoxProvisionError(f"ProxmoxNode {node_id} not found")

        return ProxmoxProvider(node)

    raise ProxmoxProvisionError(f"No provider registered for category={category}")
