# app/schemas/team_roles.py

from typing import Optional
from pydantic import BaseModel

# ------------------------------------------------------------
# CREATE TEAM ROLE
# ------------------------------------------------------------
class TeamRoleCreate(BaseModel):
    name: str
    description: Optional[str] = None

# ------------------------------------------------------------
# UPDATE TEAM ROLE
# ------------------------------------------------------------
class TeamRoleUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None

# ------------------------------------------------------------
# OUTPUT TEAM ROLE
# ------------------------------------------------------------
class TeamRoleOut(BaseModel):
    id: int                                 # <-- FIXED (was UUID)
    name: str
    description: Optional[str] = None

    class Config:
        from_attributes = True
