"""Defense events: CCDC-style scoring from the service checker's rounds.
25% of a service's weight per level reached; only clock rounds after the
start count; the white cell adjusts with a reason and can hide the board."""

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.models.enums import RoleType
from app.models.event import Event
from app.models.event_team import EventTeam
from app.routes import defense as defense_routes
from app.services import checker_feed, checker_live, defense as score

from ..paths.helpers import make_org, make_team, make_user


# ------------------------------------------------------------ pure parts

def test_points_are_a_quarter_per_level():
    w = Decimal("10")
    assert [score.points_for(w, n) for n in range(6)] == [
        Decimal("0.00"), Decimal("2.50"), Decimal("5.00"), Decimal("7.50"), Decimal("10.00"), Decimal("10.00")]
    assert score.points_for(Decimal("15"), 3) == Decimal("11.25")


def test_weights_event_then_defaults_then_ten():
    assert score.weight_for({}, "specialty", "acme-plc") == Decimal("15")
    assert score.weight_for({"website": 20}, "website", "website") == Decimal("20")
    assert score.weight_for({}, "", "something-new") == Decimal("10")


def test_only_clock_rounds_after_the_start_count():
    class D:
        first_round = 5
        ended_at = None
    assert score.scored(D, {"round": 6, "reason": "clock", "started": "2026-12-18T10:00:00Z"})
    assert not score.scored(D, {"round": 5, "reason": "clock"})
    assert not score.scored(D, {"round": 7, "reason": "by hand"})


def test_problem_is_the_first_level_that_failed():
    result = {"levels": [{"name": "ping", "state": "pass", "detail": "ok"},
                         {"name": "handshake", "state": "fail", "detail": "port 80 closed"},
                         {"name": "health", "state": "not reached"}]}
    assert score.problem_of(result) == "handshake: port 80 closed"


# ------------------------------------------------------------ a fake checker

class FakeChecker:
    """Answers like the checker: a round counter, a clock, rounds with results."""

    def __init__(self):
        self.round = 3
        self.running = False
        self.rounds: dict[int, dict] = {}
        self.levels = {("Acme", "website"): 4, ("Acme", "dns"): 2, ("Zeta", "website"): 1}

    def _round(self, reason):
        self.round += 1
        results = [{"team": t, "service": s, "check_file": f"{s}.json", "level": lvl, "max_level": 4,
                    "address": "192.0.2.1", "levels": [] if lvl == 4 else
                    [{"name": "health", "state": "fail", "detail": "page did not load"}]}
                   for (t, s), lvl in self.levels.items()]
        data = {"round": self.round, "reason": reason, "started": datetime.now(timezone.utc).isoformat(),
                "results": results}
        self.rounds[self.round] = data
        return data

    def call(self, method, path, body=None, timeout=15):
        if path == "/v1/services":
            return {"teams": 2, "services": 3}
        if path == "/v1/clock":
            self.running = body["running"]
            return {"running": self.running, "round": self.round, "round_minutes": body.get("round_minutes", 15)}
        if path == "/v1/rounds" and method == "POST":
            return self._round("by hand")
        if path.startswith("/v1/rounds?since="):
            since = int(path.split("=")[1])
            return [{"round": n, "reason": d["reason"], "started": d["started"]}
                    for n, d in self.rounds.items() if n > since]
        if path.startswith("/v1/rounds/"):
            return self.rounds[int(path.rsplit("/", 1)[1])]
        raise AssertionError(path)


@pytest.fixture
def checker(monkeypatch):
    fake = FakeChecker()
    monkeypatch.setattr(checker_feed, "configured", lambda: True)
    monkeypatch.setattr(checker_feed, "call", fake.call)
    monkeypatch.setattr(defense_routes, "build_services", lambda db, path_id, class_id, user: ({"teams": []}, []))
    monkeypatch.setattr(checker_live, "merged", lambda db, services: (services, []))
    monkeypatch.setattr(score, "PULL_EVERY_SECONDS", 0)
    return fake


@pytest.fixture
def world(db):
    org = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    alice = make_user(db, RoleType.player, org)
    eve = make_user(db, RoleType.player, org)
    acme = make_team(db, org, alice, name="Acme")
    zeta = make_team(db, org, eve, name="Zeta")
    event = Event(name="Winter defense", org_id=org.id)
    db.add(event)
    db.flush()
    for team in (acme, zeta):
        db.add(EventTeam(event_id=event.id, team_id=team.id))
    db.flush()
    return {"org": org, "teacher": teacher, "alice": alice, "eve": eve, "acme": acme, "zeta": zeta, "event": event}


