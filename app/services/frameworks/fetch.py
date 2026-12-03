"""Download helper for the Sync button."""

from __future__ import annotations

import io
import zipfile

import requests

from .catalog import CatalogError

MAX_BYTES = 300 * 1024 * 1024
TIMEOUT_SECONDS = 120


def http_get(url: str) -> bytes:
    """Fetch one file. Raises CatalogError with a plain message."""
    try:
        response = requests.get(
            url, timeout=TIMEOUT_SECONDS, stream=True, headers={"User-Agent": "ForgeRange framework sync"}
        )
    except requests.RequestException as error:
        raise CatalogError(f"Could not reach {url}: {error.__class__.__name__}. Is the server online?") from error
    if response.status_code != 200:
        raise CatalogError(f"{url} answered {response.status_code}.")
    chunks = []
    size = 0
    for chunk in response.iter_content(chunk_size=1024 * 1024):
        size += len(chunk)
        if size > MAX_BYTES:
            raise CatalogError(f"{url} is bigger than {MAX_BYTES // (1024 * 1024)} MB.")
        chunks.append(chunk)
    return b"".join(chunks)


def unzip_all(files: dict[str, bytes]) -> dict[str, bytes]:
    """Open any .zip among the files, so a teacher can upload one zip."""
    out: dict[str, bytes] = {}
    for name, data in files.items():
        if name.lower().endswith(".zip") or data[:4] == b"PK\x03\x04":
            try:
                with zipfile.ZipFile(io.BytesIO(data)) as archive:
                    for info in archive.infolist():
                        if info.is_dir() or info.file_size > MAX_BYTES:
                            continue
                        base = info.filename.rsplit("/", 1)[-1]
                        if base and not base.startswith("."):
                            out[base] = archive.read(info)
            except zipfile.BadZipFile as error:
                raise CatalogError(f"{name} is not a readable zip file.") from error
        else:
            out[name] = data
    return out
