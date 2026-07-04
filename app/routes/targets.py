#/ app/routes/targets.py

from uuid import UUID
from typing import List, Optional, Any
from app.core.security import get_current_user
from app.core.policies import (
    assert_org_context_or_platform_admin,
    assert_platform_admin,
    assert_can_read_content,
    assert_can_write_content,
)

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db import get_db

# Core target + industries
from app.models.target import Target
from app.models.industry import Industry
from app.models.target_industry import TargetIndustry

# Services
from app.models.service import Service
from app.models.target_service import TargetService

# CVEs
from app.models.cve import CVE
from app.models.target_cve import TargetCVE

# Proxmox & ICS metadata
from app.models.proxmox_target_metadata import ProxmoxTargetMetadata
from app.models.ics_metadata import ICSTargetMetadata

# Scoring
from app.models.target_scoring import TargetScoring

# MITRE mappings
from app.models.target_mitre import TargetMITRE

# Pydantic Schemas
from app.schemas.target import TargetCreate, TargetUpdate, TargetOut


router = APIRouter(prefix="/api/targets", tags=["Targets"])


# ---------------------------------------------------------------------------
# Tenant guards (targets carry org_id; org_id IS NULL == global/shared target)
#
# read : any authenticated user may read a global target; org users read their
#        own org's targets; super_admin reads all.
# write: super_admin may mutate anything; org users may mutate only their own
#        org's targets; global (NULL) targets are platform-managed (super_admin
#        only). Cross-org access is hidden with 404; global-write denial is an
#        honest 403 (the target is openly readable).
# ---------------------------------------------------------------------------

def _is_super_admin(user) -> bool:
    try:
        assert_platform_admin(user)
        return True
    except HTTPException:
        return False


def _assert_can_read_target(target: Target, user) -> None:
    if target.org_id is None:
        return  # global target: readable by any authenticated user
    if _is_super_admin(user):
        return
    if target.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Target not found")


def _assert_can_write_target(target: Target, user) -> None:
    if _is_super_admin(user):
        return
    if target.org_id is None:
        raise HTTPException(
            status_code=403,
            detail="Global targets are managed by platform administrators",
        )
    if target.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Target not found")


# ---------------------------------------------------------------------------
# Helper schemas for subresource payloads
# ---------------------------------------------------------------------------

class IndustryIdsPayload(BaseModel):
    industry_ids: List[UUID]


class TargetServicePayload(BaseModel):
    service_id: UUID
    port: Optional[int] = None
    metadata_json: Optional[dict[str, Any]] = None


class TargetCvePayload(BaseModel):
    cve_id: str
    notes: Optional[str] = None
    # Only applied when this cve_id doesn't already exist in the shared
    # CVE registry; re-attaching an existing CVE never overwrites its score.
    cvss_score: Optional[float] = None
    cvss_vector: Optional[str] = None
    summary: Optional[str] = None


class ScoringPayload(BaseModel):
    enabled: Optional[bool] = True
    base_points: Optional[int] = 100
    first_blood_bonus: Optional[int] = 50
    flag_regex: Optional[str] = None
    dynamic_flag_url: Optional[str] = None
    metadata_json: Optional[dict[str, Any]] = None


class MitreMappingPayload(BaseModel):
    tactic_id: str
    technique_id: str
    subtechnique_id: Optional[str] = None
    notes: Optional[str] = None


class MitreMappingsPayload(BaseModel):
    mappings: List[MitreMappingPayload]


class IcsPayload(BaseModel):
    ics_type: str
    address: Optional[str] = None
    unit_id: Optional[int] = None
    register_address: Optional[int] = None  # renamed to avoid BaseModel.register shadow
    data_type: Optional[str] = None
    metadata_json: Optional[dict[str, Any]] = None


# ---------------------------------------------------------------------------
# Core Target CRUD
# ---------------------------------------------------------------------------


