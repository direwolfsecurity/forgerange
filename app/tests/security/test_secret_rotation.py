# Re-encrypting stored Proxmox passwords under a new Fernet key. Reports which
# key each row currently uses, never prints a secret, and writes nothing unless
# every row can be read. Runs in the rolled-back test DB (the live node row is
# excluded via `only`: it is encrypted under the real key, not the test keys).

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import text

from app.core.fernet_keys import build_multifernet
from app.services.secret_rotation import RotationAborted, rotate_nodes

NEW, OLD = Fernet.generate_key().decode(), Fernet.generate_key().decode()
BOTH = f"{NEW},{OLD}"  # the FORGERANGE_FERNET_KEY value during a rotation


def _node(db, name, token):
    return db.execute(
        text(
            "INSERT INTO forgerange.proxmox_nodes"
            " (name, ip_address, api_url, username, password_encrypted)"
            " VALUES (:name, '10.0.0.9', 'https://10.0.0.9:8006/api2/json', 'root@pam', :t)"
            " RETURNING id"
        ),
        {"name": name, "t": token},
    ).scalar_one()


def _token(db, nid):
    return db.execute(
        text("SELECT password_encrypted FROM forgerange.proxmox_nodes WHERE id = :n"),
        {"n": nid},
    ).scalar_one()


def _enc(key, plaintext=b"pw"):
    return Fernet(key.encode()).encrypt(plaintext).decode()


def test_dry_run_reports_key_positions_and_writes_nothing(db):
    a = _node(db, "a", _enc(OLD))
    b = _node(db, "b", _enc(NEW))
    before = _token(db, a)

    report = rotate_nodes(db.connection(), BOTH, apply=False, only={a, b})

    by = {r.node_id: r for r in report.rows}
    assert (by[a].key_position, by[a].action) == (1, "rotate")
    assert (by[b].key_position, by[b].action) == (0, "current")
    assert report.changed == {}  # a dry run changes nothing
    assert _token(db, a) == before


def test_apply_rotates_only_rows_not_already_on_the_newest_key(db):
    a = _node(db, "a", _enc(OLD, b"secret-a"))
    b = _node(db, "b", _enc(NEW))
    untouched, old_a = _token(db, b), _token(db, a)

    report = rotate_nodes(db.connection(), BOTH, apply=True, only={a, b})

    assert set(report.changed) == {a}
    assert report.changed[a] == old_a  # the OLD token is kept, for the backup
    assert build_multifernet(NEW).decrypt(_token(db, a).encode()) == b"secret-a"
    assert _token(db, b) == untouched  # no pointless rewrite


def test_a_second_run_has_nothing_to_do(db):
    a = _node(db, "a", _enc(OLD))
    rotate_nodes(db.connection(), BOTH, apply=True, only={a})
    again = rotate_nodes(db.connection(), BOTH, apply=True, only={a})
    assert again.changed == {} and again.rows[0].action == "current"


def test_one_undecryptable_row_aborts_everything_and_writes_nothing(db):
    a = _node(db, "a", _enc(OLD))
    bad = _node(db, "bad", _enc(Fernet.generate_key().decode()))  # some other key
    before = _token(db, a)

    with pytest.raises(RotationAborted) as e:
        rotate_nodes(db.connection(), BOTH, apply=True, only={a, bad})

    assert "bad" in str(e.value)
    assert _token(db, a) == before  # the good row was not rotated either


def test_the_report_never_contains_a_token_or_a_password(db):
    a = _node(db, "a", _enc(OLD, b"hunter2-very-secret"))
    report = rotate_nodes(db.connection(), BOTH, apply=False, only={a})
    shown = repr(report.rows) + str(report.summary())
    assert "hunter2" not in shown and _token(db, a) not in shown
