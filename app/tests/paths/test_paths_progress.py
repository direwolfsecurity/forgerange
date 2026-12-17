"""Team progress on a path: company network, the step a team is on, build
task ticks, guides with the team's own addresses, and the service list the
checker reads."""

from uuid import uuid4

import pytest

from app.models import RangeAsset, TeamAsset
from app.models.enums import RoleType
from app.models.path import ContentPath, PathSignoff, PathTaskTick, PathTeamState
from app.services.paths import progress

from .helpers import learn_zip, make_org, make_team, make_user, path_files, path_meta

GUIDE = """# Tier 3: Front page

## Build

| Placeholder | Address |
|---|---|
| `{web_ip}` | 10.9.9.80 |
| `{web_public}` | 192.168.{seat}.80 |
| `{team}` | the team's company name |

**S1. Make the container.**
Do: static address `{web_ip}`, bridge `vmbr{seat}`.

**N1. Give the site a public address.**
```
nat (DMZ,outside) static 192.168.{seat}.80
**X9. Not a task, it is in code.**
```

**N2. Let customers in.** Then check `{web_public}` shows {team}.

**N1. Same id again is ignored.**

Proxmox: {proxmox_url}
"""


# ------------------------------------------------------------ pure parts

def test_tasks_in_order_once_not_in_code():
    tasks = progress.tasks_in(GUIDE)
    assert [(t.id, t.title) for t in tasks] == [
        ("S1", "Make the container"), ("N1", "Give the site a public address"), ("N2", "Let customers in"),
    ]


def test_fill_uses_seat_team_and_the_guides_own_table():
    text = progress.fill(GUIDE, seat=105, team_name="Acme Power")
    assert "nat (DMZ,outside) static 192.168.105.80" in text
    assert "bridge `vmbr105`" in text and "static address `10.9.9.80`" in text
    assert "check `192.168.105.80` shows Acme Power" in text
    # The table keeps its placeholder names and shows the values.
    assert "| `{web_public}` | 192.168.105.80 |" in text
    assert "| `{team}` | the team's company name |" in text


def test_fill_without_a_seat_keeps_seat_placeholders():
    text = progress.fill(GUIDE, seat=None, team_name=None)
    assert "static 192.168.{seat}.80" in text and "`{web_public}`" in text
    assert "static address `10.9.9.80`" in text     # needs no seat


def test_fill_proxmox_url_or_kept_as_written():
    guide = "Open [your team's Proxmox]({proxmox_url}) at {proxmox_url}.\n"
    text = progress.fill(guide, seat=105, team_name="Acme", proxmox_url="https://10.10.35.207:8006")
    assert text == "Open [your team's Proxmox](https://10.10.35.207:8006) at https://10.10.35.207:8006.\n"
    assert progress.fill(guide, seat=105, team_name="Acme") == guide


def test_proxmox_url_needs_exactly_one_address():
    assert progress.proxmox_url(["10.10.35.207/32"]) == "https://10.10.35.207:8006"
    assert progress.proxmox_url(["10.10.35.207", "10.10.35.207"]) == "https://10.10.35.207:8006"
    assert progress.proxmox_url(["10.10.35.207", "10.10.35.208"]) is None
    assert progress.proxmox_url([]) is None


def test_services_later_step_changes_first_step_stays():
    steps = [
        {"id": "t3", "services": [{"id": "website", "address": "192.168.{seat}.80", "ports": ["tcp/80"]}]},
        {"id": "t4", "services": [{"id": "dns", "address": "192.168.{seat}.53", "ports": ["udp/53"]}]},
        {"id": "t5", "services": [{"id": "website", "address": "192.168.{seat}.80",
                                   "ports": ["tcp/80", "tcp/443"]}]},
    ]
    found = progress.services_after(steps, {"t3", "t5"})
    assert set(found) == {"website"}
    assert found["website"].first_step == "t3" and found["website"].last_step == "t5"
    assert found["website"].service["ports"] == ["tcp/80", "tcp/443"]
    assert progress.address("192.168.{seat}.80", None) is None
    assert progress.address("192.168.{seat}.80", 201) == "192.168.201.80"


# ------------------------------------------------------------ routes

@pytest.fixture(autouse=True)
def empty(db):
    db.query(PathTaskTick).delete()
    db.query(PathTeamState).delete()
    db.query(PathSignoff).delete()
    db.query(ContentPath).delete()
    db.flush()


