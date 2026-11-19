# POST /api/sessions/ refusals. They never reach the runtime stack, so no
# session is created. (The allowed paths are covered by assert_can_play unit
# tests in tests/sessions/test_start_session_authz.py.)

from uuid import uuid4

from app.models.enums import RoleType

from .helpers import make_experience, make_org, make_real_user



def test_the_route_refuses_another_orgs_player_and_a_draft_global(client, auth_as, db):
    mine, theirs = make_org(db), make_org(db)
    player = make_real_user(db, RoleType.player, mine.id)
    auth_as(player)

    other = make_experience(db, org_id=theirs.id, lifecycle_state="operational")
    r = client.post("/api/sessions/", json={"experience_id": str(other.id)})
    assert r.status_code == 403

    draft_global = make_experience(db, org_id=None, lifecycle_state="draft")
    r = client.post("/api/sessions/", json={"experience_id": str(draft_global.id)})
    assert r.status_code == 403

    r = client.post("/api/sessions/", json={"experience_id": str(uuid4())})
    assert r.status_code == 404
