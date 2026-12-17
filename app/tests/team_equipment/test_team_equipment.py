# Range equipment given to teams, and rangeplay's teams.csv.

from app.models.enums import RoleType

from .helpers import join, make_firewall, make_org, make_team, make_user


def test_give_take_and_move_equipment(client, db, auth_as):
    org = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    red, blue = make_team(db, org, "Red"), make_team(db, org, "Blue")
    fw1, fw2 = make_firewall(db, 101), make_firewall(db, 102)
    db.commit()
    auth_as(teacher)

    res = client.put(f"/api/teams/{red.id}/equipment", json={"asset_ids": [str(fw1.id), str(fw2.id)]})
    assert res.status_code == 200, res.text
    assert [e["seat"] for e in res.json()] == [101, 102]

    # Giving fw2 to Blue takes it off Red.
    res = client.put(f"/api/teams/{blue.id}/equipment", json={"asset_ids": [str(fw2.id)]})
    assert [e["name"] for e in res.json()] == [fw2.name]
    red_now = client.get(f"/api/teams/{red.id}/equipment").json()
    assert [e["name"] for e in red_now] == [fw1.name]

    # An empty list takes everything off.
    assert client.put(f"/api/teams/{red.id}/equipment", json={"asset_ids": []}).json() == []


def test_teams_csv_is_rangeplays_format(client, db, auth_as):
    org = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    red = make_team(db, org, "Red Team")
    other = make_team(db, org, "Blue")
    fw1, fw2, fw3 = make_firewall(db, 104), make_firewall(db, 201), make_firewall(db, 105)
    db.commit()
    auth_as(teacher)
    client.put(f"/api/teams/{red.id}/equipment", json={"asset_ids": [str(fw1.id), str(fw3.id)]})
    client.put(f"/api/teams/{other.id}/equipment", json={"asset_ids": [str(fw2.id)]})

    res = client.get("/api/range/teams.csv")
    assert res.status_code == 200
    lines = [ln for ln in res.text.splitlines() if not ln.startswith("#")]
    assert lines == ["blue,201", "red_team,104", "red_team,105"]


def test_another_orgs_team_is_hidden_and_its_device_cannot_be_taken(client, db, auth_as):
    org_a, org_b = make_org(db), make_org(db)
    teacher_a = make_user(db, RoleType.instructor, org_a)
    teacher_b = make_user(db, RoleType.instructor, org_b)
    team_a, team_b = make_team(db, org_a), make_team(db, org_b)
    fw = make_firewall(db, 106)
    db.commit()

    auth_as(teacher_a)
    assert client.put(f"/api/teams/{team_a.id}/equipment", json={"asset_ids": [str(fw.id)]}).status_code == 200

    auth_as(teacher_b)
    seen = {e["id"]: e for e in client.get("/api/range/equipment").json()}
    assert seen[str(fw.id)]["team_name"] is None
    assert seen[str(fw.id)]["status"].endswith("(taken)")
    res = client.put(f"/api/teams/{team_b.id}/equipment", json={"asset_ids": [str(fw.id)]})
    assert res.status_code == 409
    # Nor can B touch A's team at all.
    assert client.get(f"/api/teams/{team_a.id}/equipment").status_code == 403


def test_players_cannot_manage_equipment(client, db, auth_as):
    org = make_org(db)
    player = make_user(db, RoleType.player, org)
    team = make_team(db, org)
    db.commit()
    auth_as(player)
    assert client.put(f"/api/teams/{team.id}/equipment", json={"asset_ids": []}).status_code == 403
    assert client.get("/api/range/equipment").status_code == 403
    assert client.get("/api/range/teams.csv").status_code == 403


def test_my_teams_shows_teammates_and_equipment(client, db, auth_as):
    org = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    p1, p2 = make_user(db, RoleType.player, org), make_user(db, RoleType.player, org)
    team = make_team(db, org, "Red")
    join(db, team, p1)
    join(db, team, p2)
    fw = make_firewall(db, 107)
    db.commit()
    auth_as(teacher)
    client.put(f"/api/teams/{team.id}/equipment", json={"asset_ids": [str(fw.id)]})

    auth_as(p1)
    mine = client.get("/api/me/teams").json()
    assert len(mine) == 1
    assert sorted(mine[0]["members"]) == sorted([p1.username, p2.username])
    assert mine[0]["equipment"][0]["seat_network"] == "192.168.107.0/24"


# ---------------------------------------------------------------- hardware vs servers

def _add(db, **kw):
    from app.models.range_asset import RangeAsset
    asset = RangeAsset(zone="seat", role="", status="built", **kw)
    db.add(asset)
    db.flush()
    return asset


