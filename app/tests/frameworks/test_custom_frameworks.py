"""Your own frameworks: add one, load it from a CSV, browse it, remove it."""

import pytest

from app.models.enums import RoleType
from app.models.framework import Framework
from app.models.framework_catalog import FrameworkItem
from app.services.frameworks import custom
from app.services.frameworks.catalog import CatalogError
from app.services.learn.packs import FRAMEWORK_REF

from .helpers import make_org, make_user

TASKS = (
    "id,name,kind,parent\n"
    "500,Network Technologies,section,\n"
    "501,\"Explain the function of the TCP/IP protocol suite, such as FTP, DHCP, DNS.\",task,500\n"
    "502,Identify commonly used TCP and UDP default ports.,task,500\n"
).encode("utf-8-sig")


@pytest.fixture(autouse=True)
def work_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("FORGERANGE_WORK_DIR", str(tmp_path))


@pytest.fixture(autouse=True)
def no_test_framework(db):
    db.query(Framework).filter(Framework.key.in_(["cte", "tst"])).delete(synchronize_session=False)
    db.flush()


def upload(client, key, name, data):
    return client.post(f"/api/frameworks/catalogs/{key}/upload",
                       files=[("files", (name, data, "text/csv"))])


def test_parse_reads_items_and_parents():
    catalog = custom.parse("cte", {"tasks.csv": TASKS})
    assert set(catalog.items) == {"500", "501", "502"}
    assert catalog.items["501"].parent == "500"
    assert catalog.items["501"].kind == "task"
    assert catalog.items["500"].kind == "section"
    assert catalog.version.startswith("csv ")


def test_parse_explains_bad_files():
    with pytest.raises(CatalogError, match="at least id and name"):
        custom.parse("cte", {"t.csv": b"number,text\n1,a\n"})
    with pytest.raises(CatalogError, match="used twice"):
        custom.parse("cte", {"t.csv": b"id,name\n1,a\n1,b\n"})
    with pytest.raises(CatalogError, match="not found"):
        custom.parse("cte", {"t.csv": b"id,name,parent\n1,a,9\n"})
    with pytest.raises(CatalogError, match="one .csv"):
        custom.parse("cte", {"t.json": b"{}"})


def test_parse_takes_windows_1252():
    catalog = custom.parse("cte", {"t.csv": "id,name\n1,café – tea\n".encode("cp1252")})
    assert catalog.items["1"].name == "café – tea"


def test_keys():
    assert custom.key_problem("cte") is None
    assert custom.key_problem("attack")
    assert custom.key_problem("CTE")
    assert custom.key_problem("c")


def test_pack_refs_accept_custom_keys_but_keep_mitre_strict():
    assert FRAMEWORK_REF.match("cte:502")
    assert FRAMEWORK_REF.match("attack:T1046")
    assert not FRAMEWORK_REF.match("attack:502")
    assert not FRAMEWORK_REF.match("cwe:79")


def test_add_load_browse_remove(client, db, auth_as):
    auth_as(make_user(db, RoleType.admin, make_org(db)))

    r = client.post("/api/frameworks/custom", json={"key": "cte", "name": "CTE task list"})
    assert r.status_code == 201, r.text
    assert r.json()["custom"] is True and r.json()["items"] == 0
    assert client.post("/api/frameworks/custom", json={"key": "cte", "name": "again"}).status_code == 409
    assert client.post("/api/frameworks/custom", json={"key": "attack", "name": "x"}).status_code == 422

    # No online source: it says to upload.
    assert client.post("/api/frameworks/catalogs/cte/check").status_code == 422

    r = upload(client, "cte", "tasks.csv", TASKS)
    assert r.status_code == 200, r.text
    assert r.json()["summary"]["added"] == 3
    assert client.post(f"/api/frameworks/syncs/{r.json()['id']}/apply").status_code == 200

    row = next(c for c in client.get("/api/frameworks/catalogs").json()["catalogs"] if c["key"] == "cte")
    assert row["custom"] is True
    assert row["kinds"] == {"section": 1, "task": 2}

    r = client.get("/api/frameworks/catalogs/cte/items", params={"q": "ports"})
    assert [i["ref"] for i in r.json()["items"]] == ["cte:502"]
    r = client.get("/api/frameworks/lookup", params={"refs": "cte:502,cte:999,attack:T1046"})
    assert [i["ref"] for i in r.json()["found"]] == ["cte:502"]

    r = upload(client, "cte", "bad.csv", b"id,name\n1,\n")
    assert r.status_code == 422 and "no name" in r.json()["detail"]

    assert client.delete("/api/frameworks/custom/cte").status_code == 204
    assert db.query(Framework).filter(Framework.key == "cte").first() is None
    assert db.query(FrameworkItem).filter(FrameworkItem.external_id == "502").count() == 0
    assert client.delete("/api/frameworks/custom/attack").status_code == 422


def test_instructor_cannot_add(client, db, auth_as):
    auth_as(make_user(db, RoleType.instructor, make_org(db)))
    assert client.post("/api/frameworks/custom", json={"key": "tst", "name": "x"}).status_code == 403
