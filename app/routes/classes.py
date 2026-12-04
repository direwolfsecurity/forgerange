# app/routes/classes.py
#
# Classes (migration 018): school -> class -> team -> player.
#
# Who may do what:
#   - see the school's classes: anyone with teams:read in that school
#     (instructors, admins), and the platform admin
#   - make a class: teams:write in the school; the maker becomes its
#     instructor (a platform admin does not, unless they add themselves)
#   - change a class, its people or its teams: the platform admin, or an
#     instructor assigned to that class
#   - a student sees their own classes at /api/me/classes
# A team belongs to at most one class. A student may be in several.
# Putting a team in a class makes its players students of the class (and a
# player who later joins that team too). Taking a team out keeps them: they
# may be in the class for other reasons, so remove them by hand.

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.core.policies import assert_can_read_teams, assert_can_write_teams
from app.core.security import get_current_user
from app.db import get_db
from app.models import Organization, Team, TeamMember, User
from app.models.enums import RoleType
from app.models.school_class import ClassMember, SchoolClass
from app.schemas.classes import (
    CandidateTeamOut,
    ClassCandidatesOut,
    ClassCreate,
    ClassDetailOut,
    ClassMembersIn,
    ClassOut,
    ClassTeamOut,
    ClassTeamsIn,
    ClassUpdate,
    MyClassOut,
    PersonOut,
)
from app.services.team_equipment import is_platform_admin
from app.core.orgs import single_org_id

router = APIRouter(tags=["Classes"])

# Roles that may be a class's instructor.
TEACHING_ROLES = {RoleType.instructor, RoleType.admin, RoleType.super_admin}


# ------------------------------------------------------------ helpers

def _role(user) -> str:
    role = getattr(user, "role", None)
    return role.value if hasattr(role, "value") else str(role)


def _when(klass: SchoolClass, today: date | None = None) -> str:
    today = today or date.today()
    if klass.start_date is None and klass.end_date is None:
        return "undated"
    if klass.start_date and today < klass.start_date:
        return "upcoming"
    if klass.end_date and today > klass.end_date:
        return "past"
    return "current"


def _get_or_404(db: Session, class_id: UUID) -> SchoolClass:
    klass = db.get(SchoolClass, class_id)
    if klass is None:
        raise HTTPException(status_code=404, detail="Class not found")
    return klass


def _members(db: Session, klass: SchoolClass) -> list[tuple[ClassMember, User]]:
    return (
        db.query(ClassMember, User)
        .join(User, User.id == ClassMember.user_id)
        .filter(ClassMember.class_id == klass.id)
        .order_by(User.username.asc())
        .all()
    )


def is_class_instructor(db: Session, user, klass: SchoolClass) -> bool:
    return (
        db.query(ClassMember)
        .filter(
            ClassMember.class_id == klass.id,
            ClassMember.user_id == user.id,
            ClassMember.role == "instructor",
        )
        .first()
        is not None
    )


def can_manage_class(db: Session, user, klass: SchoolClass) -> bool:
    """The platform admin, or an instructor assigned to this class."""
    if is_platform_admin(user):
        return True
    if getattr(user, "org_id", None) != klass.org_id:
        return False
    return is_class_instructor(db, user, klass)



def enroll_team_players(db: Session, klass: SchoolClass, team_ids: list[UUID]) -> int:
    """Make every player on these teams a student of the class.
    People already in the class (as student or instructor) are left as they
    are, and so are teachers on a team. Returns how many were added."""
    if not team_ids:
        return 0
    rows = (
        db.query(User)
        .join(TeamMember, TeamMember.user_id == User.id)
        .filter(TeamMember.team_id.in_(team_ids))
        .all()
    )
    already = {
        m.user_id for m in db.query(ClassMember).filter(ClassMember.class_id == klass.id).all()
    }
    added = 0
    for person in rows:
        if person.id in already or person.role in TEACHING_ROLES:
            continue
        if person.org_id != klass.org_id:
            continue
        db.add(ClassMember(class_id=klass.id, user_id=person.id, role="student"))
        already.add(person.id)
        added += 1
    db.flush()
    return added


def _assert_can_read(user, klass: SchoolClass) -> None:
    if is_platform_admin(user):
        return
    if getattr(user, "org_id", None) != klass.org_id:
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    assert_can_read_teams(user=user, org_id=klass.org_id)


def _assert_can_manage(db: Session, user, klass: SchoolClass) -> None:
    if not can_manage_class(db, user, klass):
        raise HTTPException(
            status_code=403,
            detail="Only this class's instructors or a super admin can change it",
        )


def _person(u: User) -> PersonOut:
    return PersonOut(id=u.id, username=u.username, role=_role(u), avatar_url=u.avatar_url)


