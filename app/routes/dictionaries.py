# app/routes/dictionaries.py

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from typing import List, Optional

from sqlalchemy.orm import Session

from app.db import get_db
from app.models.industry import Industry
from app.models.service import Service

router = APIRouter(prefix="/api/dictionaries", tags=["Dictionaries"])


# ---------------------------------------------------------
# Pydantic models for dictionary responses
# ---------------------------------------------------------
class DictionaryItem(BaseModel):
    id: str
    label: str
    description: Optional[str] = None


class MitreTechniqueItem(DictionaryItem):
    tactic_id: Optional[str] = None


class MitreSubtechniqueItem(DictionaryItem):
    technique_id: Optional[str] = None


# ---------------------------------------------------------
# Static target-type dictionary (HYBRID: static here)
# ---------------------------------------------------------
TARGET_TYPES: List[DictionaryItem] = [
    DictionaryItem(
        id="vm",
        label="Virtual Machine",
        description="QEMU/KVM VM instance running in Proxmox.",
    ),
    DictionaryItem(
        id="container",
        label="Container",
        description="LXC or other containerized workload.",
    ),
    DictionaryItem(
        id="ics",
        label="ICS Device",
        description="PLC, RTU, or SCADA endpoint mapped to the city.",
    ),
    DictionaryItem(
        id="sensor",
        label="Sensor / IoT",
        description="Physical sensor, GPIO, or microcontroller device.",
    ),
    DictionaryItem(
        id="service",
        label="Service",
        description="Network-exposed service acting as a target surface.",
    ),
    DictionaryItem(
        id="api",
        label="API Endpoint",
        description="Logical/web API endpoint as an abstract target.",
    ),
]


@router.get("/target-types", response_model=List[DictionaryItem])
def get_target_types() -> List[DictionaryItem]:
    """
    Static list of canonical target types (UTM core).
    """
    return TARGET_TYPES


# ---------------------------------------------------------
# Dreyfus levels – static (DB CHECK-constrained, 5 fixed stages)
# ---------------------------------------------------------
DREYFUS_LEVELS: List[DictionaryItem] = [
    DictionaryItem(id="novice", label="Novice"),
    DictionaryItem(id="advanced_beginner", label="Advanced Beginner"),
    DictionaryItem(id="competent", label="Competent"),
    DictionaryItem(id="proficient", label="Proficient"),
    DictionaryItem(id="expert", label="Expert"),
]


@router.get("/dreyfus-levels", response_model=List[DictionaryItem])
def get_dreyfus_levels() -> List[DictionaryItem]:
    """
    Static list of the 5 Dreyfus skill-acquisition stages, matching
    anchor_context_requirements' DB CHECK constraint and
    app/services/skill_evaluator.py's DREYFUS_ORDER.
    """
    return DREYFUS_LEVELS


# ---------------------------------------------------------
# Sensor types – static (DB CHECK-constrained, 6 fixed classes)
# ---------------------------------------------------------
SENSOR_TYPES: List[DictionaryItem] = [
    DictionaryItem(id="hypervisor", label="Hypervisor Sensor"),
    DictionaryItem(id="network", label="Network Sensor"),
    DictionaryItem(id="host", label="Host Sensor"),
    DictionaryItem(id="ids", label="IDS / Network Intrusion Detection"),
    DictionaryItem(id="physical", label="Physical Sensor"),
    DictionaryItem(id="custom", label="Custom Sensor"),
]


@router.get("/sensor-types", response_model=List[DictionaryItem])
def get_sensor_types() -> List[DictionaryItem]:
    """
    Static list of the 6 sensor types, matching the sensors_type_check
    DB CHECK constraint exactly.
    """
    return SENSOR_TYPES


# ---------------------------------------------------------
# Sensor dimension-support roles – static (DB CHECK-constrained, 3 values)
# ---------------------------------------------------------
SENSOR_DIMENSION_ROLES: List[DictionaryItem] = [
    DictionaryItem(id="primary", label="Primary"),
    DictionaryItem(id="secondary", label="Secondary"),
    DictionaryItem(id="augmenting", label="Augmenting"),
]