@router.get("", response_model=List[TargetOut])
def list_targets(
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[TargetOut]:
    assert_can_read_content(user=user, org_id=user.org_id)
    assert_org_context_or_platform_admin(user)

    # Platform admin sees all targets
    if not user.org_id:
        return (
            db.query(Target)
            .order_by(Target.created_at.desc())
            .all()
        )

    # Org-scoped user sees org-owned + global targets
    return (
        db.query(Target)
        .filter(
            (Target.org_id == user.org_id) |
            (Target.org_id.is_(None))
        )
        .order_by(Target.created_at.desc())
        .all()
    )



@router.post("", response_model=TargetOut)
def create_target(
    payload: TargetCreate,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TargetOut:
    # Create the core target
    assert_can_write_content(user=user, org_id=user.org_id)
    assert_org_context_or_platform_admin(user)

    target = Target(
        name=payload.name,
        description=payload.description,
        target_type=payload.target_type,
        latitude=payload.latitude,
        longitude=payload.longitude,
        is_active=payload.is_active,
        org_id=user.org_id,  # platform admin → NULL, org user → org-owned
)


    db.add(target)
    db.flush()  # get target.id

    # Industries (optional)
    if payload.industry_ids:
        for ind_id in payload.industry_ids:
            industry = db.query(Industry).filter(Industry.id == ind_id).first()
            if not industry:
                raise HTTPException(
                    status_code=400,
                    detail=f"Industry {ind_id} not found",
                )
            db.add(
                TargetIndustry(
                    target_id=target.id,
                    industry_id=industry.id,
                )
            )

    db.commit()
    db.refresh(target)
    return target


@router.get("/{target_id}", response_model=TargetOut)
def get_target(
    target_id: UUID,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TargetOut:
    target = db.query(Target).filter(Target.id == target_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")
    assert_can_read_content(user=user, org_id=user.org_id)
    _assert_can_read_target(target, user)
    return target


@router.put("/{target_id}", response_model=TargetOut)
def update_target(
    target_id: UUID,
    payload: TargetUpdate,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TargetOut:
    target = db.query(Target).filter(Target.id == target_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")
    assert_can_write_content(user=user, org_id=user.org_id)
    _assert_can_write_target(target, user)

    # Update core fields if provided
    if payload.name is not None:
        target.name = payload.name
    if payload.description is not None:
        target.description = payload.description
    if payload.target_type is not None:
        target.target_type = payload.target_type
    if payload.latitude is not None:
        target.latitude = payload.latitude
    if payload.longitude is not None:
        target.longitude = payload.longitude
    if payload.is_active is not None:
        target.is_active = payload.is_active

    # Replace industries if provided
    if payload.industry_ids is not None:
        db.query(TargetIndustry).filter(
            TargetIndustry.target_id == target.id
        ).delete()
        db.flush()
        for ind_id in payload.industry_ids:
            industry = db.query(Industry).filter(Industry.id == ind_id).first()
            if not industry:
                raise HTTPException(
                    status_code=400,
                    detail=f"Industry {ind_id} not found",
                )
            db.add(
                TargetIndustry(
                    target_id=target.id,
                    industry_id=industry.id,
                )
            )

    db.commit()
    db.refresh(target)
    return target


@router.delete("/{target_id}")
def delete_target(
    target_id: UUID,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    target = db.query(Target).filter(Target.id == target_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")
    assert_can_write_content(user=user, org_id=user.org_id)
    _assert_can_write_target(target, user)

    db.delete(target)
    db.commit()
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# 9.2 Industries
# ---------------------------------------------------------------------------


@router.get("/{target_id}/industries")
def get_target_industries(
    target_id: UUID,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[dict]:
    target = db.query(Target).filter(Target.id == target_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")
    assert_can_read_content(user=user, org_id=user.org_id)
    _assert_can_read_target(target, user)

    results: List[dict] = []
    for ti in target.industries:
        if ti.industry:
            results.append(
                {
                    "id": str(ti.industry.id),
                    "name": ti.industry.name,
                    "description": ti.industry.description,
                }
            )
    return results


@router.put("/{target_id}/industries", response_model=TargetOut)
def set_target_industries(
    target_id: UUID,
    payload: IndustryIdsPayload,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TargetOut:
    target = db.query(Target).filter(Target.id == target_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")
    assert_can_write_content(user=user, org_id=user.org_id)
    _assert_can_write_target(target, user)

    db.query(TargetIndustry).filter(
        TargetIndustry.target_id == target.id
    ).delete()
    db.flush()

    for ind_id in payload.industry_ids:
        industry = db.query(Industry).filter(Industry.id == ind_id).first()
        if not industry:
            raise HTTPException(
                status_code=400,
                detail=f"Industry {ind_id} not found",
            )
            # nosec B106
        db.add(
            TargetIndustry(
                target_id=target.id,
                industry_id=industry.id,
            )
        )

    db.commit()
    db.refresh(target)
    return target


# ---------------------------------------------------------------------------
# 9.3 Services
# ---------------------------------------------------------------------------


@router.get("/{target_id}/services")
def get_target_services(
    target_id: UUID,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[dict]:
    target = db.query(Target).filter(Target.id == target_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")
    assert_can_read_content(user=user, org_id=user.org_id)
    _assert_can_read_target(target, user)

    results: List[dict] = []
    for ts in target.services:
        svc: Optional[Service] = ts.service
        results.append(
            {
                "id": str(ts.id),
                "target_id": str(target.id),
                "service_id": str(ts.service_id),
                "port": ts.port,
                "metadata_json": ts.metadata_json,
                "service": {
                    "id": str(svc.id) if svc else None,
                    "name": svc.name if svc else None,
                    "protocol": svc.protocol if svc else None,
                    "default_port": svc.default_port if svc else None,
                    "description": svc.description if svc else None,
                }
                if svc
                else None,
            }
        )
    return results


@router.post("/{target_id}/services", response_model=TargetOut)
def add_target_service(
    target_id: UUID,
    payload: TargetServicePayload,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TargetOut:
    target = db.query(Target).filter(Target.id == target_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")
    assert_can_write_content(user=user, org_id=user.org_id)
    _assert_can_write_target(target, user)

    service = db.query(Service).filter(Service.id == payload.service_id).first()
    if not service:
        raise HTTPException(status_code=400, detail="Service not found")

    existing = (
        db.query(TargetService)
        .filter(
            TargetService.target_id == target.id,
            TargetService.service_id == service.id,
            TargetService.port == payload.port,
        )
        .first()
    )

    if existing:
        existing.metadata_json = payload.metadata_json
    else:
        ts = TargetService(
            target_id=target.id,
            service_id=service.id,
            port=payload.port,
            metadata_json=payload.metadata_json,
        )
        db.add(ts)

    db.commit()
    db.refresh(target)
    return target


@router.delete("/{target_id}/services/{target_service_id}")
def delete_target_service(
    target_id: UUID,
    target_service_id: UUID,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    target = db.query(Target).filter(Target.id == target_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")
    assert_can_write_content(user=user, org_id=user.org_id)
    _assert_can_write_target(target, user)

    ts = (
        db.query(TargetService)
        .filter(
            TargetService.id == target_service_id,
            TargetService.target_id == target.id,
        )
        .first()
    )
    if not ts:
        raise HTTPException(status_code=404, detail="TargetService not found")

    db.delete(ts)
    db.commit()
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# 9.4 CVEs
# ---------------------------------------------------------------------------


@router.get("/{target_id}/cves")
def get_target_cves(
    target_id: UUID,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[dict]:
    target = db.query(Target).filter(Target.id == target_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")
    assert_can_read_content(user=user, org_id=user.org_id)
    _assert_can_read_target(target, user)

    results: List[dict] = []
    for tc in target.cves:
        cve: Optional[CVE] = tc.cve
        results.append(
            {
                "id": str(tc.id),
                "target_id": str(target.id),
                "notes": tc.notes,
                "cve": {
                    "id": str(cve.id) if cve else None,
                    "cve_id": cve.cve_id if cve else None,
                    "cvss_score": cve.cvss_score if cve else None,
                    "cvss_vector": cve.cvss_vector if cve else None,
                    "summary": cve.summary if cve else None,
                }
                if cve
                else None,
            }
        )
    return results


@router.post("/{target_id}/cves", response_model=TargetOut)
def add_target_cve(
    target_id: UUID,
    payload: TargetCvePayload,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TargetOut:
    target = db.query(Target).filter(Target.id == target_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")
    assert_can_write_content(user=user, org_id=user.org_id)
    _assert_can_write_target(target, user)

    cve = db.query(CVE).filter(CVE.cve_id == payload.cve_id).first()
    if not cve:
        cve = CVE(
            cve_id=payload.cve_id,
            cvss_score=payload.cvss_score,
            cvss_vector=payload.cvss_vector,
            summary=payload.summary,
        )
        db.add(cve)
        db.flush()

    existing = (
        db.query(TargetCVE)
        .filter(
            TargetCVE.target_id == target.id,
            TargetCVE.cve_id == cve.id,
        )
        .first()
    )
    if existing:
        existing.notes = payload.notes
    else:
        tc = TargetCVE(
            target_id=target.id,
            cve_id=cve.id,
            notes=payload.notes,
        )
        db.add(tc)

    db.commit()
    db.refresh(target)
    return target


@router.delete("/{target_id}/cves/{target_cve_id}")
def delete_target_cve(
    target_id: UUID,
    target_cve_id: UUID,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    target = db.query(Target).filter(Target.id == target_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")
    assert_can_write_content(user=user, org_id=user.org_id)
    _assert_can_write_target(target, user)

    tc = (
        db.query(TargetCVE)
        .filter(
            TargetCVE.id == target_cve_id,
            TargetCVE.target_id == target.id,
        )
        .first()
    )
    if not tc:
        raise HTTPException(status_code=404, detail="TargetCVE not found")

    db.delete(tc)
    db.commit()
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# 9.5 Scoring
# ---------------------------------------------------------------------------


@router.get("/{target_id}/scoring")
def get_target_scoring(
    target_id: UUID,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    target = db.query(Target).filter(Target.id == target_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")
    _assert_can_read_target(target, user)

    scoring = (
        db.query(TargetScoring)
        .filter(TargetScoring.target_id == target.id)
        .first()
    )
    if not scoring:
        raise HTTPException(status_code=404, detail="Scoring not found")

    return {
        "id": str(scoring.id),
        "target_id": str(target.id),
        "enabled": scoring.enabled,
        "base_points": scoring.base_points,
        "first_blood_bonus": scoring.first_blood_bonus,
        "flag_regex": scoring.flag_regex,
        "dynamic_flag_url": scoring.dynamic_flag_url,
        "metadata_json": scoring.metadata_json,
    }


@router.put("/{target_id}/scoring", response_model=TargetOut)
def set_target_scoring(
    target_id: UUID,
    payload: ScoringPayload,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TargetOut:
    target = db.query(Target).filter(Target.id == target_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")
    _assert_can_write_target(target, user)

    scoring = (
        db.query(TargetScoring)
        .filter(TargetScoring.target_id == target.id)
        .first()
    )
    if not scoring:
        scoring = TargetScoring(target_id=target.id)
        db.add(scoring)

    if payload.enabled is not None:
        scoring.enabled = payload.enabled
    if payload.base_points is not None:
        scoring.base_points = payload.base_points
    if payload.first_blood_bonus is not None:
        scoring.first_blood_bonus = payload.first_blood_bonus
    if payload.flag_regex is not None:
        scoring.flag_regex = payload.flag_regex
    if payload.dynamic_flag_url is not None:
        scoring.dynamic_flag_url = payload.dynamic_flag_url
    if payload.metadata_json is not None:
        scoring.metadata_json = payload.metadata_json

    db.commit()
    db.refresh(target)
    return target


# ---------------------------------------------------------------------------
# 9.6 MITRE
# ---------------------------------------------------------------------------


@router.get("/{target_id}/mitre")
def get_target_mitre(
    target_id: UUID,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[dict]:
    target = db.query(Target).filter(Target.id == target_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")
    _assert_can_read_target(target, user)

    rows = (
        db.query(TargetMITRE)
        .filter(TargetMITRE.target_id == target.id)
        .all()
    )

    return [
        {
            "id": str(r.id),
            "target_id": str(target.id),
            "tactic_id": r.tactic_id,
            "technique_id": r.technique_id,
            "subtechnique_id": r.subtechnique_id,
            "notes": r.notes,
        }
        for r in rows
    ]


@router.put("/{target_id}/mitre", response_model=TargetOut)
def set_target_mitre(
    target_id: UUID,
    payload: MitreMappingsPayload,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TargetOut:
    target = db.query(Target).filter(Target.id == target_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")
    _assert_can_write_target(target, user)

    db.query(TargetMITRE).filter(TargetMITRE.target_id == target.id).delete()
    db.flush()

    for m in payload.mappings:
        row = TargetMITRE(
            target_id=target.id,
            tactic_id=m.tactic_id,
            technique_id=m.technique_id,
            subtechnique_id=m.subtechnique_id,
            notes=m.notes,
        )
        db.add(row)

    db.commit()
    db.refresh(target)
    return target


# ---------------------------------------------------------------------------
# 9.7 Proxmox Metadata
# ---------------------------------------------------------------------------


@router.get("/{target_id}/proxmox")
def get_target_proxmox(
    target_id: UUID,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    target = db.query(Target).filter(Target.id == target_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")
    _assert_can_read_target(target, user)

    meta = (
        db.query(ProxmoxTargetMetadata)
        .filter(ProxmoxTargetMetadata.target_id == target.id)
        .first()
    )
    if not meta:
        raise HTTPException(status_code=404, detail="Proxmox metadata not found")

    return {
        "id": str(meta.id),
        "target_id": str(target.id),
        "node_id": str(meta.node_id) if meta.node_id else None,
        "vm_id": meta.vm_id,
        "ct_id": meta.ct_id,
        "os_type": meta.os_type,
        "hostname": meta.hostname,
        "ip_addresses": meta.ip_addresses,
        "tools_status": meta.tools_status,
        "tools_version": meta.tools_version,
        "cpu_count": meta.cpu_count,
        "ram_mb": meta.ram_mb,
        "disk_gb": meta.disk_gb,
        "last_refresh": meta.last_refresh.isoformat() if meta.last_refresh else None,
    }


@router.post("/{target_id}/proxmox/refresh", response_model=TargetOut)
def refresh_target_proxmox(
    target_id: UUID,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TargetOut:
    """
    Stub implementation for now.
    Future: call Proxmox API + QEMU guest agent to refresh details.
    """
    target = db.query(Target).filter(Target.id == target_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")
    _assert_can_write_target(target, user)

    # TODO: implement real refresh logic
    db.commit()
    db.refresh(target)
    return target


# ---------------------------------------------------------------------------
# 9.8 ICS / OT Metadata
# ---------------------------------------------------------------------------


@router.get("/{target_id}/ics")
def get_target_ics(
    target_id: UUID,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    target = db.query(Target).filter(Target.id == target_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")
    _assert_can_read_target(target, user)

    meta = (
        db.query(ICSTargetMetadata)
        .filter(ICSTargetMetadata.target_id == target.id)
        .first()
    )
    if not meta:
        raise HTTPException(status_code=404, detail="ICS metadata not found")

    return {
        "id": str(meta.id),
        "target_id": str(target.id),
        "ics_type": meta.ics_type,
        "address": meta.address,
        "unit_id": meta.unit_id,
        "register_address": meta.register,  # DB column is still likely `register`
        "data_type": meta.data_type,
        "metadata_json": meta.metadata_json,
    }


@router.put("/{target_id}/ics", response_model=TargetOut)
def set_target_ics(
    target_id: UUID,
    payload: IcsPayload,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TargetOut:
    target = db.query(Target).filter(Target.id == target_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")
    _assert_can_write_target(target, user)

    meta = (
        db.query(ICSTargetMetadata)
        .filter(ICSTargetMetadata.target_id == target.id)
        .first()
    )
    if not meta:
        meta = ICSTargetMetadata(target_id=target.id)
        db.add(meta)

    meta.ics_type = payload.ics_type
    meta.address = payload.address
    meta.unit_id = payload.unit_id
    meta.register = payload.register_address
    meta.data_type = payload.data_type
    meta.metadata_json = payload.metadata_json

    db.commit()
    db.refresh(target)
    return target
