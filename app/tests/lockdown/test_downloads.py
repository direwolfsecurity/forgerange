"""Add server: the installers and the container template a team starts with."""

import pytest
import requests

from app.services.lockdown import downloads
from app.services.lockdown.downloads import GB, KALI, UBUNTU, Downloads, newest
from app.services.practice.server_setup import SetupError

A, B, C = "a" * 64, "b" * 64, "c" * 64
UBUNTU_SUMS = (f"{A} *ubuntu-24.04.9-live-server-amd64.iso\n{B} *ubuntu-24.04.10-live-server-amd64.iso\n"
               f"{C} *ubuntu-24.04.11-desktop-amd64.iso\n")
KALI_SUMS = f"{A}  kali-linux-2026.3-installer-amd64.iso\n{B}  kali-linux-2026.3-installer-netinst-amd64.iso\n"
TEMPLATE = "ubuntu-24.04-standard_24.04-2_amd64.tar.zst"


class Server:
    def __init__(self, free=80 * GB, have=(), exits=None):
        self.free, self.have, self.exits, self.posts = free, have, exits or {}, []

    def get(self, path, /, **params):
        if path.endswith("/content"):
            return [{"volid": f"local:iso/{n}"} for n in self.have]
        if path.endswith("/local/status"):
            return {"avail": self.free}
        if path.endswith("/aplinfo"):
            return [{"template": TEMPLATE}, {"template": "ubuntu-22.04-standard_22.04-1_amd64.tar.zst"}]
        if "/tasks/" in path:
            return self.exits.get(path.split("/tasks/")[1].split("/")[0], {"status": "running"})
        raise AssertionError(path)

    def post(self, path, data=None):
        self.posts.append((path, data))
        return f"UPID{len(self.posts)}"


@pytest.fixture(autouse=True)
def pages(monkeypatch):
    monkeypatch.setattr(downloads, "fetch_text", lambda url: KALI_SUMS if "kali" in url else UBUNTU_SUMS)


def run(server, kali=False):
    got = Downloads(server, "pve-a", pause=lambda s: None)
    got.run(kali=kali)
    return got


def test_the_newest_server_installer_is_picked():
    assert newest(UBUNTU, UBUNTU_SUMS) == ("ubuntu-24.04.10-live-server-amd64.iso", B)
    assert newest(KALI, KALI_SUMS) == ("kali-linux-2026.3-installer-amd64.iso", A)
    with pytest.raises(SetupError):
        newest(UBUNTU, "<html>moved</html>")


def test_each_is_downloaded_with_its_checksum():
    server = Server()
    got = run(server, kali=True)
    assert len(got.started) == 3 and not got.failed
    assert server.posts[0] == ("nodes/pve-a/aplinfo", {"storage": "local", "template": TEMPLATE})
    path, data = server.posts[1]
    assert path == "nodes/pve-a/storage/local/download-url"
    assert data["url"] == "https://releases.ubuntu.com/24.04/ubuntu-24.04.10-live-server-amd64.iso"
    assert (data["checksum"], data["checksum-algorithm"]) == (B, "sha256")


def test_kali_only_when_asked_and_nothing_twice():
    server = Server(have=[TEMPLATE, "ubuntu-24.04.10-live-server-amd64.iso"])
    got = run(server)
    assert server.posts == [] and len(got.already) == 2 and not got.failed


def test_a_small_disk_is_never_filled():
    server = Server(free=16 * GB)
    got = run(server, kali=True)
    assert got.started == ["Ubuntu 24.04 container template", "Ubuntu Server 24.04 installer"]
    assert "not enough room" in got.failed[0]


def test_forgerange_without_internet_still_starts_the_template(monkeypatch):
    def offline(url):
        raise requests.ConnectionError("no")
    monkeypatch.setattr(downloads, "fetch_text", offline)
    got = run(Server())
    assert got.started == ["Ubuntu 24.04 container template"]
    assert "could not reach" in got.failed[0]


def test_a_server_without_internet_says_so():
    got = run(Server(exits={"UPID2": {"status": "stopped", "exitstatus": "download failed"}}))
    assert "the server could not download it (download failed)" in got.failed[0]
    assert got.started == ["Ubuntu 24.04 container template"]