@router.get("/sensor-dimension-roles", response_model=List[DictionaryItem])
def get_sensor_dimension_roles() -> List[DictionaryItem]:
    """
    Static list of the 3 sensor-dimension-support roles, matching the
    sensor_dimension_role_check DB CHECK constraint exactly.
    """
    return SENSOR_DIMENSION_ROLES


# ---------------------------------------------------------
# Industries – from DB (HYBRID: DB-backed)
# ---------------------------------------------------------
@router.get("/industries", response_model=List[DictionaryItem])
def get_industries(db: Session = Depends(get_db)) -> List[DictionaryItem]:
    """
    Return the industries / critical infrastructure sectors.

    Assumes `industries` table is pre-populated (16 CI sectors).
    """
    rows = db.query(Industry).order_by(Industry.name).all()
    items: List[DictionaryItem] = []
    for row in rows:
        # Be defensive in case some optional fields are missing
        desc = getattr(row, "description", None)
        items.append(
            DictionaryItem(
                id=str(row.id),
                label=row.name,
                description=desc,
            )
        )
    return items


# ---------------------------------------------------------
# Services – from DB (HYBRID: DB-backed)
# ---------------------------------------------------------
@router.get("/services", response_model=List[DictionaryItem])
def get_services(db: Session = Depends(get_db)) -> List[DictionaryItem]:
    """
    Return the known service catalog entries.
    """
    rows = db.query(Service).order_by(Service.name).all()
    items: List[DictionaryItem] = []
    for row in rows:
        desc = getattr(row, "description", None)
        items.append(
            DictionaryItem(
                id=str(row.id),
                label=row.name,
                description=desc,
            )
        )
    return items


# ---------------------------------------------------------
# MITRE ATT&CK – stubbed static (HYBRID: file/JSON later)
# ---------------------------------------------------------
MITRE_TACTICS: List[DictionaryItem] = [
    DictionaryItem(
        id="TA0001",
        label="Initial Access",
        description="Techniques that use various entry vectors to gain initial foothold.",
    ),
    DictionaryItem(
        id="TA0002",
        label="Execution",
        description="Techniques that result in adversary-controlled code running on a system.",
    ),
    DictionaryItem(
        id="TA0003",
        label="Persistence",
        description="Techniques that maintain foothold across restarts/creds changes.",
    ),
]

MITRE_TECHNIQUES: List[MitreTechniqueItem] = [
    MitreTechniqueItem(
        id="T1190",
        tactic_id="TA0001",
        label="Exploit Public-Facing Application",
        description="Exploitation of a weakness in an Internet-facing system.",
    ),
    MitreTechniqueItem(
        id="T1059",
        tactic_id="TA0002",
        label="Command and Scripting Interpreter",
        description="Use of shells or scripting languages to execute commands.",
    ),
]

MITRE_SUBTECHNIQUES: List[MitreSubtechniqueItem] = [
    MitreSubtechniqueItem(
        id="T1059.001",
        technique_id="T1059",
        label="PowerShell",
        description="Execution of PowerShell commands and scripts.",
    ),
    MitreSubtechniqueItem(
        id="T1059.003",
        technique_id="T1059",
        label="Windows Command Shell",
        description="Use of cmd.exe and batch scripts.",
    ),
]


@router.get("/mitre/tactics", response_model=List[DictionaryItem])
def get_mitre_tactics() -> List[DictionaryItem]:
    """
    Return a (currently stubbed) list of MITRE ATT&CK tactics.
    """
    return MITRE_TACTICS


@router.get("/mitre/techniques", response_model=List[MitreTechniqueItem])
def get_mitre_techniques(tactic_id: Optional[str] = None) -> List[MitreTechniqueItem]:
    """
    Return MITRE ATT&CK techniques, optionally filtered by tactic_id.
    """
    if tactic_id:
        return [t for t in MITRE_TECHNIQUES if t.tactic_id == tactic_id]
    return MITRE_TECHNIQUES


@router.get("/mitre/subtechniques", response_model=List[MitreSubtechniqueItem])
def get_mitre_subtechniques(
    technique_id: Optional[str] = None,
) -> List[MitreSubtechniqueItem]:
    """
    Return MITRE ATT&CK subtechniques, optionally filtered by technique_id.
    """
    if technique_id:
        return [s for s in MITRE_SUBTECHNIQUES if s.technique_id == technique_id]
    return MITRE_SUBTECHNIQUES