def test_servers_are_split_from_hardware_with_runs_on_and_services(client, db, auth_as):
    from datetime import datetime, timezone
    from app.models.self_register import AssetService, TeamMarker

    org = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    team = make_team(db, org)
    fw = make_firewall(db, 114)
    pve = _add(db, name="pve-t1", kind="hypervisor", mgmt_address="192.0.2.20")
    www = _add(db, name="t1-www", kind="container", mgmt_address="192.0.2.80",
               added_by="self_register", added_ref="abc")
    pi = _add(db, name="pi-water-t1", kind="pi", mgmt_address="192.0.2.30")
    db.add(AssetService(asset_id=www.id, service="website", address="192.0.2.80", port=80))
    db.add(AssetService(asset_id=pi.id, service="mqtt", address="192.0.2.30", port=1883))
    db.add(TeamMarker(team_id=team.id, marker="dw-test0000marker"))
    www.updated_at = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)
    db.commit()
    auth_as(teacher)
    ids = [str(a.id) for a in (fw, pve, www, pi)]
    assert client.put(f"/api/teams/{team.id}/equipment", json={"asset_ids": ids}).status_code == 200

    got = {e["name"]: e for e in client.get(f"/api/teams/{team.id}/equipment").json()}
    assert got["t1-www"]["is_server"] is True
    assert got["t1-www"]["runs_on"] == "pve-t1" and got["t1-www"]["runs_on_guessed"] is True
    assert got["t1-www"]["marker"] == "dw-test0000marker"
    assert got["t1-www"]["last_check_in"].startswith("2026-12-17")
    assert [s["port"] for s in got["t1-www"]["services"]] == [80]
    # A Pi is hardware, and keeps its own services.
    assert got["pi-water-t1"]["is_server"] is False
    assert got["pi-water-t1"]["services"][0]["service"] == "mqtt"
    # Hand-added devices show no marker or check-in.
    assert got[fw.name]["marker"] is None and got[fw.name]["last_check_in"] is None

    # Setting the host by hand: only one of the team's Proxmox hosts.
    url = f"/api/teams/{team.id}/equipment/{www.id}/host"
    assert client.put(url, json={"host": "pve-somewhere-else"}).status_code == 400
    res = client.put(url, json={"host": "pve-t1"})
    assert res.status_code == 200
    www_now = next(e for e in res.json() if e["name"] == "t1-www")
    assert www_now["runs_on"] == "pve-t1" and www_now["runs_on_guessed"] is False
    # Hardware does not run on a host.
    assert client.put(f"/api/teams/{team.id}/equipment/{pi.id}/host", json={"host": "pve-t1"}).status_code == 400


def test_team_live_for_members_only(client, db, auth_as, monkeypatch):
    from app.models.self_register import AssetService
    from app.services import range_status, team_live

    team_live.clear_cache()
    monkeypatch.setattr(range_status, "probe", lambda a: {"reach": "up", "how": "ping", "ms": 1.0})
    monkeypatch.setattr(range_status, "tcp_connect", lambda a, p: 1.0 if p == 80 else None)

    org = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    player = make_user(db, RoleType.player, org)
    stranger = make_user(db, RoleType.player, org)
    team = make_team(db, org)
    join(db, team, player)
    www = _add(db, name="t2-www", kind="vm", mgmt_address="192.0.2.81")
    web = AssetService(asset_id=www.id, service="website", address="192.0.2.81", port=80)
    ssh = AssetService(asset_id=www.id, service="ssh", address="192.0.2.81", port=22)
    dns = AssetService(asset_id=www.id, service="dns", address="192.0.2.81", port=53, proto="udp")
    db.add_all([web, ssh, dns])
    db.commit()
    auth_as(teacher)
    client.put(f"/api/teams/{team.id}/equipment", json={"asset_ids": [str(www.id)]})

    auth_as(player)
    res = client.get(f"/api/teams/{team.id}/live")
    assert res.status_code == 200, res.text
    live = res.json()
    assert live["devices"][str(www.id)]["reach"] == "up"
    assert live["services"][str(web.id)]["reach"] == "up"
    assert live["services"][str(ssh.id)]["reach"] == "down"
    assert live["services"][str(dns.id)]["reach"] == "not_checked"
    # A player's own team list carries the services too.
    mine = client.get("/api/me/teams").json()[0]["equipment"][0]
    assert mine["is_server"] is True and len(mine["services"]) == 3

    auth_as(stranger)
    assert client.get(f"/api/teams/{team.id}/live").status_code == 403
