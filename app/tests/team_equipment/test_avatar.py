# A player's own picture: uploads are re-drawn as clean 256x256 PNGs.

import io

from PIL import Image

from app.config import settings
from app.models.enums import RoleType

from .helpers import join, make_org, make_team, make_user


def _image(fmt="PNG", size=(640, 480), color=(200, 30, 30)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, format=fmt)
    return out.getvalue()


def _upload(client, data, name="me.png", ctype="image/png"):
    return client.put("/api/me/avatar", files={"file": (name, data, ctype)})


def test_upload_is_redrawn_as_square_png(client, db, auth_as, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    org = make_org(db)
    player = make_user(db, RoleType.player, org)
    db.commit()
    auth_as(player)

    # A JPEG with a second "file" glued on the end: only the picture survives.
    res = _upload(client, _image("JPEG") + b"<?php system($_GET['c']); ?>", "x.jpg", "image/jpeg")
    assert res.status_code == 200, res.text
    url = res.json()["avatar_url"]
    assert url.startswith("/uploads/avatars/") and url.endswith(".png")

    stored = tmp_path / "avatars" / url.rsplit("/", 1)[1]
    data = stored.read_bytes()
    assert b"php" not in data
    with Image.open(io.BytesIO(data)) as img:
        assert img.format == "PNG" and img.size == (256, 256)

    # /api/me reports it; a new upload replaces (and deletes) the old file.
    assert client.get("/api/me").json()["avatar_url"] == url
    res = _upload(client, _image(color=(0, 0, 200)))
    assert res.json()["avatar_url"] != url
    assert not stored.exists()

    # Remove it.
    assert client.delete("/api/me/avatar").status_code == 204
    assert client.get("/api/me").json()["avatar_url"] is None
    assert list((tmp_path / "avatars").iterdir()) == []


def test_refuses_what_is_not_a_picture(client, db, auth_as, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    org = make_org(db)
    player = make_user(db, RoleType.player, org)
    db.commit()
    auth_as(player)

    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    assert _upload(client, svg, "x.svg", "image/svg+xml").status_code == 400
    assert _upload(client, b"just text", "x.png").status_code == 400
    assert _upload(client, _image("BMP"), "x.bmp", "image/bmp").status_code == 400
    assert _upload(client, b"").status_code == 400


def test_teammates_see_pictures_and_instructor_can_take_one_down(client, db, auth_as, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    org = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    a = make_user(db, RoleType.player, org)
    b = make_user(db, RoleType.player, org)
    outsider = make_user(db, RoleType.player, make_org(db))
    team = make_team(db, org)
    join(db, team, a)
    join(db, team, b)
    db.commit()

    auth_as(a)
    url = _upload(client, _image()).json()["avatar_url"]

    auth_as(b)
    people = client.get("/api/me/teams").json()[0]["people"]
    assert {p["username"]: p["avatar_url"] for p in people}[a.username] == url

    # Another player, or someone from another org, cannot take it down.
    assert client.delete(f"/api/users/{a.id}/avatar").status_code == 403
    auth_as(outsider)
    assert client.delete(f"/api/users/{a.id}/avatar").status_code == 403

    auth_as(teacher)
    assert client.delete(f"/api/users/{a.id}/avatar").status_code == 204
    db.refresh(a)
    assert a.avatar_image is None


def test_username_cannot_be_changed_by_the_player(client, db, auth_as):
    org = make_org(db)
    player = make_user(db, RoleType.player, org)
    db.commit()
    auth_as(player)
    res = client.put(f"/api/users/{player.id}", json={"username": "newname"})
    assert res.status_code == 403
    db.refresh(player)
    assert player.username != "newname"
