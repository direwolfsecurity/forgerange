# app/services/lockdown/apply.py
#
# Lock down a team's Proxmox server: work out the changes from what the check
# read (make_plan), then make them (run_plan).
#
# - The plan is shown first. Only the plan the admin saw is ever run.
# - Safe to run again: a server that already matches gives an empty plan.
# - Never touched: root@pam, ForgeRange's own login, instructor@pve and other
#   administrators that aren't students. Accounts are turned off, not deleted.
# - VMs and containers are only put in the team's pool. None is stopped, moved
#   to another network or deleted. The host's network and disks aren't changed.
# - New rights are given before old ones are taken away, so a run that stops
#   halfway leaves nobody locked out.

from __future__ import annotations

import hashlib
import json
import re
import secrets
from dataclasses import dataclass, field
from typing import Any, Optional, Protocol
from urllib.parse import quote

from app.services.lockdown import setup, target
from app.services.lockdown.backups import TeamBackups
from app.services.lockdown.inspect import STAFF_ADMINS, Inspector, names

# No look-alikes (0 O 1 l I): people type these from paper.
LETTERS = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
# Handles Proxmox takes, and that are safe in its lists ("a,b") and addresses.
HANDLE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{1,59}")
CONSOLES = ("vncproxy", "vncshell", "termproxy", "spiceproxy", "spiceshell")


class WriteApi(Protocol):
    def get(self, path: str, /, **params) -> Any: ...
    def post(self, path: str, data: dict | None = None) -> Any: ...
    def put(self, path: str, data: dict | None = None) -> Any: ...
    def delete(self, path: str, **params) -> Any: ...


@dataclass
class Step:
    text: str
    method: str                      # post | put | consoles (close the consoles of data["users"]) | backups
    path: str = ""
    data: dict = field(default_factory=dict)
    password_for: str = ""           # a new account: it gets a password made at run time


@dataclass
class Plan:
    steps: list[Step] = field(default_factory=list)
    by_hand: list[str] = field(default_factory=list)     # differences lockdown doesn't fix itself
    blocked: str = ""                                    # why lockdown can't run at all

    @property
    def key(self) -> str:
        """Changes when any step does, so a plan can't be swapped after it was shown."""
        steps = [[s.text, s.method, s.path, s.data, s.password_for] for s in self.steps]
        return hashlib.sha256(json.dumps(steps, sort_keys=True).encode()).hexdigest()


@dataclass
class Result:
    done: list[str] = field(default_factory=list)
    failed: str = ""                 # the step that failed; nothing after it was run
    error: str = ""
    not_run: list[str] = field(default_factory=list)
    passwords: list[dict] = field(default_factory=list)


def make_password(length: int = 12) -> str:
    text = "".join(secrets.choice(LETTERS) for _ in range(length))
    return "-".join(text[i:i + 4] for i in range(0, length, 4))


# ------------------------------------------------------------------ the plan

def make_plan(seen: Inspector, *, setting_up: bool = False) -> Plan:
    """seen: an Inspector that has run. setting_up: "Add server" sets ForgeRange's
    own role just before this plan runs, so it isn't in the list."""
    report = seen.report
    plan = Plan(by_hand=[f.text for f in report.findings if f.level == "fix" and f.by_hand])
    unread = [f.text for f in report.findings if f.level == "unknown"]
    if unread:
        plan.blocked = "Some parts of the server could not be read, so lockdown would be guessing."
    elif seen.clustered:
        plan.blocked = "This server is in a Proxmox cluster. Lockdown needs a standalone server."
    if plan.blocked:
        return plan
    if seen.own_role_outdated and not setting_up:
        plan.steps.append(Step("Let ForgeRange's own login take snapshots, for the start of an event", "put",
                               f"access/roles/{setup.ROLE}", {"privs": ",".join(setup.PRIVS)}))
    _add_containers_for_rights(seen, plan)
    _add_accounts(seen, plan)
    _add_grants(seen, plan)
    _add_guests(seen, plan)
    _remove_rights(seen, plan)
    _turn_off_accounts(seen, plan)
    # Last: when the backup server is off, the lockdown itself is done.
    _add_backups(seen, plan)
    return plan


