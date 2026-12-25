# The defense event timeline and the range sensor copy (migration 041).

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

from app.models.defense import EventDefense, EventRoundResult, EventSensorAlert
from app.models.range_asset import RangeAsset
from app.models.team_asset import TeamAsset
from app.services import event_timeline, range_sensor

from .test_defense import _base, _running, checker, world  # noqa: F401  (fixtures)


def _seat(db, team, seat):
    asset = RangeAsset(name=f"fp-{seat}-{uuid4().hex[:6]}", kind="firewall", zone="seat", role="Seat firewall",
                       seat_network=f"192.168.{seat}.0/24", status="built")
    db.add(asset)
    db.flush()
    db.add(TeamAsset(asset_id=asset.id, team_id=team.id))
    db.flush()


class FakeSensor:
    """The range sensor's /v1/alerts: answers by the nets asked for."""

    def __init__(self):
        self.alerts = []
        self.asked = []

    def call(self, path, params, timeout=20):
        assert path == "/v1/alerts"
        nets = [v for k, v in params if k == "net"]
        since = float(dict(params)["since"])
        self.asked.append(nets)
        hits = [a for a in self.alerts
                if a["ts"] >= since and any(a["dst"].startswith(n.rsplit(".", 1)[0] + ".") for n in nets)]
        return {"alerts": hits, "more": False}


def _alert(ts, dst, sid=2001219, src="172.16.13.10", dport=22):
    return {"ts": ts, "sid": sid, "sig": "ET SCAN Potential SSH Scan", "cat": "Attempted Information Leak",
            "sev": 2, "src": src, "sport": 40000, "dst": dst, "dport": dport, "proto": "TCP"}


def _sensor(monkeypatch):
    fake = FakeSensor()
    monkeypatch.setattr(range_sensor, "configured", lambda: True)
    monkeypatch.setattr(range_sensor, "call", fake.call)
    monkeypatch.setattr(range_sensor, "PULL_EVERY", timedelta(0))
    return fake


# ------------------------------------------------------------ pure parts

def test_service_lines_show_only_changes():
    t0 = datetime(2026, 12, 23, 14, 0, tzinfo=timezone.utc)
    rows = [SimpleNamespace(round=n, round_at=t0 + timedelta(minutes=5 * n), service="www", level=lvl,
                            max_level=4, problem="")
            for n, lvl in enumerate([4, 4, 1, 1, 4, 4], start=1)]
    lines = event_timeline.service_entries(rows)
    assert [(e.title, e.tone) for e in lines] == [("www down to 1/4", "warn"), ("www back up (4/4)", "good")]


def test_same_alert_within_five_minutes_is_one_line():
    t0 = datetime(2026, 12, 23, 14, 0, tzinfo=timezone.utc)

    def row(minute, src="172.16.13.10"):
        return SimpleNamespace(id=uuid4(), at=t0 + timedelta(minutes=minute), sid=1, src=src, dst="192.168.103.80",
                               dport=22, proto="TCP", category="scan", severity=2, signature="SSH scan")
    lines = event_timeline.alert_entries([row(0), row(3), row(6), row(20), row(1, src="172.16.13.11")])
    assert [(e.count, e.detail.split()[0]) for e in lines] == [(3, "172.16.13.10"), (1, "172.16.13.11"),
                                                                (1, "172.16.13.10")]


def test_a_network_two_teams_share_belongs_to_neither(db, world):
    _seat(db, world["acme"], 103)
    _seat(db, world["zeta"], 104)
    _seat(db, world["zeta"], 103)
    nets = range_sensor.team_networks(db, [world["acme"].id, world["zeta"].id])
    assert nets == {world["acme"].id: [], world["zeta"].id: ["192.168.104.0/24"]}


# ------------------------------------------------------------ the copy and the page

def test_alerts_are_copied_per_team_once(client, auth_as, world, db, checker, monkeypatch):
    sensor = _sensor(monkeypatch)
    _seat(db, world["acme"], 103)
    _seat(db, world["zeta"], 104)
    _running(client, auth_as, world, db)
    start = db.get(EventDefense, world["event"].id).started_at.timestamp()
    sensor.alerts = [_alert(start + 60, "192.168.103.80"), _alert(start + 90, "192.168.103.80"),
                     _alert(start + 120, "192.168.104.80", sid=2010937, dport=3389),
                     _alert(start - 600, "192.168.103.80")]          # before the start: not asked for

    auth_as(world["teacher"])
    page = client.get(_base(world) + "/timeline", params={"team_id": str(world["acme"].id)})
    assert page.status_code == 200, page.text
    body = page.json()
    assert body["sensor"]["networks"] == ["192.168.103.0/24"] and body["sensor"]["error"] == ""
    alerts = [e for e in body["entries"] if e["kind"] == "alert"]
    assert len(alerts) == 1 and alerts[0]["count"] == 2 and "192.168.103.80:22" in alerts[0]["detail"]

    client.get(_base(world) + "/timeline")                            # a second pull adds nothing
    rows = db.query(EventSensorAlert).filter(EventSensorAlert.event_id == world["event"].id).all()
    assert sorted((r.team_name, r.dport) for r in rows) == [("Acme", 22), ("Acme", 22), ("Zeta", 3389)]


