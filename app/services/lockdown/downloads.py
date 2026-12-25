# app/services/lockdown/downloads.py
#
# Something to build with on day one: the Ubuntu Server installer, the Ubuntu
# container template and, when asked, the Kali installer, on a team's server.
#
# Proxmox downloads them itself, in the background, and checks each installer
# against the checksum its maker publishes. Both ForgeRange and the server need
# the internet for it. One that can't be had never stops the others.

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Callable
from urllib.parse import quote

import requests

from app.services.lockdown import target
from app.services.practice.server_setup import SetupError

GB = 1024 ** 3
KEEP_FREE = 10 * GB                  # never fill the server's own disk
SETTLE_SECONDS = 6                   # a server without internet fails within this
TEMPLATE = re.compile(r"ubuntu-24\.04-standard_.*_amd64\.tar\.\w+")


@dataclass(frozen=True)
class Installer:
    name: str
    folder: str                      # holds the file and its SHA256SUMS
    file: re.Pattern
    size: int                        # about, for the free space check


UBUNTU = Installer("Ubuntu Server 24.04 installer", "https://releases.ubuntu.com/24.04/",
                   re.compile(r"ubuntu-24\.04[\d.]*-live-server-amd64\.iso"), 4 * GB)
KALI = Installer("Kali installer", "https://cdimage.kali.org/current/",
                 re.compile(r"kali-linux-[\d.]+\w*-installer-amd64\.iso"), 5 * GB)


def fetch_text(url: str) -> str:
    """Seam for tests."""
    response = requests.get(url, timeout=15, headers={"User-Agent": "ForgeRange"})
    response.raise_for_status()
    return response.text


def _version(file: str) -> list[int]:
    return [int(n) for n in re.findall(r"\d+", file)]


def newest(installer: Installer, sums: str) -> tuple[str, str]:
    """The newest matching file in a SHA256SUMS list, and its checksum."""
    found = [(m[2], m[1]) for m in re.finditer(r"^([0-9a-f]{64}) [ *](\S+)$", sums, re.MULTILINE)
             if installer.file.fullmatch(m[2])]
    if not found:
        raise SetupError("its download page does not list it")
    return max(found, key=lambda f: _version(f[0]))


class Downloads:
    def __init__(self, api, node: str, *, pause: Callable[[float], None] = time.sleep):
        self.api, self.node, self.pause = api, node, pause
        self.storage = f"nodes/{node}/storage/{target.ISO_STORAGE}"
        self.started: list[str] = []
        self.already: list[str] = []
        self.failed: list[str] = []
        self.tasks: dict[str, str] = {}

    def run(self, *, kali: bool) -> None:
        try:
            self.have = {str(v.get("volid", "")).split("/")[-1] for v in self.api.get(f"{self.storage}/content") or []}
            self.free = int((self.api.get(f"{self.storage}/status") or {}).get("avail") or 0)
        except SetupError as e:
            self.failed.append(f"The storage {target.ISO_STORAGE} could not be read: {e}")
            return
        self._try("Ubuntu 24.04 container template", self._template)
        for installer in (UBUNTU, KALI) if kali else (UBUNTU,):
            self._try(installer.name, lambda i=installer: self._installer(i))
        self._look_again()

    def _try(self, name: str, work: Callable[[], str | None]) -> None:
        try:
            task = work()
        except requests.RequestException:
            self.failed.append(f"{name}: ForgeRange could not reach its download page")
        except SetupError as e:
            self.failed.append(f"{name}: {str(e)[:200]}")
        else:
            if task is None:
                self.already.append(name)
            else:
                self.tasks[name] = task

    def _template(self) -> str | None:
        names = [t["template"] for t in self.api.get(f"nodes/{self.node}/aplinfo") or []
                 if TEMPLATE.fullmatch(str(t.get("template")))]
        if not names:
            raise SetupError("Proxmox does not list it yet. Run pveam update on the server")
        name = max(names, key=_version)
        if name in self.have:
            return None
        self._room(GB)
        return str(self.api.post(f"nodes/{self.node}/aplinfo", {"storage": target.ISO_STORAGE, "template": name}))

    def _installer(self, installer: Installer) -> str | None:
        file, checksum = newest(installer, fetch_text(installer.folder + "SHA256SUMS"))
        if file in self.have:
            return None
        self._room(installer.size)
        return str(self.api.post(f"{self.storage}/download-url", {
            "content": "iso", "url": installer.folder + file, "filename": file,
            "checksum": checksum, "checksum-algorithm": "sha256"}))

    def _room(self, size: int) -> None:
        if self.free - size < KEEP_FREE:
            raise SetupError(f"not enough room, {self.free // GB} GB is free on {target.ISO_STORAGE}")
        self.free -= size

    def _look_again(self) -> None:
        """A server that can't reach the internet fails at once: say so now."""
        if self.tasks:
            self.pause(SETTLE_SECONDS)
        for name, task in self.tasks.items():
            try:
                now = self.api.get(f"nodes/{self.node}/tasks/{quote(task, safe='')}/status") or {}
            except SetupError:
                now = {}
            if now.get("status") == "stopped" and now.get("exitstatus") != "OK":
                self.failed.append(f"{name}: the server could not download it ({str(now.get('exitstatus'))[:150]})")
            else:
                self.started.append(name)