def _meta():
    meta = path_meta()
    meta["steps"][0]["services"] = [
        {"id": "website", "title": "Website", "address": "192.168.{seat}.80", "ports": ["tcp/80"], "from": "grey"},
    ]
    meta["steps"][1]["services"] = [
        {"id": "website", "title": "Website", "address": "192.168.{seat}.80", "ports": ["tcp/80", "tcp/443"]},
        {"id": "directory", "title": "Directory", "address": "10.10.10.10", "ports": ["tcp/389"],
         "from": "inside"},
    ]
    return meta


def _files():
    files = path_files(_meta())
    files["tier-01.md"] = GUIDE
    return files


@pytest.fixture
def school(db):
    org = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    alice = make_user(db, RoleType.player, org)
    eve = make_user(db, RoleType.player, org)
    team = make_team(db, org, alice, name="Acme")
    other = make_team(db, org, eve, name="Zeta")
    return {"org": org, "teacher": teacher, "alice": alice, "eve": eve, "team": team, "other": other}


def _firewall(db, team, seat):
    asset = RangeAsset(name=f"fp-{seat}-{uuid4().hex[:6]}", kind="firewall", zone="seat", role="Seat firewall",
                       mgmt_address="192.0.2.10", seat_network=f"192.168.{seat}.0/24", status="built")
    db.add(asset)
    db.flush()
    db.add(TeamAsset(asset_id=asset.id, team_id=team.id))
    db.flush()
    return asset


def _load(client, auth_as, school):
    auth_as(school["teacher"])
    answer = client.post("/api/paths/library/upload",
                         files={"file": ("learn.zip", learn_zip({"test-ladder": _files()}), "application/zip")})
    assert answer.status_code == 200 and answer.json()["problems"] == [], answer.text
    return answer.json()["loaded"][0]["id"]


def test_student_guide_has_their_own_addresses(client, auth_as, school, db):
    _firewall(db, school["team"], 105)
    path_id = _load(client, auth_as, school)
    auth_as(school["alice"])
    doc = client.get(f"/api/paths/{path_id}/docs/tier-1").json()
    assert doc["seat"] == 105 and doc["team_name"] == "Acme"
    assert "static 192.168.105.80" in doc["markdown"]

    # A teacher sees the plain guide, or a team's copy on request.
    auth_as(school["teacher"])
    plain = client.get(f"/api/paths/{path_id}/docs/tier-1").json()
    assert "192.168.{seat}.80" in plain["markdown"]
    copy = client.get(f"/api/paths/{path_id}/docs/tier-1", params={"team_id": str(school["team"].id)}).json()
    assert "static 192.168.105.80" in copy["markdown"]


def test_guide_links_the_teams_own_proxmox(client, auth_as, school, db):
    _firewall(db, school["team"], 105)
    pve = RangeAsset(name=f"pve-{uuid4().hex[:6]}", kind="hypervisor", zone="seat", role="Team Proxmox",
                     mgmt_address="10.10.35.207", seat_network="192.168.105.0/24", status="built")
    db.add(pve)
    db.flush()
    db.add(TeamAsset(asset_id=pve.id, team_id=school["team"].id))
    db.flush()
    path_id = _load(client, auth_as, school)
    auth_as(school["alice"])
    doc = client.get(f"/api/paths/{path_id}/docs/tier-1").json()
    assert "Proxmox: https://10.10.35.207:8006" in doc["markdown"]
    # Another team without a Proxmox keeps the placeholder.
    auth_as(school["eve"])
    other = client.get(f"/api/paths/{path_id}/docs/tier-1").json()
    assert "Proxmox: {proxmox_url}" in other["markdown"]


def test_two_firewalls_need_the_teacher_to_pick(client, auth_as, school, db):
    _firewall(db, school["team"], 105)
    _firewall(db, school["team"], 106)
    path_id = _load(client, auth_as, school)
    row = next(t for t in client.get(f"/api/paths/{path_id}/teams").json()["teams"] if t["name"] == "Acme")
    assert row["seat_options"] == [105, 106] and row["suggested_seat"] is None

    answer = client.put(f"/api/paths/{path_id}/team-state", json={"team_id": str(school["team"].id), "seat": 106})
    assert answer.status_code == 200 and answer.json()["seat"] == 106
    auth_as(school["alice"])
    assert client.get(f"/api/paths/{path_id}").json()["seat"] == 106