def _add_backups(seen: Inspector, plan: Plan) -> None:
    if seen.backups is None:
        return
    if not seen.backups.connected(seen.backup_storage):
        plan.steps.append(Step("Connect this server to the backup server, in a section of its own", "backups"))
    if seen.backup_job is None:
        job = seen.backups.job
        plan.steps.append(Step(f"Back up every VM and container each night at {job['schedule']}", "post",
                               "cluster/backup", job))


def _add_containers_for_rights(seen: Inspector, plan: Plan) -> None:
    """The group, roles and pool everything else hangs on."""
    if seen.group not in seen.groups:
        plan.steps.append(Step(f"Make the group {seen.group}", "post", "access/groups",
                               {"groupid": seen.group, "comment": "ForgeRange team members"}))
    if seen.self_made and target.STAFF_SIGNIN_GROUP not in seen.groups:
        plan.steps.append(Step(f"Make the group {target.STAFF_SIGNIN_GROUP}, for Open as instructor", "post",
                               "access/groups", {"groupid": target.STAFF_SIGNIN_GROUP,
                                                 "comment": "Teachers who open this server from ForgeRange"}))
    for role, privs in target.ROLES.items():
        wanted = ",".join(sorted(privs))
        if role not in seen.roles:
            plan.steps.append(Step(f"Make the role {role}", "post", "access/roles", {"roleid": role, "privs": wanted}))
        elif seen.roles[role] - privs or (privs - seen.roles[role]) - target.EVENT_REMOVES:
            # An event took snapshots away: don't give them back in the middle of it.
            keep_off = target.EVENT_REMOVES - seen.roles[role]
            plan.steps.append(Step(f"Set the role {role} back to its own permissions", "put", f"access/roles/{role}",
                                   {"privs": ",".join(sorted(privs - keep_off))}))
    if target.POOL not in seen.pools:
        plan.steps.append(Step(f"Make the pool {target.POOL}", "post", "pools",
                               {"poolid": target.POOL, "comment": "The team's VMs and containers"}))
    if target.RANGE_POOL not in seen.pools:
        plan.steps.append(Step(f"Make the pool {target.RANGE_POOL}, for VMs students must not see", "post", "pools",
                               {"poolid": target.RANGE_POOL, "comment": "Staff VMs. Hidden from students"}))


def _add_accounts(seen: Inspector, plan: Plan) -> None:
    who = target.INSTRUCTOR
    instructor = seen.users.get(who)
    if instructor is None:
        plan.steps.append(Step(f"Make the backup instructor account {who}", "post", "access/users",
                               {"userid": who, "comment": "Backup instructor (ForgeRange)"}, password_for=who))
    elif not instructor["enabled"]:
        plan.steps.append(Step(f"Turn {who} back on", "put", _user_path(who), {"enable": 1, "expire": 0}))
    if instructor is None or not instructor["admin"]:
        plan.steps.append(_acl("Give", "Administrator", "/", "users", who))

    for user in sorted(seen.team_users or ()):
        if seen.is_staff(user):
            plan.by_hand.append(f"{user} is a staff account here, so it can't be a student's. Rename the player.")
            continue
        account = seen.users.get(user)
        if account is None:
            if not HANDLE.fullmatch(user.rsplit("@", 1)[0]):
                plan.by_hand.append(f"{user} has characters that Proxmox doesn't take. Rename the player, "
                                    "or make the account by hand.")
                continue
            if seen.self_made:
                continue                 # made when they first sign in
            plan.steps.append(Step(f"Make the account {user}", "post", "access/users",
                                   {"userid": user, "groups": seen.group, "comment": "ForgeRange team member"},
                                   password_for="" if seen.one_login else user))
            continue
        if not account["enabled"]:
            plan.steps.append(Step(f"Turn {user} back on", "put", _user_path(user), {"enable": 1, "expire": 0}))
        others = [g for g in account["groups"] if g != seen.group]
        if (seen.group not in account["groups"] or (account["admin"] and others)
                or target.STAFF_SIGNIN_GROUP in others):
            # Without "append" this replaces every group the account was in.
            taken = f", and take it out of {names(others)}" if others else ""
            plan.steps.append(Step(f"Put {user} in the group {seen.group}{taken}", "put", _user_path(user),
                                   {"groups": seen.group}))