def _base(world):
    return f"/api/events/{world['event'].id}/defense"


def _set_up(client, auth_as, world, db):
    from app.models.path import ContentPath
    path = ContentPath(path_key=f"p-{world["event"].id.hex[:6]}", title="Ladder", version="1.0.0", source="upload")
    db.add(path)
    db.flush()
    auth_as(world["teacher"])
    answer = client.put(_base(world), json={"path_id": str(path.id), "round_minutes": 5, "weights": {"dns": 20}})
    assert answer.status_code == 200, answer.text
    return answer.json()


# ------------------------------------------------------------ the whole event

def test_dry_run_is_never_scored_and_start_scores_clock_rounds(client, auth_as, world, db, checker):
    setup = _set_up(client, auth_as, world, db)
    assert setup["state"] == "setup" and setup["weights"]["dns"] == 20 and setup["weights"]["website"] == 10

    dry = client.post(_base(world) + "/dry-run").json()
    assert {(c["team"], c["service"], c["level"]) for c in dry["cells"]} == {
        ("Acme", "website", 4), ("Acme", "dns", 2), ("Zeta", "website", 1)}

    started = client.post(_base(world) + "/start").json()
    assert started["state"] == "running" and checker.running
    assert client.post(_base(world) + "/start").status_code == 409
    # Weights are fixed now.
    assert client.put(_base(world), json={"weights": {"dns": 5}}).status_code == 409

    checker._round("clock")
    checker._round("by hand")          # a round by hand during the event is not scored
    checker._round("clock")
    board = client.get(_base(world) + "/board").json()
    assert board["rounds"] == 2
    acme, zeta = board["teams"]
    assert acme["name"] == "Acme" and acme["rank"] == 1
    # website 10 x 4/4 + dns 20 x 2/4, twice.
    assert acme["service_points"] == 40.0 and acme["possible"] == 60.0 and acme["percent"] == pytest.approx(66.7)
    assert zeta["service_points"] == 5.0
    web = next(s for s in acme["services"] if s["service"] == "website")
    dns = next(s for s in acme["services"] if s["service"] == "dns")
    assert web["state"] == "up" and dns["state"] == "partly" and dns["problem"]

    # Pause stops the clock; end freezes the board.
    assert client.post(_base(world) + "/pause").json()["state"] == "paused" and not checker.running
    assert client.post(_base(world) + "/resume").json()["state"] == "running"
    ended = client.post(_base(world) + "/end").json()
    assert ended["state"] == "ended"
    checker._round("clock")            # after the end: not scored
    assert client.get(_base(world) + "/board").json()["rounds"] == 2


def test_adjustments_need_a_reason_and_change_the_total(client, auth_as, world, db, checker):
    _set_up(client, auth_as, world, db)
    client.post(_base(world) + "/start")
    checker._round("clock")
    zeta = str(world["zeta"].id)
    assert client.post(_base(world) + "/adjustments", json={"team_id": zeta, "points": 50, "reason": ""}).status_code == 422
    adj = client.post(_base(world) + "/adjustments",
                      json={"team_id": zeta, "points": 50, "reason": "Inject 1: firewall report"}).json()
    board = client.get(_base(world) + "/board").json()
    assert board["teams"][0]["name"] == "Zeta" and board["teams"][0]["adjustments"] == 50.0
    assert client.delete(_base(world) + f"/adjustments/{adj['id']}").status_code == 200
    assert client.get(_base(world) + "/board").json()["teams"][0]["name"] == "Acme"
    # Players can't adjust.
    auth_as(world["alice"])
    assert client.post(_base(world) + "/adjustments",
                       json={"team_id": zeta, "points": -5, "reason": "nope"}).status_code == 403


