from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.enums import RoleType
from app.models.organization import Organization


def make_user(role: RoleType, org_id=None) -> SimpleNamespace:
    """Duck-typed authenticated user (routes read .role and .org_id)."""
    return SimpleNamespace(id=uuid4(), role=role, org_id=org_id)


def make_org(db: Session) -> Organization:
    org = Organization(name=f"Org-{uuid4().hex[:8]}")
    db.add(org)
    db.flush()
    return org


NODE_BODY = {
    "name": "test-node",
    "ip_address": "10.0.0.5",
    "api_url": "https://10.0.0.5:8006/api2/json",
    "username": "root@pam",
    "password": "not-a-real-password",
}


def make_node(db: Session, name: str = "inv-node"):
    from sqlalchemy import text

    return db.execute(
        text(
            "INSERT INTO forgerange.proxmox_nodes"
            " (name, ip_address, api_url, username, password_encrypted)"
            " VALUES (:n, '10.0.0.9', 'https://10.0.0.9:8006/api2/json', 'root@pam', 'x')"
            " RETURNING id"
        ),
        {"n": name},
    ).scalar_one()


def make_vm(db: Session, node_id, vm_id: int = 900, name: str = "fr-test-vm"):
    from sqlalchemy import text

    return db.execute(
        text(
            "INSERT INTO forgerange.proxmox_vms (node_id, vm_id, vm_type, name, role, is_managed)"
            " VALUES (:n, :v, 'qemu', :name, 'target', true) RETURNING id"
        ),
        {"n": node_id, "v": vm_id, "name": name},
    ).scalar_one()


def make_bridge(db: Session, node_id, name: str, state="available", session_id=None):
    from sqlalchemy import text

    return db.execute(
        text(
            "INSERT INTO forgerange.network_bridges"
            " (proxmox_node_id, name, state, allocated_session_id)"
            " VALUES (:n, :name, :s, :sid) RETURNING id"
        ),
        {"n": node_id, "name": name, "s": state, "sid": session_id},
    ).scalar_one()


def make_session(db: Session, state: str = "running", node_id=None):
    """A real experience_sessions row (no ORM model for it)."""
    from sqlalchemy import text
    from app.models.enums import ExperienceMode
    from app.models.experience import Experience
    from app.models.participant import Participant

    exp = Experience(
        name=f"Exp-{uuid4().hex[:8]}", mode=ExperienceMode.learn, lifecycle_state="draft"
    )
    db.add(exp)
    part = Participant(type="user")
    db.add(part)
    db.flush()
    return db.execute(
        text(
            "INSERT INTO forgerange.experience_sessions"
            " (experience_id, participant_id, state, proxmox_node_id)"
            " VALUES (:e, :p, :s, :n) RETURNING id"
        ),
        {"e": exp.id, "p": part.id, "s": state, "n": node_id},
    ).scalar_one()


def allocate_vm(db: Session, session_id, vm_row_id):
    from sqlalchemy import text

    db.execute(
        text(
            "INSERT INTO forgerange.session_vm_allocations"
            " (session_id, proxmox_vm_id, role, template_name, bridge_name, provision_state)"
            " VALUES (:s, :v, 'target', 't', 'b', 'running')"
        ),
        {"s": session_id, "v": vm_row_id},
    )
    db.flush()
