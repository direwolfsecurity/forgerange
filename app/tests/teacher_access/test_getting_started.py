"""Getting started on a teacher's Home: counts for their own school only."""

import pytest

from app.models import TeamAsset
from app.models.enums import RoleType
from app.models.range_asset import RangeAsset
from app.models.school_class import SchoolClass

from ..paths.helpers import make_org, make_team, make_user


@pytest.fixture
def school(db):
    org = make_org(db)
    return org, make_user(db, RoleType.instructor, org)


def test_getting_started_counts_only_the_own_school(client, db, auth_as, school):
    org, teacher = school
    other = make_org(db)
    make_team(db, other, make_user(db, RoleType.player, other), name="Elsewhere")
    auth_as(teacher)
    got = client.get("/api/getting-started").json()
    assert (got["classes"], got["players"], got["teams"], got["teams_with_server"]) == (0, 0, 0, 0)
    assert got["can_add_server"] is False

    team = make_team(db, org, make_user(db, RoleType.player, org), name="Acme")
    box = RangeAsset(name="pve-started", kind="hypervisor", zone="seat")
    db.add_all([box, SchoolClass(name="Security", org_id=org.id)])
    db.flush()
    db.add(TeamAsset(asset_id=box.id, team_id=team.id))
    db.flush()
    got = client.get("/api/getting-started").json()
    assert (got["classes"], got["players"], got["teams"], got["teams_with_server"]) == (1, 1, 1, 1)
    assert got["has_server"] is True


def test_getting_started_is_not_for_players(client, db, auth_as, school):
    auth_as(make_user(db, RoleType.player, school[0]))
    assert client.get("/api/getting-started").status_code == 403