def _add_grants(seen: Inspector, plan: Plan) -> None:
    have = {(a["ugid"], a["path"], a["roleid"]) for a in seen.acl if a["type"] == "group"}
    for group, wanted in seen.wanted_grants().items():
        for path, role in wanted.items():
            if (group, path, role) not in have:
                plan.steps.append(_acl("Give", role, path, "groups", group))
    if seen.self_made and not seen.realm_ready:
        # After the group has its rights, so nobody signs in to an empty page.
        plan.steps.append(Step("Let students' accounts be made at their first sign-in through ForgeRange", "put",
                               f"access/domains/{target.SIGNIN_REALM}", dict(target.SELF_MADE_ACCOUNTS)))


def _add_guests(seen: Inspector, plan: Plan) -> None:
    for g in seen.report.guests:
        if g["template"] or g["pool"] in (target.POOL, target.RANGE_POOL):
            continue
        moved = f" (it was in {g['pool']})" if g["pool"] else ""
        plan.steps.append(Step(f"Put {g['kind']} {g['vmid']} ({g['name'] or 'no name'}) in the pool "
                               f"{target.POOL}{moved}", "put", "pools",
                               {"poolid": target.POOL, "vms": str(g["vmid"]), "allow-move": 1}))


def _remove_rights(seen: Inspector, plan: Plan) -> None:
    for g in seen.report.grants:
        if not g["expected"]:
            plan.steps.append(_acl("Take away", g["role"], g["path"], g["type"] + "s", g["who"]))


def _turn_off_accounts(seen: Inspector, plan: Plan) -> None:
    off = [a["userid"] for a in seen.report.accounts if a["kind"] == "other" and a["enabled"]]
    for user in off:
        plan.steps.append(Step(f"Turn off the account {user} (it isn't deleted)", "put", _user_path(user),
                               {"enable": 0}))
    if plan.steps:
        # Turning an account off, or taking its rights, doesn't close a console that is already open.
        users = sorted(a["userid"] for a in seen.report.accounts if a["kind"] in ("team", "other"))
        if users:
            plan.steps.append(Step(f"Close the Proxmox consoles these accounts have open: {names(users)}",
                                   "consoles", data={"users": users}))


def _user_path(userid: str) -> str:
    return f"access/users/{quote(userid, safe='@')}"


def _acl(verb: str, role: str, path: str, kind: str, who: str) -> Step:
    data = {"path": path, "roles": role, kind: who}
    if verb == "Take away":
        data["delete"] = 1
    return Step(f"{verb} {'the group ' if kind == 'groups' else ''}{who} {role} on {path}" if verb == "Give"
                else f"Take {role} on {path} away from {'the group ' if kind == 'groups' else ''}{who}",
                "put", "access/acl", data)


# ------------------------------------------------------------------ doing it

def run_plan(api: WriteApi, plan: Plan, node: str, backups: Optional[TeamBackups] = None) -> Result:
    """Make the changes in order and stop at the first that fails. Passwords
    are in the result only: the caller shows them once and keeps nothing."""
    result = Result()
    for i, step in enumerate(plan.steps):
        data = dict(step.data)
        if step.password_for:
            password = make_password(20 if step.password_for == target.INSTRUCTOR else 12)
            data["password"] = password
        try:
            if step.method == "consoles":
                _close_consoles(api, node, step.data["users"])
            elif step.method == "backups":
                backups.connect(api)
            else:
                getattr(api, step.method)(step.path, data)
        except Exception as err:  # noqa: BLE001 - report it with what was already done
            result.failed, result.error = step.text, str(err)[:300]
            if step.password_for:
                # Proxmox may have made the account before the connection broke.
                result.error = result.error.replace(password, "(password)")
                result.passwords.append({"account": step.password_for, "password": password, "sure": False})
            result.not_run = [s.text for s in plan.steps[i + 1:]]
            return result
        result.done.append(step.text)
        if step.password_for:
            result.passwords.append({"account": step.password_for, "password": password, "sure": True})
    return result


def _close_consoles(api: WriteApi, node: str, users: list[str]) -> None:
    for task in api.get(f"nodes/{node}/tasks", source="active") or []:
        owner = str(task.get("user") or "").split("!", 1)[0]
        if owner in users and task.get("type") in CONSOLES:
            api.delete(f"nodes/{node}/tasks/{quote(str(task['upid']), safe='')}")


def may_run(seen: Inspector, login: str) -> bool:
    """A student's account must not lock down its own server, even if it still can."""
    return seen.users.get(login.split("!", 1)[0], {}).get("kind") in STAFF_ADMINS