def test_students_see_their_own_team_and_the_board_until_hidden(client, auth_as, world, db, checker):
    _set_up(client, auth_as, world, db)
    client.post(_base(world) + "/start")
    checker._round("clock")

    auth_as(world["alice"])
    board = client.get(_base(world) + "/board").json()
    assert all(s["problem"] is None for t in board["teams"] for s in t["services"])   # no reasons for others
    mine = client.get(_base(world) + f"/teams/{world['acme'].id}").json()
    assert mine["team"]["rank"] == 1 and {h["service"] for h in mine["history"]} == {"website", "dns"}
    assert client.get(_base(world) + f"/teams/{world['zeta'].id}").status_code == 403
    my = client.get("/api/me/defense").json()
    assert my[0]["team_name"] == "Acme" and my[0]["rank"] == 1 and my[0]["teams_in_event"] == 2

    auth_as(world["teacher"])
    client.put(_base(world) + "/board", json={"visible": False})
    auth_as(world["alice"])
    assert client.get(_base(world) + "/board").status_code == 403
    assert client.get("/api/me/defense").json()[0]["rank"] is None
    assert client.get(_base(world) + f"/teams/{world['acme'].id}").json()["team"]["rank"] == 0


def test_public_link_works_without_login_and_respects_hiding(client, auth_as, world, db, checker):
    _set_up(client, auth_as, world, db)
    client.post(_base(world) + "/start")
    checker._round("clock")
    key = client.post(_base(world) + "/public-link", json={"on": True}).json()["public_key"]
    assert key

    from app.main import app
    from app.core.security import get_current_user
    app.dependency_overrides.pop(get_current_user, None)
    public = client.get(f"/api/public/scoreboard/{key}").json()
    assert public["visible"] and public["teams"][0]["name"] == "Acme" and public["teams"][0]["team_id"] is None
    assert public["event_id"] is None
    assert client.get("/api/public/scoreboard/not-a-key").status_code == 404

    auth_as(world["teacher"])
    client.put(_base(world) + "/board", json={"visible": False})
    hidden = client.get(f"/api/public/scoreboard/{key}").json()
    assert hidden["visible"] is False and hidden["teams"] == []
    client.post(_base(world) + "/public-link", json={"on": False})
    assert client.get(f"/api/public/scoreboard/{key}").status_code == 404


# ------------------------------------------------------------ part 2: names, start, red, injects, incidents

def test_score_by_name_rewrites_only_event_teams_with_a_domain():
    class D:
        score_by_name = True
        team_domains = {"t1": "kestrel.lab"}
        hostnames = {"dns": ""}          # "" = keep dns on its address
    services = {"teams": [
        {"team_id": "t1", "services": [{"id": "website", "address": "192.168.105.80"},
                                       {"id": "dns", "address": "192.168.105.53"},
                                       {"id": "directory", "address": "10.10.10.10"}]},
        {"team_id": "t2", "services": [{"id": "website", "address": "192.168.106.80"}]}]}
    out = score.apply_names(services, D)
    t1, t2 = out["teams"]
    assert [s["address"] for s in t1["services"]] == ["www.kestrel.lab", "192.168.105.53", "10.10.10.10"]
    assert t1["vars"]["domain"] == "kestrel.lab"
    assert t2["services"][0]["address"] == "192.168.106.80" and "vars" not in t2
    D.score_by_name = False
    again = score.apply_names({"teams": [{"team_id": "t1", "services": [{"id": "website", "address": "1.2.3.4"}]}]}, D)
    assert again["teams"][0]["services"][0]["address"] == "1.2.3.4" and again["teams"][0]["vars"]["domain"]


def test_start_saves_the_fake_internet_and_reports_team_servers(client, auth_as, world, db, checker, monkeypatch):
    from app.services import greyctl, team_snapshots
    saved = []
    monkeypatch.setattr(greyctl, "configured", lambda: True)
    monkeypatch.setattr(greyctl, "save_snapshot", lambda name, note: saved.append(name) or [f"snapshot {name} saved"])
    monkeypatch.setattr(team_snapshots, "snapshot_team", lambda db, team, snap, note: [f"{team.name}: {snap} started"])
    _set_up(client, auth_as, world, db)
    answer = client.post(_base(world) + "/start", json={"grey_snapshot": True, "team_snapshots": True})
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert saved == [body["grey_snapshot"]] and body["grey_snapshot"].startswith("ev-")
    assert any("Acme: dw_ev" in line for line in body["start_report"])


