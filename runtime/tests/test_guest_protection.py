# ProxmoxClient refuses to stop or destroy a guest marked platform/development
# (proxmox_guest_marks), and fails closed when the mark cannot be read.
# No network, no DB: the client is built without logging in.

import pytest

from runtime.proxmox_client import ProtectedGuestError, ProxmoxClient


class Spy(ProxmoxClient):
    def __init__(self, purpose=None, error=None):  # skip login
        self.node_id = "n"
        self._purpose, self._error = purpose, error
        self.calls = []

    def _guest_purpose(self, vmid):
        if self._error:
            raise self._error
        return self._purpose

    def _node(self, hostname=None):
        return "pve"

    def _post(self, path, data=None):
        self.calls.append(("POST", path))
        return None


@pytest.mark.parametrize("purpose", ["platform", "development", "city"])
def test_marked_guests_are_not_stopped_or_destroyed(purpose):
    c = Spy(purpose)
    with pytest.raises(ProtectedGuestError, match=purpose):
        c.stop_vm(100)
    with pytest.raises(ProtectedGuestError, match=purpose):
        c.destroy_vm(100)
    assert c.calls == []  # nothing reached Proxmox


def test_unmarked_guest_is_stopped_normally():
    c = Spy(None)
    c.stop_vm(100)
    assert c.calls == [("POST", "nodes/pve/qemu/100/status/stop")]


def test_unreadable_mark_fails_closed():
    c = Spy(error=RuntimeError("relation does not exist"))
    with pytest.raises(ProtectedGuestError, match="could not check"):
        c.stop_vm(100)
    with pytest.raises(ProtectedGuestError, match="could not check"):
        c.destroy_vm(100)
    assert c.calls == []
