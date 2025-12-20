# app/orchestrator/provisioner.py

from __future__ import annotations

from typing import Dict, Any
from sqlalchemy.orm import Session

from app.models.target_instance import TargetInstance
from app.models.target_template import TargetTemplate
from app.orchestrator.provider_registry import get_provider_for_instance
from app.orchestrator.proxmox_provider import ProxmoxProvisionError


def provision_target_instance(
    db: Session,
    instance: TargetInstance,
) -> TargetInstance:
    """
    High-level orchestration entrypoint for provisioning a single TargetInstance.

    State transitions:
        pending -> provisioning -> running | error
    """

    # ------------------------------------------------------
    # Load template
    # ------------------------------------------------------
    template: TargetTemplate | None = (
        db.query(TargetTemplate)
        .filter(TargetTemplate.id == instance.template_id)
        .first()
    )

    if not template:
        raise ProxmoxProvisionError(f"TargetTemplate {instance.template_id} not found")

    # ------------------------------------------------------
    # Transition -> provisioning
    # ------------------------------------------------------
    instance.state = "provisioning"
    db.add(instance)
    db.commit()
    db.refresh(instance)

    try:
        # --------------------------------------------------
        # Select provider (Proxmox, PLC, ESP32, etc.)
        # --------------------------------------------------
        provider = get_provider_for_instance(db, instance, template)

        # --------------------------------------------------
        # Execute provisioning
        # --------------------------------------------------
        result: Dict[str, Any] = provider.provision_instance(instance, template)

        ip_address = result.get("ip_address")
        infra_ref = result.get("infra_ref")
        metadata = result.get("metadata", {})

        # Apply returned fields
        if ip_address:
            instance.ip_address = ip_address
        if infra_ref:
            instance.infra_ref = infra_ref

        # Merge metadata
        merged_meta = dict(instance.metadata_json or {})
        merged_meta.update(metadata)
        instance.metadata_json = merged_meta

        # --------------------------------------------------
        # Transition -> running
        # --------------------------------------------------
        instance.state = "running"
        db.add(instance)
        db.commit()
        db.refresh(instance)

        return instance

    except Exception as e:
        # --------------------------------------------------
        # On any failure, transition -> error
        # --------------------------------------------------
        instance.state = "error"
        failed_meta = dict(instance.metadata_json or {})
        failed_meta["provision_error"] = str(e)
        instance.metadata_json = failed_meta

        db.add(instance)
        db.commit()
        db.refresh(instance)

        # Re-raise for route to handle/log
        raise