def test_a_greyctl_failure_stops_the_start(client, auth_as, world, db, checker, monkeypatch):
    from app.services import greyctl

    def boom(name, note):
        raise greyctl.GreyError("registrar did not answer")
    monkeypatch.setattr(greyctl, "configured", lambda: True)
    monkeypatch.setattr(greyctl, "save_snapshot", boom)
    _set_up(client, auth_as, world, db)
    answer = client.post(_base(world) + "/start", json={"grey_snapshot": True, "team_snapshots": False})
    assert answer.status_code == 502 and "did not start" in answer.json()["detail"]
    assert client.get(_base(world)).json()["state"] == "setup"
    ok = client.post(_base(world) + "/start", json={"grey_snapshot": False, "team_snapshots": False})
    assert ok.status_code == 200 and ok.json()["state"] == "running"


def test_team_domains_must_be_event_teams_and_real_names(client, auth_as, world, db, checker):
    _set_up(client, auth_as, world, db)
    acme = str(world["acme"].id)
    bad = client.put(_base(world), json={"team_domains": {acme: "not a domain"}})
    assert bad.status_code == 422
    good = client.put(_base(world), json={"score_by_name": True, "team_domains": {acme: "Kestrel.lab."}})
    assert good.status_code == 200 and good.json()["team_domains"] == {acme: "kestrel.lab"}


def _running(client, auth_as, world, db):
    _set_up(client, auth_as, world, db)
    answer = client.post(_base(world) + "/start", json={"grey_snapshot": False, "team_snapshots": False})
    assert answer.status_code == 200, answer.text


def test_red_ledger_counts_hits_once_and_only_during_the_event(client, auth_as, world, db, checker):
    _running(client, auth_as, world, db)
    now = datetime.now(timezone.utc).isoformat()
    rows = [
        {"time": now, "team": "acme", "operation": "op1", "target_host": "192.168.105.80", "target_paw": "abc",
         "tactic": "initial-access", "technique_id": "T1190", "technique_name": "Exploit", "ability": "x",
         "command": "c1", "status": "0"},
        {"time": now, "team": "redcell", "operation": "op1", "target_host": "203.0.113.9", "status": "0",
         "command": "c2"},
        {"time": now, "team": "zeta", "operation": "op1", "status": "1", "command": "c3"},
        {"time": "2020-01-01T00:00:00Z", "team": "zeta", "operation": "op0", "status": "0", "command": "c4"},
    ]
    first = client.post(_base(world) + "/red/import", json={"rows": rows}).json()
    assert (first["added"], first["not_a_hit"], first["outside_event"], first["no_team"]) == (1, 1, 1, ["redcell"])
    again = client.post(_base(world) + "/red/import", json={"rows": rows}).json()
    assert again["added"] == 0 and again["already"] == 1

    board = {t["name"]: t for t in client.get(_base(world) + "/board").json()["teams"]}
    assert board["Acme"]["red"] == 25

    hits = client.get(_base(world) + "/red").json()
    client.put(_base(world) + f"/red/{hits[0]['id']}", json={"status": "dismissed"})
    board = {t["name"]: t for t in client.get(_base(world) + "/board").json()["teams"]}
    assert board["Acme"]["red"] == 0

    auth_as(world["alice"])
    assert client.get(_base(world) + "/red").status_code == 403    # not until the event ends


def test_injects_release_answer_and_score(client, auth_as, world, db, checker):
    _running(client, auth_as, world, db)
    inject = client.post(_base(world) + "/injects", json={"title": "Write a password policy", "body": "One page.",
                                                          "points": 30, "due_minutes": 60}).json()
    auth_as(world["alice"])
    assert client.get(_base(world) + "/injects").json() == []       # not out yet

    auth_as(world["teacher"])
    out = client.post(_base(world) + f"/injects/{inject['id']}/release").json()
    assert out["due_at"] is not None

    auth_as(world["alice"])
    acme = str(world["acme"].id)
    assert client.put(_base(world) + f"/injects/{inject['id']}/answer",
                      json={"team_id": str(world["zeta"].id), "answer": "x"}).status_code == 403
    mine = client.put(_base(world) + f"/injects/{inject['id']}/answer", json={"team_id": acme, "answer": "Done."})
    assert mine.status_code == 200 and len(mine.json()["answers"]) == 1

    auth_as(world["teacher"])
    answer_id = client.get(_base(world) + "/injects").json()[0]["answers"][0]["id"]
    assert client.put(_base(world) + f"/injects/{inject['id']}/answers/{answer_id}",
                      json={"score": 31}).status_code == 422
    assert client.put(_base(world) + f"/injects/{inject['id']}/answers/{answer_id}",
                      json={"score": 20, "feedback": "Good"}).status_code == 200
    board = {t["name"]: t for t in client.get(_base(world) + "/board").json()["teams"]}
    assert board["Acme"]["injects"] == 20

    auth_as(world["alice"])
    assert client.put(_base(world) + f"/injects/{inject['id']}/answer",
                      json={"team_id": acme, "answer": "Changed"}).status_code == 409


