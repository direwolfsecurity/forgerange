# app/models/enums.py

import enum

class RoleType(str, enum.Enum):
    admin = "admin"
    instructor = "instructor"
    player = "player"
    observer = "observer"


class EventPhase(enum.Enum):
    PreReg = "PreReg"
    Reg = "Reg"
    Prep = "Prep"
    Active = "Active"
    Pause = "Pause"
    Reporting = "Reporting"
    Archive = "Archive"
