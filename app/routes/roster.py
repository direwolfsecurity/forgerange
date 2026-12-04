# app/routes/roster.py
#
# Make player logins from a class roster, and give a player a new setup code.
#
# Aliases only: the roster has no real names. Each new player gets a one-time
# setup code, shown once. They log in with alias + setup code and must then
# choose their own password before anything else works (see
# must_change_password in app/core/security.py).

from __future__ import annotations

import csv
import io
import re
import secrets
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.orgs import single_org_id
from app.core.policies import assert_can_write_directory, assert_can_write_teams
from app.core.security import get_current_user, hash_password
from app.db import get_db
from app.models import Organization, RoleType, Team, TeamMember, User
from app.schemas.roster import RosterIn, RosterOut, RosterRowOut, SetupCodeOut
from app.services.team_equipment import is_platform_admin
from app.services.avatars import clear_avatar
from app.models.school_class import ClassMember, SchoolClass
from app.routes.classes import can_manage_class, enroll_team_players

router = APIRouter(prefix="/api/users", tags=["Users"])

ALIAS_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,31}$")
ROSTER_ROLES = {"player", "observer", "instructor"}
# No 0/o, 1/l/i: setup codes are read off paper.
CODE_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"


def new_setup_code() -> str:
    groups = ["".join(secrets.choice(CODE_ALPHABET) for _ in range(4)) for _ in range(3)]
    return "-".join(groups)


def _target_org(db: Session, user, requested: UUID | None) -> UUID:
    if is_platform_admin(user):
        org_id = requested or single_org_id() or getattr(user, "org_id", None)
        if org_id is None:
            raise HTTPException(status_code=422, detail="Choose the organization (org_id)")
    else:
        org_id = getattr(user, "org_id", None)
        if org_id is None or (requested and requested != org_id):
            raise HTTPException(status_code=403, detail="Insufficient privileges")
    assert_can_write_directory(user=user, org_id=org_id)
    if db.get(Organization, org_id) is None:
        raise HTTPException(status_code=422, detail="Unknown organization")
    return org_id


def _parse(text: str) -> list[tuple[int, dict]]:
    lines = text.lstrip("﻿").splitlines()
    kept = [
        (n, ln) for n, ln in enumerate(lines, start=1)
        if ln.strip() and not ln.lstrip().startswith("#")
    ]
    reader = csv.DictReader(io.StringIO("\n".join(ln for _, ln in kept)))
    header = [h.strip().lower() for h in (reader.fieldnames or [])]
    if "alias" not in header:
        raise HTTPException(status_code=422, detail="the header row needs an alias column")
    unknown = [h for h in header if h and h not in ("alias", "team", "role", "class")]
    if unknown:
        raise HTTPException(
            status_code=422,
            detail="unknown columns: " + ", ".join(unknown) + " (aliases only: no names or emails)",
        )
    reader.fieldnames = header
    rows = []
    for raw in reader:
        values = {k: (v or "").strip() for k, v in raw.items() if k}
        if any(values.values()):
            rows.append((kept[reader.line_num - 1][0], values))
    return rows


def _add_to_class(db: Session, klass: SchoolClass, person: User, role: str) -> None:
    """Add a roster row's person to its class (instructors teach it)."""
    if db.get(ClassMember, (klass.id, person.id)) is not None:
        return
    as_role = "instructor" if role == "instructor" else "student"
    db.add(ClassMember(class_id=klass.id, user_id=person.id, role=as_role))
    db.flush()


