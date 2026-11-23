# The node health check: the one implementation behind "Test connection" and
# the background loop. Proxmox is faked; the DB is the rolled-back test DB.

import pytest
from sqlalchemy import text

from runtime import node_health
from runtime.node_health import check_node, run_once
from runtime.proxmox_client import (
    ProxmoxAuthFailed,
    ProxmoxDecryptFailed,
    ProxmoxTLSMismatch,
    ProxmoxUnreachable,
)

from .helpers import make_node

FP = ":".join(["AA"] * 32)


def _row(db, node):
    return db.execute(
        text("SELECT status, last_checked FROM forgerange.proxmox_nodes WHERE id = :n"),
        {"n": node},
    ).one()


def _node(db, name="n"):
    from app.models import ProxmoxNode

    return db.get(ProxmoxNode, make_node(db, name))


def _ok(node_id):
    return object()


def _raising(err):
    def make(node_id):
        raise err

    return make


def _fp(value):
    return lambda api_url: value


def test_a_reachable_node_is_online_and_stamped(db):
    node = _node(db)
    res = check_node(db, node, make_client=_ok, fetch_fp=_fp(FP))
    assert (res.status, res.http_status, res.pinned) == ("online", 200, False)
    assert res.observed_fingerprint == FP
    row = _row(db, node.id)
    assert row.status == "online" and row.last_checked is not None


@pytest.mark.parametrize(
    "error, status, http",
    [
        (ProxmoxUnreachable("no route"), "unreachable", 503),
        (ProxmoxAuthFailed("no"), "auth_failed", 401),
        (ProxmoxTLSMismatch("changed"), "tls_mismatch", 502),
        (ProxmoxDecryptFailed("key"), "decrypt_failed", 500),
        (RuntimeError("boom"), "error", 502),
    ],
)
def test_each_failure_maps_to_a_status_and_is_recorded(db, error, status, http):
    node = _node(db)
    res = check_node(db, node, make_client=_raising(error), fetch_fp=_fp(FP))
    assert (res.status, res.http_status) == (status, http)
    assert _row(db, node.id).status == status


def test_an_unreadable_certificate_does_not_fail_the_check(db):
    node = _node(db)

    def boom(api_url):
        raise OSError("refused")

    res = check_node(db, node, make_client=_ok, fetch_fp=boom)
    assert res.status == "online" and res.observed_fingerprint is None


def test_tls_mismatch_detail_names_what_the_node_now_presents(db):
    node = _node(db)
    res = check_node(db, node, make_client=_raising(ProxmoxTLSMismatch("x")), fetch_fp=_fp(FP))
    assert FP in res.detail


def test_run_once_checks_every_node_and_one_failure_does_not_stop_the_rest(db):
    a, b, c = _node(db, "a"), _node(db, "b"), _node(db, "c")

    def make(node_id):
        if str(node_id) == str(b.id):
            raise ProxmoxUnreachable("down")
        return object()

    results = run_once(db, make_client=make, fetch_fp=_fp(FP))
    by = {str(r.node_id): r.status for r in results}
    assert by[str(a.id)] == "online"
    assert by[str(b.id)] == "unreachable"
    assert by[str(c.id)] == "online"
    assert _row(db, c.id).status == "online"


def test_pinned_flag_reflects_the_stored_fingerprint(db):
    node = _node(db)
    node.tls_fingerprint = FP
    db.flush()
    res = check_node(db, node, make_client=_ok, fetch_fp=_fp(FP))
    assert res.pinned is True


def test_a_node_that_refused_our_credentials_is_not_hammered(db):
    # Repeated bad logins can lock the Proxmox account, so a node already in
    # auth_failed (or decrypt_failed) is left alone until the back-off passes.
    from datetime import datetime

    bad = _node(db, "bad")
    bad.status, bad.last_checked = "auth_failed", datetime.utcnow()
    good = _node(db, "good")
    db.flush()
    seen = []

    def make(node_id):
        seen.append(str(node_id))
        return object()

    results = run_once(db, make_client=make, fetch_fp=_fp(FP), backoff_s=600)
    assert str(bad.id) not in seen and str(good.id) in seen
    checked = {str(r.node_id) for r in results}
    assert str(good.id) in checked and str(bad.id) not in checked


def test_the_back_off_expires(db):
    from datetime import datetime, timedelta

    bad = _node(db, "bad")
    bad.status = "auth_failed"
    bad.last_checked = datetime.utcnow() - timedelta(seconds=601)
    db.flush()
    results = run_once(db, make_client=_ok, fetch_fp=_fp(FP), backoff_s=600)
    assert [r.status for r in results if str(r.node_id) == str(bad.id)] == ["online"]