def test_set_every_team_then_ticks_then_signoff_moves_on(client, auth_as, school, db):
    _firewall(db, school["team"], 105)
    path_id = _load(client, auth_as, school)
    grid = client.put(f"/api/paths/{path_id}/team-state/all", json={"current_step": "tier-1"}).json()
    acme = next(t for t in grid["teams"] if t["name"] == "Acme")
    assert acme["current_step"] == "tier-1" and acme["seat"] == 105
    assert acme["tasks_total"] == 3 and acme["tasks_done"] == 0

    auth_as(school["alice"])
    detail = client.get(f"/api/paths/{path_id}").json()
    assert detail["current_step"] == "tier-1" and detail["next_step"] == "tier-1"
    assert [t["id"] for t in detail["step_list"][0]["tasks"]] == ["S1", "N1", "N2"]
    tick = client.put(f"/api/paths/{path_id}/tasks",
                      json={"team_id": str(school["team"].id), "step_id": "tier-1", "task_id": "N1", "done": True})
    assert tick.status_code == 200 and tick.json()["done"] is True
    # Not someone else's team, and not a task the step doesn't have.
    assert client.put(f"/api/paths/{path_id}/tasks", json={"team_id": str(school["other"].id), "step_id": "tier-1",
                                                           "task_id": "N1", "done": True}).status_code == 403
    assert client.put(f"/api/paths/{path_id}/tasks", json={"team_id": str(school["team"].id), "step_id": "tier-1",
                                                           "task_id": "X9", "done": True}).status_code == 422
    # Students can't move their own team along.
    assert client.put(f"/api/paths/{path_id}/team-state",
                      json={"team_id": str(school["team"].id), "current_step": "tier-2"}).status_code == 403

    auth_as(school["teacher"])
    row = next(t for t in client.get(f"/api/paths/{path_id}/teams").json()["teams"] if t["name"] == "Acme")
    assert row["tasks_done"] == 1
    row = client.put(f"/api/paths/{path_id}/signoffs",
                     json={"step_id": "tier-1", "team_id": str(school["team"].id), "passed": True}).json()
    assert row["current_step"] == "tier-2"


def test_services_for_the_checker(client, auth_as, school, db):
    _firewall(db, school["team"], 105)
    path_id = _load(client, auth_as, school)
    team = str(school["team"].id)
    client.put(f"/api/paths/{path_id}/signoffs", json={"step_id": "tier-1", "team_id": team, "passed": True})
    body = client.get(f"/api/paths/{path_id}/services").json()
    acme = next(t for t in body["teams"] if t["name"] == "Acme")
    zeta = next(t for t in body["teams"] if t["name"] == "Zeta")
    assert zeta["services"] == [] and zeta["seat"] is None
    assert acme["seat"] == 105
    [web] = acme["services"]
    assert web["address"] == "192.168.105.80" and web["ports"] == ["tcp/80"] and web["step_id"] == "tier-1"
    first_since = web["since"]

    client.put(f"/api/paths/{path_id}/signoffs", json={"step_id": "tier-2", "team_id": team, "passed": True})
    acme = next(t for t in client.get(f"/api/paths/{path_id}/services").json()["teams"] if t["name"] == "Acme")
    by_id = {s["id"]: s for s in acme["services"]}
    assert by_id["website"]["ports"] == ["tcp/80", "tcp/443"] and by_id["website"]["changed_in"] == "tier-2"
    assert by_id["website"]["since"] == first_since
    assert by_id["directory"]["address"] == "10.10.10.10" and by_id["directory"]["source"] == "inside"

    auth_as(school["alice"])
    assert client.get(f"/api/paths/{path_id}/services").status_code == 403


def test_bad_service_is_a_load_problem(client, auth_as, school):
    auth_as(school["teacher"])
    meta = _meta()
    meta["steps"][0]["services"][0]["address"] = "web.team.lab"
    meta["steps"][0]["services"][0]["ports"] = ["http"]
    files = path_files(meta)
    answer = client.post("/api/paths/library/upload",
                         files={"file": ("l.zip", learn_zip({"test-ladder": files}), "application/zip")}).json()
    errors = " ".join(answer["problems"][0]["errors"])
    assert "address must be" in errors and "ports must be" in errors