@router.post("/roster", response_model=RosterOut)
def import_roster(
    body: RosterIn, db: Session = Depends(get_db), user=Depends(get_current_user)
):
    """Preview (apply=false) or make the logins. Any error row blocks the
    whole import. Existing aliases are left alone."""
    org_id = _target_org(db, user, body.org_id)
    parsed = _parse(body.csv)
    if not parsed:
        raise HTTPException(status_code=422, detail="the file has no rows")

    org_teams = {t.name.lower(): t for t in db.query(Team).filter(Team.org_id == org_id).all()}
    org_classes = {
        c.name.lower(): c for c in db.query(SchoolClass).filter(SchoolClass.org_id == org_id).all()
    }
    class_names = {c.id: c.name for c in org_classes.values()}
    # A new team named in the file goes into the class of its first row.
    team_class: dict[str, str] = {}
    out: list[RosterRowOut] = []
    seen: set[str] = set()
    for line, values in parsed:
        alias = values.get("alias", "").lower()
        team = values.get("team") or None
        role = (values.get("role") or "player").lower()
        class_name = values.get("class") or None
        klass = org_classes.get(class_name.lower()) if class_name else None
        row = RosterRowOut(
            line=line, alias=alias, team=team, role=role,
            class_name=klass.name if klass else class_name, result="new",
        )
        existing_team = org_teams.get(team.lower()) if team else None
        if not ALIAS_RE.match(alias):
            row.result, row.message = "error", "alias: 2-32 lowercase letters, numbers, dot, dash, underscore"
        elif alias in seen:
            row.result, row.message = "error", "this alias is in the file twice"
        elif role not in ROSTER_ROLES:
            row.result, row.message = "error", "role must be player, observer or instructor"
        elif team and len(team) > 60:
            row.result, row.message = "error", "team name is too long"
        elif class_name and klass is None:
            row.result, row.message = "error", f"no class named {class_name!r} in this school: make it on the Classes page first"
        elif klass is not None and not can_manage_class(db, user, klass):
            row.result, row.message = "error", f"only {klass.name}'s instructors or a super admin can add people to it"
        elif (
            klass is not None and existing_team is not None
            and existing_team.class_id not in (None, klass.id)
        ):
            row.result, row.message = "error", (
                f"team {existing_team.name} is in class {class_names.get(existing_team.class_id, '?')}"
            )
        elif klass is not None and team and existing_team is None and team_class.get(team.lower(), klass.name) != klass.name:
            row.result, row.message = "error", f"team {team} is put in two different classes in this file"
        elif db.query(User).filter(User.username == alias).first():
            row.result, row.message = "exists", (
                f"already a login: left alone, added to {klass.name}" if klass else "already a login: left alone"
            )
        if klass is not None and team and existing_team is None and row.result != "error":
            team_class.setdefault(team.lower(), klass.name)
        seen.add(alias)
        out.append(row)

    new_teams = sorted(
        {r.team for r in out if r.result == "new" and r.team and r.team.lower() not in org_teams}
    )
    has_errors = any(r.result == "error" for r in out)
    apply = body.apply and not has_errors
    if apply:
        for name in new_teams:
            owner = org_classes.get(team_class.get(name.lower(), "").lower())
            team = Team(name=name, org_id=org_id, class_id=owner.id if owner else None)
            db.add(team)
            db.flush()
            org_teams[name.lower()] = team
        for r in out:
            if r.result == "exists" and r.class_name:
                existing = db.query(User).filter(User.username == r.alias).first()
                _add_to_class(db, org_classes[r.class_name.lower()], existing, r.role)
            if r.result != "new":
                continue
            code = new_setup_code()
            player = User(
                username=r.alias,
                password_hash=hash_password(code),
                role=RoleType(r.role),
                platform_roles=[r.role],
                org_id=org_id,
                must_change_password=True,
            )
            db.add(player)
            db.flush()
            if r.team:
                db.add(TeamMember(team_id=org_teams[r.team.lower()].id, user_id=player.id))
            if r.class_name:
                klass = org_classes[r.class_name.lower()]
                _add_to_class(db, klass, player, r.role)
                team = org_teams.get(r.team.lower()) if r.team else None
                if team is not None and team.class_id is None:
                    team.class_id = klass.id
            r.setup_code = code
        # Players placed on a team that is in a class become its students.
        db.flush()
        named = {r.team.lower() for r in out if r.team and r.result == "new"}
        for team in (org_teams[n] for n in named if n in org_teams):
            if team.class_id is not None:
                owner = db.get(SchoolClass, team.class_id)
                if owner is not None:
                    enroll_team_players(db, owner, [team.id])
        db.commit()
    return RosterOut(applied=apply, rows=out, teams_created=new_teams)


@router.post("/{user_id}/setup-code", response_model=SetupCodeOut)
def reset_setup_code(
    user_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)
):
    """Forgotten password: give the player a new one-time setup code. Their
    old password stops working, and they choose a new one at next login."""
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    if not is_platform_admin(user):
        if target.org_id is None or target.org_id != getattr(user, "org_id", None):
            raise HTTPException(status_code=403, detail="Insufficient privileges")
        assert_can_write_directory(user=user, org_id=target.org_id)
        if target.role in (RoleType.admin, RoleType.super_admin):
            raise HTTPException(status_code=403, detail="Insufficient privileges")
    code = new_setup_code()
    target.password_hash = hash_password(code)
    target.must_change_password = True
    db.commit()
    return SetupCodeOut(username=target.username, setup_code=code)


@router.delete("/{user_id}/avatar", status_code=status.HTTP_204_NO_CONTENT)
def remove_user_avatar(
    user_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)
):
    """Take down a player's picture (a moderation button). Instructors can, as
    well as admins: anyone who manages teams (teams:write) in the same org."""
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    if not is_platform_admin(user):
        if target.org_id is None or target.org_id != getattr(user, "org_id", None):
            raise HTTPException(status_code=403, detail="Insufficient privileges")
        assert_can_write_teams(user=user, org_id=target.org_id)
    clear_avatar(target)
    db.commit()