def test_incident_reports_are_scored_and_matched(client, auth_as, world, db, checker):
    _running(client, auth_as, world, db)
    auth_as(world["teacher"])
    hit = client.post(_base(world) + "/red", json={"team_id": str(world["acme"].id), "note": "SSH guess worked",
                                                   "technique_id": "T1110.001"}).json()
    auth_as(world["alice"])
    report = client.post(_base(world) + "/incidents", json={
        "team_id": str(world["acme"].id), "title": "SSH brute force", "technique_id": "t1110.001",
        "summary": "Many failed logins, then one worked.", "actions": "Turned off password login."}).json()
    assert report["technique_id"] == "T1110.001" and report["max_points"] == 50
    auth_as(world["eve"])
    assert client.get(_base(world) + "/incidents").json() == []      # Zeta sees only its own

    auth_as(world["teacher"])
    scored = client.put(_base(world) + f"/incidents/{report['id']}",
                        json={"score": 40, "feedback": "Found it fast", "finding_id": hit["id"]})
    assert scored.status_code == 200 and scored.json()["finding_id"] == hit["id"]
    acme = {t["name"]: t for t in client.get(_base(world) + "/board").json()["teams"]}["Acme"]
    assert acme["incidents"] == 40 and acme["red"] == 25
    assert acme["score"] == acme["service_points"] + 40 - 25


def test_team_snapshots_use_the_teams_own_proxmox_login(world, db):
    from app.models import ProxmoxNode
    from app.models.range_asset import RangeAsset
    from app.models.team_asset import TeamAsset
    from app.services import team_snapshots

    acme, zeta = world["acme"], world["zeta"]
    pve = RangeAsset(name="pve-acme-test", kind="hypervisor", zone="seat", mgmt_address="10.10.35.201")
    lonely = RangeAsset(name="pve-zeta-test", kind="hypervisor", zone="seat", mgmt_address="10.10.35.202")
    db.add_all([pve, lonely])
    db.flush()
    db.add_all([TeamAsset(asset_id=pve.id, team_id=acme.id), TeamAsset(asset_id=lonely.id, team_id=zeta.id)])
    node = ProxmoxNode(name="pve-acme", ip_address="10.10.35.201", api_url="https://10.10.35.201:8006",
                       username="root@pam", password_encrypted="x", role="blue")
    db.add(node)
    db.flush()

    posted = []

    class FakePve:
        def list_guests(self):
            return [{"vmid": 100, "node": "pve4", "type": "lxc", "name": "www"},
                    {"vmid": 101, "node": "pve4", "type": "qemu", "name": "dc"},
                    {"vmid": 9000, "node": "pve4", "type": "qemu", "template": 1}]

        def api_post(self, path, data):
            posted.append((path, data["snapname"]))

    snap = team_snapshots.event_snapname(world["event"].id)
    lines = team_snapshots.snapshot_team(db, acme, snap, "start", client_for=lambda node_id: FakePve())
    assert posted == [("nodes/pve4/lxc/100/snapshot", snap), ("nodes/pve4/qemu/101/snapshot", snap)]
    assert len(lines) == 2
    zeta_lines = team_snapshots.snapshot_team(db, zeta, snap, "start", client_for=lambda node_id: FakePve())
    assert "no Proxmox login" in zeta_lines[0]


# ------------------------------------------------------------ red side

def _make_red_team(db, world, handle="viper", user=None):
    from app.models.defense import EventRedAgent
    from app.services import red as red_svc
    et = (db.query(EventTeam)
          .filter(EventTeam.event_id == world["event"].id, EventTeam.team_id == world["zeta"].id).first())
    et.side = "red"
    agent = EventRedAgent(event_id=world["event"].id, red_team_id=world["zeta"].id,
                          user_id=(user.id if user else None), handle=handle, token=red_svc.new_token())
    db.add(agent)
    db.flush()
    return agent


