"""A team's own view of a path: its addresses filled into the guides, the
build tasks inside each step, and the services each passed step adds.

Pure functions, no database. The routes in app/routes/paths.py call them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# A build task in a step's guide: a bold line that starts with its id,
# "**S1. Make the container.**" or "**N2. Let customers in, to port 80 only.**".
TASK = re.compile(r"^\*\*([A-Z]{1,2}[0-9]{1,2})\.\s+(.+?)\*\*")
FENCE = re.compile(r"^\s*(```|~~~)")

# A guide's placeholder table row: | `{web_public}` | 192.168.{seat}.80 |
PLACEHOLDER_ROW = re.compile(r"^\|\s*`(\{[a-z_]+\})`\s*\|\s*([^|]*?)\s*\|")
# A value that can be filled in as written: an address, a network, a name
# with no spaces. "the team's company name" is a description, not a value.
FILLABLE = re.compile(r"^[A-Za-z0-9{}._:/-]+$")
# What is left unfilled is shown as written, so a team without a company
# network still sees 192.168.{seat}.80.
SEAT = "{seat}"
TEAM = "{team}"
# The web address of the team's own Proxmox, https://10.10.35.207:8006,
# from the team's equipment (Teams page).
PROXMOX = "{proxmox_url}"
FROM_TEAM = (SEAT, TEAM, PROXMOX)


@dataclass
class Task:
    id: str
    title: str


def tasks_in(markdown: str) -> list[Task]:
    """The build tasks in a step's guide, in order, each id once."""
    found: list[Task] = []
    seen: set[str] = set()
    in_code = False
    for line in markdown.splitlines():
        if FENCE.match(line):
            in_code = not in_code
            continue
        if in_code:
            continue
        match = TASK.match(line.strip())
        if match and match.group(1) not in seen:
            seen.add(match.group(1))
            found.append(Task(id=match.group(1), title=match.group(2).strip().rstrip(".")))
    return found


def _placeholders(markdown: str) -> dict[str, str]:
    """{name: value} from the guide's own placeholder tables."""
    out: dict[str, str] = {}
    for line in markdown.splitlines():
        match = PLACEHOLDER_ROW.match(line.strip())
        if not match:
            continue
        name, value = match.group(1), match.group(2).strip().strip("`")
        if name in FROM_TEAM or not FILLABLE.match(value):
            continue
        out.setdefault(name, value)
    return out


def fill(markdown: str, *, seat: int | None, team_name: str | None,
         proxmox_url: str | None = None, proxmox_link: str | None = None) -> str:
    """The guide with this team's own values: {seat} becomes 105, {team} the
    team's name, {proxmox_url} the team's Proxmox web address, and every placeholder the guide's own table defines (like
    {web_public} = 192.168.{seat}.80) its value. The table rows that define
    them stay as written, so the page still teaches where the number comes
    from. proxmox_link is where a link to {proxmox_url} goes instead: the
    ForgeRange address that signs the student in."""
    if proxmox_link:
        markdown = markdown.replace(f"]({PROXMOX})", f"]({proxmox_link})")
    names = _placeholders(markdown)
    known: dict[str, str] = {}
    if seat is not None:
        known[SEAT] = str(seat)
    if team_name:
        known[TEAM] = team_name
    if proxmox_url:
        known[PROXMOX] = proxmox_url
    for name, value in names.items():
        for key, real in known.items():
            value = value.replace(key, real)
        if SEAT not in value:
            known[name] = value
    if not known:
        return markdown
    out = []
    for line in markdown.splitlines(keepends=True):
        match = PLACEHOLDER_ROW.match(line.strip())
        if match:
            # Keep the left cell; fill the value cell.
            head, _, rest = line.partition(f"`{match.group(1)}`")
            for key, real in known.items():
                rest = rest.replace(key, real)
            out.append(f"{head}`{match.group(1)}`{rest}")
            continue
        for key, real in known.items():
            line = line.replace(key, real)
        out.append(line)
    return "".join(out)


def proxmox_url(addresses: list[str]) -> str | None:
    """https://ADDRESS:8006 when the team has exactly one Proxmox address,
    else None (the guide then keeps {proxmox_url} as written)."""
    unique = sorted(set(a for a in addresses if a))
    if len(unique) != 1:
        return None
    host = unique[0].split("/")[0]
    if ":" in host:
        host = f"[{host}]"
    return f"https://{host}:8006"


def address(template: str, seat: int | None) -> str | None:
    """A service address for a team, or None when the team has no seat yet."""
    if SEAT in template:
        return None if seat is None else template.replace(SEAT, str(seat))
    return template


@dataclass
class Registered:
    service: dict          # as path.json has it, from the last step that set it
    first_step: str        # the step that added it: its sign-off is "since"
    last_step: str


def services_after(steps: list[dict], passed: set[str]) -> dict[str, Registered]:
    """{service id: Registered} for the steps a team passed, in path order. A
    later step can list a service again to change it (the website gains 443 in
    Tier 5): the later one wins, and the first one stays its start."""
    out: dict[str, Registered] = {}
    for step in steps:
        if step.get("id") not in passed:
            continue
        for service in step.get("services") or []:
            known = out.get(service["id"])
            first = known.first_step if known else step["id"]
            out[service["id"]] = Registered(service=service, first_step=first, last_step=step["id"])
    return out