def test_teams_see_their_own_timeline_only_after_the_end(client, auth_as, world, db, checker, monkeypatch):
    _sensor(monkeypatch)
    _seat(db, world["acme"], 103)
    _running(client, auth_as, world, db)
    db.add(EventRoundResult(event_id=world["event"].id, round=1, round_at=datetime.now(timezone.utc),
                            team_id=world["acme"].id, team_name="Acme", service="dns", level=0, max_level=4))
    db.flush()

    auth_as(world["alice"])
    assert client.get(_base(world) + "/timeline").status_code == 403
    auth_as(world["teacher"])
    assert client.post(_base(world) + "/end").json()["state"] == "ended"

    auth_as(world["alice"])
    mine = client.get(_base(world) + "/timeline")
    assert mine.status_code == 200 and mine.json()["team_name"] == "Acme"
    assert [t["name"] for t in mine.json()["teams"]] == ["Acme"]
    assert any(e["title"] == "dns down to 0/4" for e in mine.json()["entries"])
    assert client.get(_base(world) + "/timeline", params={"team_id": str(world["zeta"].id)}).status_code == 403


def test_white_cell_links_a_report_to_an_alert_of_that_team(client, auth_as, world, db, checker, monkeypatch):
    sensor = _sensor(monkeypatch)
    _seat(db, world["acme"], 103)
    _seat(db, world["zeta"], 104)
    _running(client, auth_as, world, db)
    start = db.get(EventDefense, world["event"].id).started_at.timestamp()
    sensor.alerts = [_alert(start + 60, "192.168.103.80"), _alert(start + 60, "192.168.104.80", dport=80)]
    auth_as(world["teacher"])
    client.get(_base(world) + "/timeline")

    auth_as(world["alice"])
    report = client.post(_base(world) + "/incidents", json={
        "team_id": str(world["acme"].id), "title": "SSH scan from red",
        "summary": "Saw a scan on port 22 in our firewall log."}).json()

    auth_as(world["teacher"])
    near = client.get(_base(world) + "/sensor-alerts", params={
        "team_id": str(world["acme"].id), "around": datetime.now(timezone.utc).isoformat()}).json()
    assert len(near) == 1 and near[0]["dport"] == 22
    zeta_alert = db.query(EventSensorAlert).filter(EventSensorAlert.team_name == "Zeta").one()
    wrong = client.put(_base(world) + f"/incidents/{report['id']}/alert", json={"alert_id": str(zeta_alert.id)})
    assert wrong.status_code == 422
    right = client.put(_base(world) + f"/incidents/{report['id']}/alert", json={"alert_id": near[0]["id"]})
    assert right.status_code == 200
    listed = client.get(_base(world) + "/incidents").json()
    assert listed[0]["alert_id"] == near[0]["id"]
    line = [e for e in client.get(_base(world) + "/timeline").json()["entries"] if e["kind"] == "incident"][0]
    assert line["links"] == [near[0]["id"]] and line["tone"] == "good"

    auth_as(world["alice"])
    assert client.get(_base(world) + "/incidents").json()[0]["alert_id"] is None   # white cell only


def test_a_sensor_that_is_down_is_shown_not_raised(client, auth_as, world, db, checker, monkeypatch):
    _sensor(monkeypatch)

    def down(path, params, timeout=20):
        raise range_sensor.SensorError("The range sensor is not answering (ConnectError)")
    monkeypatch.setattr(range_sensor, "call", down)
    _seat(db, world["acme"], 103)
    _running(client, auth_as, world, db)
    auth_as(world["teacher"])
    page = client.get(_base(world) + "/timeline")
    assert page.status_code == 200 and "not answering" in page.json()["sensor"]["error"]
    assert db.get(EventDefense, world["event"].id).sensor_pulled_until is None   # tries again next time


def test_a_team_with_no_seat_network_is_named(client, auth_as, world, db, checker, monkeypatch):
    _sensor(monkeypatch)
    _seat(db, world["acme"], 103)
    _running(client, auth_as, world, db)
    auth_as(world["teacher"])
    error = client.get(_base(world) + "/timeline").json()["sensor"]["error"]
    assert "No seat network for Zeta" in error