def test_red_team_earns_what_blue_loses(db, world):
    from app.models.defense import EventRedFinding
    _make_red_team(db, world)
    db.add(EventRedFinding(
        event_id=world["event"].id, team_id=world["acme"].id, team_name="Acme",
        happened_at=datetime.now(timezone.utc), source="beacon", status="counted",
        points=Decimal("15"), red_team_id=world["zeta"].id, round=6, key="beacon:x:1.2.3.4:6"))
    db.flush()
    lines = {t.name: t for t in score.tally(db, world["event"].id)[0]}
    assert lines["Acme"].side == "blue" and lines["Acme"].red == Decimal("15")
    assert lines["Zeta"].side == "red" and lines["Zeta"].red_earned == Decimal("15")
    assert lines["Zeta"].total == Decimal("15")


def test_beacon_scores_once_a_round_by_privilege(db, world):
    from app.models.defense import EventBeaconPing, EventDefense, EventRedFinding
    from app.services import red as red_svc
    agent = _make_red_team(db, world)
    defense = EventDefense(event_id=world["event"].id, weights={}, state="running", first_round=5)
    db.add(defense)
    db.add(EventBeaconPing(event_id=world["event"].id, agent_id=agent.id, blue_team_id=world["acme"].id,
                           box_host="www", box_address="192.0.2.50", privilege="root",
                           first_seen=datetime.now(timezone.utc), last_seen=datetime.now(timezone.utc)))
    db.flush()
    assert red_svc.score_beacons_for_round(db, defense, 6) == 1
    assert red_svc.score_beacons_for_round(db, defense, 6) == 0
    assert red_svc.score_beacons_for_round(db, defense, 7) == 1
    findings = db.query(EventRedFinding).filter(EventRedFinding.source == "beacon").all()
    assert {f.points for f in findings} == {Decimal("15")}
    assert all(f.red_team_id == world["zeta"].id and f.team_id == world["acme"].id for f in findings)


def test_beacon_ingest_rejects_bad_token_and_needs_running_event(db, world, monkeypatch):
    from app.models.defense import EventBeaconPing, EventDefense
    from app.services import red as red_svc
    agent = _make_red_team(db, world)
    monkeypatch.setattr(red_svc, "team_for_address", lambda db, ip: world["acme"])
    with pytest.raises(red_svc.RedError):
        red_svc.ingest_beacon(db, "rh-nope", "192.0.2.50", "www", "root", "")
    with pytest.raises(red_svc.RedError):
        red_svc.ingest_beacon(db, agent.token, "192.0.2.50", "www", "root", "")
    db.add(EventDefense(event_id=world["event"].id, weights={}, state="running", first_round=5))
    db.flush()
    out = red_svc.ingest_beacon(db, agent.token, "192.0.2.50", "www", "user", "")
    assert out["ok"] and out["team"] and out["privilege"] == "user"
    ping = db.query(EventBeaconPing).filter(EventBeaconPing.agent_id == agent.id).one()
    assert ping.blue_team_id == world["acme"].id and ping.privilege == "user"


def test_white_sets_sides_makes_a_token_and_signs_a_claim(client, auth_as, world, db, checker):
    _running(client, auth_as, world, db)
    base = _base(world)
    auth_as(world["teacher"])
    assert client.put(base + f"/sides/{world['zeta'].id}", json={"side": "red"}).status_code == 200
    agent = client.post(base + "/red-agents",
                        json={"red_team_id": str(world["zeta"].id), "handle": "viper",
                              "user_id": str(world["eve"].id)}).json()
    assert agent["token"].startswith("rh-") and agent["team_name"] == "Zeta"
    auth_as(world["eve"])
    claim = client.post(base + "/claims", json={"agent_id": agent["id"], "blue_team_id": str(world["acme"].id),
                                                "target": "www", "note": "dropped my handle"})
    assert claim.status_code == 200, claim.text
    assert claim.json()["status"] == "pending"
    board = {t["name"]: t for t in client.get(base + "/board").json()["teams"]}
    assert board["Zeta"]["red_earned"] == 0
    auth_as(world["teacher"])
    cid = claim.json()["id"]
    assert client.put(base + f"/red/{cid}", json={"status": "counted", "points": 30}).status_code == 200
    board = {t["name"]: t for t in client.get(base + "/board").json()["teams"]}
    assert board["Zeta"]["side"] == "red" and board["Zeta"]["red_earned"] == 30
    assert board["Acme"]["red"] == 30