def _class_out(db: Session, user, klass: SchoolClass) -> ClassOut:
    rows = _members(db, klass)
    team_count = db.query(Team).filter(Team.class_id == klass.id).count()
    return ClassOut(
        id=klass.id,
        org_id=klass.org_id,
        name=klass.name,
        start_date=klass.start_date,
        end_date=klass.end_date,
        notes=klass.notes,
        created_at=klass.created_at,
        when=_when(klass),
        instructors=[u.username for m, u in rows if m.role == "instructor"],
        student_count=sum(1 for m, _ in rows if m.role == "student"),
        team_count=team_count,
        can_manage=can_manage_class(db, user, klass),
    )


def _detail_out(db: Session, user, klass: SchoolClass) -> ClassDetailOut:
    rows = _members(db, klass)
    teams = db.query(Team).filter(Team.class_id == klass.id).order_by(Team.name.asc()).all()
    base = _class_out(db, user, klass)
    return ClassDetailOut(
        **base.model_dump(),
        instructor_people=[_person(u) for m, u in rows if m.role == "instructor"],
        students=[_person(u) for m, u in rows if m.role == "student"],
        teams=[ClassTeamOut(id=t.id, name=t.name) for t in teams],
    )


def _target_org(db: Session, user, requested: UUID | None) -> UUID:
    if is_platform_admin(user):
        org_id = requested or single_org_id() or getattr(user, "org_id", None)
        if org_id is None:
            raise HTTPException(status_code=422, detail="Choose the school (org_id)")
    else:
        org_id = getattr(user, "org_id", None)
        if org_id is None or (requested and requested != org_id):
            raise HTTPException(status_code=403, detail="Insufficient privileges")
        assert_can_write_teams(user=user, org_id=org_id)
    if db.get(Organization, org_id) is None:
        raise HTTPException(status_code=422, detail="Unknown school")
    return org_id


def _assert_name_free(db: Session, org_id: UUID, name: str, me: UUID | None = None) -> None:
    clash = (
        db.query(SchoolClass)
        .filter(SchoolClass.org_id == org_id, SchoolClass.name == name)
        .first()
    )
    if clash is not None and clash.id != me:
        raise HTTPException(status_code=409, detail=f"This school already has a class named {name!r}")


# ------------------------------------------------------------ classes

@router.get("/api/classes", response_model=list[ClassOut])
def list_classes(user=Depends(get_current_user), db: Session = Depends(get_db)):
    query = db.query(SchoolClass)
    if not is_platform_admin(user):
        org_id = getattr(user, "org_id", None)
        if org_id is None:
            raise HTTPException(status_code=403, detail="Insufficient privileges")
        assert_can_read_teams(user=user, org_id=org_id)
        query = query.filter(SchoolClass.org_id == org_id)
    classes = query.all()
    order = {"current": 0, "upcoming": 1, "undated": 2, "past": 3}
    classes.sort(key=lambda c: (order[_when(c)], c.name.lower()))
    return [_class_out(db, user, c) for c in classes]


@router.post("/api/classes", response_model=ClassDetailOut, status_code=status.HTTP_201_CREATED)
def create_class(body: ClassCreate, user=Depends(get_current_user), db: Session = Depends(get_db)):
    org_id = _target_org(db, user, body.org_id)
    _assert_name_free(db, org_id, body.name)
    klass = SchoolClass(
        org_id=org_id,
        name=body.name,
        start_date=body.start_date,
        end_date=body.end_date,
        notes=body.notes,
    )
    db.add(klass)
    db.flush()
    if not is_platform_admin(user):
        db.add(ClassMember(class_id=klass.id, user_id=user.id, role="instructor"))
    db.commit()
    db.refresh(klass)
    return _detail_out(db, user, klass)


@router.get("/api/classes/{class_id}", response_model=ClassDetailOut)
def get_class(class_id: UUID, user=Depends(get_current_user), db: Session = Depends(get_db)):
    klass = _get_or_404(db, class_id)
    _assert_can_read(user, klass)
    return _detail_out(db, user, klass)


