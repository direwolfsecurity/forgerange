# D2: the guest-agent executor. The single place that talks to qemu-guest-agent:
# wait for it, wait for boot to settle, run a script, write and verify a file.
# Everything is tested against a fake client and a fake clock; nothing waits.

import pytest

from runtime.guest_agent import (
    AgentNotReady,
    ExecResult,
    GuestAgentError,
    GuestCommandFailed,
    GuestExecutor,
    MAX_FILE_BYTES,
)


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, s):
        self.now += s


class FakeClient:
    """Stands in for ProxmoxClient. `scripts` maps a substring of a script to a
    result; exec is asynchronous: status says not-exited `pending` times first."""

    def __init__(self, *, ready_after=0, pending=1, scripts=None, files=None, fail_exec=None):
        self.ready_after, self.pending = ready_after, pending
        self.scripts = scripts or {}
        self.files = files if files is not None else {}
        self.fail_exec = fail_exec
        self.calls, self._polls, self._next_pid, self._by_pid = [], {}, 100, {}
        self.agent_tries = 0

    def get_guest_network_interfaces(self, vmid, *, node_hostname=None):
        self.agent_tries += 1
        if self.agent_tries <= self.ready_after:
            raise RuntimeError("QEMU guest agent is not running")
        return [{"name": "lo"}]

    def guest_exec(self, vmid, command, *, node_hostname=None):
        if self.fail_exec:
            raise self.fail_exec
        assert command[:2] == ["/bin/bash", "-c"], "scripts run via bash -c"
        script = command[2]
        self.calls.append(script)
        pid = self._next_pid
        self._next_pid += 1
        result = {"exited": 1, "exitcode": 0, "out-data": "", "err-data": ""}
        for needle, res in self.scripts.items():
            if needle in script:
                result = {**result, **res}
        self._by_pid[pid] = result
        self._polls[pid] = 0
        return pid

    def guest_exec_status(self, vmid, pid, *, node_hostname=None):
        self._polls[pid] += 1
        if self._polls[pid] <= self.pending:
            return {"exited": 0}
        return self._by_pid[pid]

    def guest_file_write(self, vmid, path, content, *, node_hostname=None):
        self.files[path] = content

    def guest_file_read(self, vmid, path, *, node_hostname=None):
        return self.files[path]


def _ex(client, clock=None):
    clock = clock or FakeClock()
    return GuestExecutor(client, node_hostname="pve18", sleep=clock.sleep, clock=clock), clock


# --- waiting for the agent --------------------------------------------------------------------------

def test_wait_for_agent_returns_as_soon_as_it_answers():
    c = FakeClient(ready_after=3)
    ex, clock = _ex(c)
    ex.wait_for_agent(101, timeout_s=60)
    assert c.agent_tries == 4 and clock.now < 60


def test_an_agent_that_never_answers_is_a_clear_error_naming_the_likely_cause():
    c = FakeClient(ready_after=10_000)
    ex, _ = _ex(c)
    with pytest.raises(AgentNotReady) as e:
        ex.wait_for_agent(101, timeout_s=30)
    msg = str(e.value)
    assert "101" in msg and "qemu-guest-agent" in msg and "not running" in msg


# --- running scripts -------------------------------------------------------------------------------------------

def test_run_returns_output_and_polls_until_the_command_exits():
    c = FakeClient(pending=3, scripts={"echo hi": {"out-data": "hi\n"}})
    ex, _ = _ex(c)
    r = ex.run(101, "echo hi")
    assert (r.exitcode, r.out, r.timed_out) == (0, "hi\n", False)


def test_a_nonzero_exit_raises_with_the_result_attached():
    c = FakeClient(scripts={"false": {"exitcode": 2, "err-data": "boom"}})
    ex, _ = _ex(c)
    with pytest.raises(GuestCommandFailed) as e:
        ex.run(101, "false")
    assert e.value.result.exitcode == 2 and "boom" in str(e.value)


def test_check_false_returns_the_failure_instead_of_raising():
    c = FakeClient(scripts={"false": {"exitcode": 1}})
    ex, _ = _ex(c)
    assert ex.run(101, "false", check=False).exitcode == 1


