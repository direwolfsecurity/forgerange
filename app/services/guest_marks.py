# app/services/guest_marks.py
#
# The rules for guests marked in proxmox_guest_marks (migration 009). Pure:
# no I/O, so the API, the runtime guard and any future picker share one answer.
#
#   platform     runs ForgeRange itself
#   development  built and tested here before it becomes session material
#   city         runs the cyber city (e.g. the MQTT broker)
#
# All are protected (never stopped or destroyed by ForgeRange) and neither is
# offered as a target or experience VM. (If city targets later become
# eligible, that difference belongs in eligible_for_sessions.) An unmarked guest is unchanged.

PURPOSES = ("platform", "development", "city")


def is_protected(purpose: str | None) -> bool:
    return purpose in PURPOSES


def eligible_for_sessions(purpose: str | None) -> bool:
    """May this guest be offered as a target / experience VM?"""
    return not is_protected(purpose)