@router.put("/api/classes/{class_id}", response_model=ClassDetailOut)
def update_class(
    class_id: UUID,
    body: ClassUpdate,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    klass = _get_or_404(db, class_id)
    _assert_can_manage(db, user, klass)
    changes = body.model_dump(exclude_unset=True)
    if "name" in changes and changes["name"] is None:
        raise HTTPException(status_code=422, detail="a class needs a name")
    if "notes" in changes and changes["notes"] is None:
        changes["notes"] = ""
    if changes.get("name"):
        _assert_name_free(db, klass.org_id, changes["name"], klass.id)
    start = changes.get("start_date", klass.start_date)
    end = changes.get("end_date", klass.end_date)
    if start and end and end < start:
        raise HTTPException(status_code=422, detail="the end date is before the start date")
    for key, value in changes.items():
        setattr(klass, key, value)
    db.commit()
    db.refresh(klass)
    return _detail_out(db, user, klass)


@router.delete("/api/classes/{class_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_class(class_id: UUID, user=Depends(get_current_user), db: Session = Depends(get_db)):
    """Deletes the class only. Its teams and players stay (teams leave the class)."""
    klass = _get_or_404(db, class_id)
    _assert_can_manage(db, user, klass)
    db.query(Team).filter(Team.class_id == klass.id).update({Team.class_id: None})
    db.delete(klass)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------ people and teams

@router.get("/api/classes/{class_id}/candidates", response_model=ClassCandidatesOut)
def class_candidates(class_id: UUID, user=Depends(get_current_user), db: Session = Depends(get_db)):
    """Everyone and every team in the class's school, for the pickers."""
    klass = _get_or_404(db, class_id)
    _assert_can_manage(db, user, klass)
    people = (
        db.query(User)
        .filter(User.org_id == klass.org_id)
        .order_by(User.username.asc())
        .all()
    )
    names = {c.id: c.name for c in db.query(SchoolClass).filter(SchoolClass.org_id == klass.org_id)}
    teams = db.query(Team).filter(Team.org_id == klass.org_id).order_by(Team.name.asc()).all()
    return ClassCandidatesOut(
        people=[_person(u) for u in people],
        teams=[
            CandidateTeamOut(id=t.id, name=t.name, class_id=t.class_id, class_name=names.get(t.class_id))
            for t in teams
        ],
    )


@router.put("/api/classes/{class_id}/members", response_model=ClassDetailOut)
def set_class_members(
    class_id: UUID,
    body: ClassMembersIn,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    klass = _get_or_404(db, class_id)
    _assert_can_manage(db, user, klass)

    students = list(dict.fromkeys(body.students))
    instructors = list(dict.fromkeys(body.instructors))
    if set(students) & set(instructors):
        raise HTTPException(status_code=422, detail="Someone is listed as both student and instructor")

    wanted = {u.id: u for u in db.query(User).filter(User.id.in_(students + instructors)).all()}
    for uid in students + instructors:
        person = wanted.get(uid)
        if person is None:
            raise HTTPException(status_code=422, detail=f"Unknown user {uid}")
        if person.org_id != klass.org_id and not (
            uid in instructors and person.role == RoleType.super_admin
        ):
            raise HTTPException(status_code=422, detail=f"{person.username} is not in this school")
    for uid in instructors:
        if wanted[uid].role not in TEACHING_ROLES:
            raise HTTPException(
                status_code=422,
                detail=f"{wanted[uid].username} is a {_role(wanted[uid])}, not an instructor",
            )

    # An instructor may not take themselves out: they would lose the class.
    if not is_platform_admin(user) and user.id not in instructors:
        raise HTTPException(
            status_code=409,
            detail="You can't remove yourself as instructor. Ask another instructor or a super admin.",
        )

    db.query(ClassMember).filter(ClassMember.class_id == klass.id).delete()
    for uid in instructors:
        db.add(ClassMember(class_id=klass.id, user_id=uid, role="instructor"))
    for uid in students:
        db.add(ClassMember(class_id=klass.id, user_id=uid, role="student"))
    db.commit()
    return _detail_out(db, user, klass)


@router.put("/api/classes/{class_id}/teams", response_model=ClassDetailOut)
def set_class_teams(
    class_id: UUID,
    body: ClassTeamsIn,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """A team is in one class at most. Taking a team from another class needs
    the right to change that class too."""
    klass = _get_or_404(db, class_id)
    _assert_can_manage(db, user, klass)

    wanted_ids = list(dict.fromkeys(body.team_ids))
    teams = {t.id: t for t in db.query(Team).filter(Team.id.in_(wanted_ids)).all()}
    for tid in wanted_ids:
        team = teams.get(tid)
        if team is None:
            raise HTTPException(status_code=422, detail=f"Unknown team {tid}")
        if team.org_id != klass.org_id:
            raise HTTPException(status_code=422, detail=f"Team {team.name} is not in this school")
        if team.class_id and team.class_id != klass.id:
            other = db.get(SchoolClass, team.class_id)
            if other is not None and not can_manage_class(db, user, other):
                raise HTTPException(
                    status_code=409,
                    detail=f"Team {team.name} is in class {other.name}, which you can't change",
                )

    db.query(Team).filter(Team.class_id == klass.id, Team.id.notin_(wanted_ids)).update(
        {Team.class_id: None}, synchronize_session=False
    )
    for team in teams.values():
        team.class_id = klass.id
    db.flush()
    enroll_team_players(db, klass, wanted_ids)
    db.commit()
    return _detail_out(db, user, klass)


# ------------------------------------------------------------ my classes

@router.get("/api/me/classes", response_model=list[MyClassOut])
def my_classes(user=Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(ClassMember, SchoolClass)
        .join(SchoolClass, SchoolClass.id == ClassMember.class_id)
        .filter(ClassMember.user_id == user.id)
        .all()
    )
    out = []
    for member, klass in rows:
        instructors = [u.username for m, u in _members(db, klass) if m.role == "instructor"]
        out.append(MyClassOut(
            id=klass.id,
            name=klass.name,
            start_date=klass.start_date,
            end_date=klass.end_date,
            when=_when(klass),
            my_role=member.role,
            instructors=instructors,
        ))
    order = {"current": 0, "upcoming": 1, "undated": 2, "past": 3}
    out.sort(key=lambda c: (order[c.when], c.name.lower()))
    return out