def test_a_command_that_never_exits_times_out():
    c = FakeClient(pending=10**6)
    ex, _ = _ex(c)
    r = ex.run(101, "sleep 999", timeout_s=5, check=False)
    assert r.timed_out is True and r.exitcode is None
    with pytest.raises(GuestCommandFailed, match="timed out"):
        ex.run(101, "sleep 999", timeout_s=5)


def test_a_failing_agent_call_is_one_uniform_error_type():
    c = FakeClient(fail_exec=RuntimeError("500 guest agent error"))
    ex, _ = _ex(c)
    with pytest.raises(GuestAgentError, match="500 guest agent error"):
        ex.run(101, "true")


# --- files -------------------------------------------------------------------------------------------------------

def test_write_file_writes_then_verifies_by_reading_it_back():
    c = FakeClient()
    ex, _ = _ex(c)
    ex.write_file(101, "/etc/ssh/sshd_config.d/60-forgerange.conf", "Port 64322\n")
    assert c.files["/etc/ssh/sshd_config.d/60-forgerange.conf"] == "Port 64322\n"


def test_a_file_that_does_not_read_back_identically_is_an_error():
    class Corrupting(FakeClient):
        def guest_file_read(self, vmid, path, *, node_hostname=None):
            return "something else"

    ex, _ = _ex(Corrupting())
    with pytest.raises(GuestAgentError, match="read back"):
        ex.write_file(101, "/tmp/x", "expected")


def test_write_file_applies_the_mode_with_chmod():
    c = FakeClient()
    ex, _ = _ex(c)
    ex.write_file(101, "/etc/nftables.conf", "flush ruleset\n", mode="0640")
    assert any("chmod 0640 /etc/nftables.conf" in s for s in c.calls)


@pytest.mark.parametrize(
    "path, content, mode",
    [
        ("relative/path", "x", None),
        ("/tmp/x", "x" * (MAX_FILE_BYTES + 1), None),
        ("/tmp/x", "x", "rwx"),
        ("/tmp/x; rm -rf /", "x", None),
    ],
)
def test_bad_file_requests_are_refused_before_touching_the_guest(path, content, mode):
    c = FakeClient()
    ex, _ = _ex(c)
    with pytest.raises(ValueError):
        ex.write_file(101, path, content, mode=mode)
    assert c.files == {} and c.calls == []


# --- waiting for boot to settle ----------------------------------------------------------------------------

@pytest.mark.parametrize(
    "out, state",
    [
        ("status: done\n", "done"),
        ("status: error\n", "error"),
        ("status: disabled\n", "disabled"),
        ("absent\n", "absent"),
    ],
)
def test_settle_reports_cloud_inits_terminal_state_and_never_raises_for_it(out, state):
    c = FakeClient(scripts={"cloud-init": {"out-data": out}})
    ex, _ = _ex(c)
    s = ex.wait_until_settled(101, timeout_s=60)
    assert s.state == state


def test_settle_reports_a_timeout_instead_of_hanging():
    c = FakeClient(pending=10**6)
    ex, _ = _ex(c)
    assert ex.wait_until_settled(101, timeout_s=10).state == "timeout"


def test_an_unrecognised_settle_output_is_reported_not_guessed():
    c = FakeClient(scripts={"cloud-init": {"out-data": "garbled\n"}})
    ex, _ = _ex(c)
    assert ex.wait_until_settled(101, timeout_s=60).state == "unknown"


# --- the client's file-write (the spike showed it works; the client lacked it) ---------------------

def test_the_client_posts_file_write_to_the_agent_endpoint():
    from types import SimpleNamespace

    from runtime.proxmox_client import ProxmoxAPIError, ProxmoxClient

    class Recorder(ProxmoxClient):
        def __init__(self):
            self.sent = []

        def _node(self, hostname=None):
            return "pve18"

        def _post(self, path, data=None):
            self.sent.append((path, data))

    r = Recorder()
    r.guest_file_write(110, "/tmp/x", "hello")
    assert r.sent == [("nodes/pve18/qemu/110/agent/file-write", {"file": "/tmp/x", "content": "hello"})]
    with pytest.raises(ProxmoxAPIError, match="60"):
        r.guest_file_write(110, "/tmp/x", "x" * 70_000)
    assert len(r.sent) == 1  # the oversized write never left
