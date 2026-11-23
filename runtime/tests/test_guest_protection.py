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


# --- destroy_vm: Proxmox rejects a body on DELETE (501), options go in the query ---

def test_destroy_sends_its_options_as_query_parameters_not_a_body():
    from types import SimpleNamespace

    class Recorder(ProxmoxClient):
        def __init__(self):
            self.node_id = "n"
            self.auth = SimpleNamespace(
                base_api_url="https://pve/api2/json", csrf_token="c", pve_auth_cookie="t"
            )
            self.sent = []

        def _guest_purpose(self, vmid):
            return None

        def _node(self, hostname=None):
            return "pve"

        def _headers(self, *, include_csrf):
            return {}

        def _send(self, method, url, **kwargs):
            self.sent.append((method, url, kwargs))
            return SimpleNamespace(status_code=200, json=lambda: {"data": None})

    c = Recorder()
    c.destroy_vm(110, wait=False)

    (method, url, kwargs), = c.sent
    assert method == "DELETE" and url.endswith("/nodes/pve/qemu/110")
    assert kwargs.get("params") == {"purge": 1, "destroy-unreferenced-disks": 1}
    assert not kwargs.get("data")  # a body on DELETE is what Proxmox 9 refuses
