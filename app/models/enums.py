# app/models/enums.py

import enum

class RoleType(str, enum.Enum):
    super_admin = "super_admin"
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
# ---------------------------------------------------------
# Experience Modes (NEW)
# ---------------------------------------------------------
class ExperienceMode(str, enum.Enum):
    learn = "learn"            # self-paced training
    practice = "practice"      # lab-style repetition
    assess = "assess"          # scored evaluation
    compete = "compete"        # team vs team / CTF
    sandbox = "sandbox"        # always-on puzzle graveyard
    story = "story"            # persistent metaverse world
    scheduled = "scheduled"    # structured multi-user events
    on_demand = "on_demand"    # single-user instant labs

from enum import Enum


