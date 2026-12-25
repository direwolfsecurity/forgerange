# app/schemas/team_members.py

from uuid import UUID
from datetime import datetime
from typing import Optional

from pydantic import BaseModel

# -----------------------------------------
# Nested objects
# -----------------------------------------
class UserMinimal(BaseModel):
    id: UUID
    username: str
    email: Optional[str] = None
    avatar_variant: Optional[str] = None
    avatar_color: Optional[str] = None
    role: Optional[str] = None

    class Config:
        from_attributes = True


class TeamRoleMinimal(BaseModel):
    id: int
    name: str
    description: Optional[str] = None

    class Config:
        from_attributes = True


# -----------------------------------------
# CREATE TEAM MEMBER
# -----------------------------------------
class TeamMemberCreate(BaseModel):
    user_id: UUID
    team_role_id: Optional[int] = None
    # A player is on one team at a time. move=true takes them off their old one.
    move: bool = False


# -----------------------------------------
# UPDATE TEAM MEMBER
# -----------------------------------------
class TeamMemberUpdate(BaseModel):
    team_role_id: Optional[int] = None


# -----------------------------------------
# OUTPUT TEAM MEMBER (🔥 nested!)
# -----------------------------------------
class TeamMemberOut(BaseModel):
    id: UUID
    team_id: UUID
    user_id: UUID
    team_role_id: Optional[int] = None
    joined_at: datetime

    # 🔥 Nested related objects
    user: UserMinimal
    team_role: Optional[TeamRoleMinimal] = None
    # Other teams this person is on (players should have none).
    other_teams: list[str] = []

    class Config:
        from_attributes = True
