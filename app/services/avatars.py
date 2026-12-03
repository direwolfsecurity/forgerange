# app/services/avatars.py
#
# A player's picture. Players are on a network they are allowed to attack, so
# an upload is never stored as sent: Pillow opens it, takes the first frame,
# crops it square and draws a brand-new 256x256 PNG. Whatever else was in the
# file (scripts, a second file glued on, EXIF with a location) is gone.
# SVG is refused: it can carry script.

from __future__ import annotations

import io
import secrets
from pathlib import Path
from typing import Optional

from fastapi import HTTPException
from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import settings

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 40_000_000  # refuse "decompression bombs" (tiny file, huge image)
SIZE = 256
ALLOWED_FORMATS = {"PNG", "JPEG", "GIF", "WEBP"}


def avatar_dir() -> Path:
    path = Path(settings.UPLOAD_DIR) / "avatars"
    path.mkdir(parents=True, exist_ok=True)
    return path


def render_avatar(data: bytes) -> bytes:
    """Any PNG, JPEG, GIF or WebP -> a clean 256x256 PNG. 400 if it is not one."""
    if not data:
        raise HTTPException(status_code=400, detail="The file is empty")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="The picture is too big (5 MB at most)")
    try:
        with Image.open(io.BytesIO(data)) as img:
            if img.format not in ALLOWED_FORMATS:
                raise HTTPException(status_code=400, detail="Use a PNG, JPEG, GIF or WebP picture")
            width, height = img.size
            if width * height > MAX_PIXELS:
                raise HTTPException(status_code=400, detail="The picture has too many pixels")
            img.seek(0)  # first frame of an animated GIF/WebP
            img = ImageOps.exif_transpose(img)  # phone photos: turn them upright
            img = img.convert("RGBA")
            img = ImageOps.fit(img, (SIZE, SIZE), method=Image.Resampling.LANCZOS)
            out = io.BytesIO()
            img.save(out, format="PNG", optimize=True)  # no metadata is copied
            return out.getvalue()
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(status_code=400, detail="That file is not a picture ForgeRange can read")


def save_avatar(user, data: bytes) -> None:
    """Store a new picture for this user and drop the old one. The caller commits."""
    png = render_avatar(data)
    name = f"{user.id}-{secrets.token_hex(4)}.png"  # a new name each time: browsers re-fetch it
    (avatar_dir() / name).write_bytes(png)
    old = user.avatar_image
    user.avatar_image = name
    remove_file(old)


def clear_avatar(user) -> None:
    old = user.avatar_image
    user.avatar_image = None
    remove_file(old)


def remove_file(name: Optional[str]) -> None:
    if not name or "/" in name or "\\" in name or name.startswith("."):
        return
    try:
        (avatar_dir() / name).unlink()
    except FileNotFoundError:
        pass
