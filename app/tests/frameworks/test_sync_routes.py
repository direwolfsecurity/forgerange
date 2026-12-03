"""Check, apply, re-check, browse, and who may do it."""

import pytest

from app.models.enums import RoleType
from app.models.framework_catalog import FrameworkItem, FrameworkLink, FrameworkSync
from app.services.frameworks import sync as catalog_sync

from .helpers import attack_files, make_org, make_user, zip_of


@pytest.fixture(autouse=True)
def work_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("FORGERANGE_WORK_DIR", str(tmp_path))


@pytest.fixture(autouse=True)
def empty_catalogs(db):
    """Start each test with nothing loaded (rolled back after the test)."""
    db.query(FrameworkLink).delete()
    db.query(FrameworkSync).delete()
    db.query(FrameworkItem).delete()
    db.flush()


def upload(client, key, files):
    return client.post(
        f"/api/frameworks/catalogs/{key}/upload",
        files=[("files", (name, data, "application/octet-stream")) for name, data in files.items()],
    )


def test_check_apply_and_recheck(client, db, auth_as):
    admin = make_user(db, RoleType.admin, make_org(db))
    auth_as(admin)

    r = upload(client, "attack", {"attack.zip": zip_of(attack_files())})
    assert r.status_code == 200, r.text
    check = r.json()
    assert check["status"] == "checked" and check["source"] == "upload"
    assert check["summary"]["first_load"] is True
    assert check["summary"]["added"] == check["summary"]["items"]
    assert check["by"] == admin.username
    # Nothing is loaded until apply.
    assert db.query(FrameworkItem).count() == 0

    r = client.post(f"/api/frameworks/syncs/{check['id']}/apply")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "applied"
    assert client.post(f"/api/frameworks/syncs/{check['id']}/apply").status_code == 409

    r = client.get("/api/frameworks/catalogs")
    attack_row = next(c for c in r.json()["catalogs"] if c["key"] == "attack")
    assert attack_row["version"] == "1.0"
    assert attack_row["kinds"]["technique"] == 3
    assert r.json()["can_sync"] is True

    # A new release: one technique renamed, the sub-techniques removed.
    r = upload(client, "attack", attack_files(version="2.0", extra_technique=False, technique_name="Renamed"))
    summary = r.json()["summary"]
    assert summary["version_from"] == "1.0" and summary["version_to"] == "2.0"
    assert summary["changed"] == 3 and summary["gone"] == 3 and summary["added"] == 0
    assert client.post(f"/api/frameworks/syncs/{r.json()['id']}/apply").status_code == 200

    # Never deleted: the gone sub-technique keeps its row, marked not in latest.
    r = client.get("/api/frameworks/catalogs/attack/items/T1046.001")
    assert r.status_code == 200 and r.json()["in_latest"] is False
    r = client.get("/api/frameworks/catalogs/attack/items", params={"q": "T1046"})
    assert [i["external_id"] for i in r.json()["items"]] == ["T1046"]
    r = client.get("/api/frameworks/catalogs/attack/items", params={"q": "T1046", "include_retired": True})
    assert r.json()["total"] == 2

    detail = client.get("/api/frameworks/catalogs/attack/items/T1046").json()
    assert detail["name"] == "Renamed" and detail["first_version"] == "1.0" and detail["last_version"] == "2.0"
    assert {"kind": "in-tactic", "ref": "attack:TA0007", "name": "Discovery", "note": ""} in detail["links_out"]
    assert any(l["ref"] == "attack:G0001" and l["note"] for l in detail["links_in"])

    r = client.get("/api/frameworks/lookup", params={"refs": "attack:T1046,attack:T9999,cwe:CWE-79"})
    assert [f["ref"] for f in r.json()["found"]] == ["attack:T1046"]
    assert r.json()["unknown"] == ["attack:T9999", "cwe:CWE-79"]


def test_a_new_check_replaces_the_open_one(client, db, auth_as):
    auth_as(make_user(db, RoleType.admin, make_org(db)))
    first = upload(client, "attack", attack_files()).json()
    second = upload(client, "attack", attack_files()).json()
    assert db.get(FrameworkSync, first["id"]).status == "replaced"
    assert client.post(f"/api/frameworks/syncs/{first['id']}/apply").status_code == 409
    assert client.post(f"/api/frameworks/syncs/{second['id']}/apply").status_code == 200


def test_bad_upload_is_logged_and_explained(client, db, auth_as):
    auth_as(make_user(db, RoleType.admin, make_org(db)))
    files = attack_files()
    files.pop("mobile-attack-1.0.json")
    r = upload(client, "attack", files)
    assert r.status_code == 422 and "mobile-attack" in r.json()["detail"]
    row = client.get("/api/frameworks/catalogs").json()["catalogs"][0]
    assert row["key"] == "attack" and row["last_failed"]["status"] == "failed"
    assert upload(client, "nope", files).status_code == 404


def test_offline_server_gets_a_plain_message(client, db, auth_as, monkeypatch):
    auth_as(make_user(db, RoleType.admin, make_org(db)))
    from app.services.frameworks import fetch

    def no_network(url):
        raise fetch.CatalogError(f"Could not reach {url}: ConnectionError. Is the server online?")

    monkeypatch.setattr("app.services.frameworks.car.http_get", no_network)
    r = client.post("/api/frameworks/catalogs/car/check")
    assert r.status_code == 422 and "Is the server online?" in r.json()["detail"]


def test_instructor_can_browse_not_sync(client, db, auth_as):
    org = make_org(db)
    auth_as(make_user(db, RoleType.instructor, org))
    r = client.get("/api/frameworks/catalogs")
    assert r.status_code == 200 and r.json()["can_sync"] is False
    assert upload(client, "attack", attack_files()).status_code == 403
    assert client.post("/api/frameworks/catalogs/attack/check").status_code == 403

    auth_as(make_user(db, RoleType.player, org))
    assert client.get("/api/frameworks/catalogs").status_code == 403


def test_work_files_are_cleaned_up(client, db, auth_as, tmp_path):
    auth_as(make_user(db, RoleType.admin, make_org(db)))
    check = upload(client, "attack", attack_files()).json()
    path = catalog_sync.work_dir() / f"{check['id']}.json.gz"
    assert path.is_file()
    client.post(f"/api/frameworks/syncs/{check['id']}/apply")
    assert not path.exists()
