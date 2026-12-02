# app/routes/me.py
#
# A logged-in person's own account: their team(s) with the range equipment
# each team has, and changing their own password. Players reach these from
# the student network, so nothing here shows anyone else's details beyond
# teammates' usernames.

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import get_current_user, hash_password, verify_password
from app.db import get_db
from app.models import Team, TeamMember, User
from app.routes.team_equipment import team_equipment
from app.schemas.me import PasswordChangeIn
from app.schemas.team_equipment import MyTeamOut

router = APIRouter(prefix="/api/me", tags=["Me"])


@router.get("/teams", response_model=list[MyTeamOut])
def my_teams(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    teams = (
        db.query(Team)
        .join(TeamMember, TeamMember.team_id == Team.id)
        .filter(TeamMember.user_id == user.id)
        .order_by(Team.name.asc())
        .all()
    )
    out = []
    for team in teams:
        members = (
            db.query(User.username)
            .join(TeamMember, TeamMember.user_id == User.id)
            .filter(TeamMember.team_id == team.id)
            .order_by(User.username.asc())
            .all()
        )
        out.append(
            MyTeamOut(
                team_id=team.id,
                name=team.name,
                color=team.color,
                members=[m[0] for m in members],
                equipment=team_equipment(db, team),
            )
        )
    return out


@router.put("/password", status_code=status.HTTP_204_NO_CONTENT)
def change_my_password(
    body: PasswordChangeIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Change your own password. Needs the current one (or the setup code,
    on a first login)."""
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="The current password is wrong")
    if body.new_password == body.current_password:
        raise HTTPException(status_code=400, detail="Choose a new password, not the same one")
    if body.new_password.strip().lower() == user.username.lower():
        raise HTTPException(status_code=400, detail="Your password cannot be your username")
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    db.commit()
    return None