def test_a_player_cannot_claim_for_a_team_they_are_not_on(client, auth_as, world, db, checker):
    _running(client, auth_as, world, db)
    base = _base(world)
    auth_as(world["teacher"])
    client.put(base + f"/sides/{world['zeta'].id}", json={"side": "red"})
    agent = client.post(base + "/red-agents",
                        json={"red_team_id": str(world["zeta"].id), "handle": "viper"}).json()
    auth_as(world["alice"])
    answer = client.post(base + "/claims", json={"agent_id": agent["id"], "blue_team_id": str(world["acme"].id),
                                                 "note": "not mine to claim"})
    assert answer.status_code == 403


# ------------------------------------------------------------ freeze at End + event history (migration 037)

def _run_and_end(client, auth_as, world, db, checker):
    _set_up(client, auth_as, world, db)
    client.post(_base(world) + "/start")
    checker._round("clock")
    ended = client.post(_base(world) + "/end").json()
    assert ended["state"] == "ended" and ended["frozen_at"]
    return ended


def test_end_freezes_scores_sides_and_members(client, auth_as, world, db, checker):
    from app.models.defense import EventFinalMember, EventFinalTeam
    from app.models.team_member import TeamMember
    _run_and_end(client, auth_as, world, db, checker)
    finals = {f.team_name: f for f in db.query(EventFinalTeam).filter(EventFinalTeam.event_id == world["event"].id)}
    assert set(finals) == {"Acme", "Zeta"}
    assert finals["Acme"].rank == 1 and finals["Acme"].teams_in_event == 2 and finals["Acme"].side == "blue"
    assert float(finals["Acme"].service_points) == 20.0   # website 10 + dns 20 x 2/4, one round
    members = {(m.team_id, m.username) for m in db.query(EventFinalMember)
               .filter(EventFinalMember.event_id == world["event"].id)}
    assert (world["acme"].id, world["alice"].username) in members

    # Sides are locked after End.
    assert client.put(_base(world) + f"/sides/{world['acme'].id}", json={"side": "red"}).status_code == 409

    # Roster changes after End do not rewrite who played; a refresh updates scores only.
    db.query(TeamMember).filter(TeamMember.team_id == world["acme"].id).delete()
    db.flush()
    client.post(_base(world) + "/adjustments",
                json={"team_id": str(world["acme"].id), "points": 5, "reason": "late report"})
    assert client.post(_base(world) + "/freeze").status_code == 200
    acme = db.query(EventFinalTeam).filter(EventFinalTeam.event_id == world["event"].id,
                                          EventFinalTeam.team_id == world["acme"].id).one()
    db.refresh(acme)
    assert float(acme.total) == 25.0
    still = {m.username for m in db.query(EventFinalMember)
             .filter(EventFinalMember.event_id == world["event"].id, EventFinalMember.team_id == world["acme"].id)}
    assert still == {world["alice"].username}


def test_freeze_only_after_end(client, auth_as, world, db, checker):
    _set_up(client, auth_as, world, db)
    assert client.post(_base(world) + "/freeze").status_code == 409


def test_event_history_teams_players_csv_and_scope(client, auth_as, world, db, checker):
    _run_and_end(client, auth_as, world, db, checker)
    history = client.get("/api/defense/history").json()
    assert [e["name"] for e in history["events"]] == ["Winter defense"]
    eid = str(world["event"].id)
    teams = {t["name"]: t for t in history["teams"]}
    assert teams["Acme"]["cells"][eid]["rank"] == 1 and teams["Zeta"]["cells"][eid]["rank"] == 2
    players = {p["name"]: p for p in history["players"]}
    assert players[world["alice"].username]["cells"][eid]["team_name"] == "Acme"

    csv_text = client.get("/api/defense/history.csv").text
    assert csv_text.splitlines()[0].startswith("player,event,ended,team,side,place")
    assert f"{world['alice'].username},Winter defense," in csv_text

    # A teacher from another school sees nothing; a player may not look.
    other = make_user(db, RoleType.instructor, make_org(db))
    auth_as(other)
    assert client.get("/api/defense/history").json()["events"] == []
    auth_as(world["alice"])
    assert client.get("/api/defense/history").status_code == 403
