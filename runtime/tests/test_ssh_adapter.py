# D3: the ssh service adapter and the in-guest firewall. Driven through a scripted
# fake executor, so every command the adapter would run in a guest is visible and
# order-checked without a VM. The pure renderers are tested for exact output.

import pytest

from runtime.guest_agent import ExecResult, GuestCommandFailed
from runtime.ssh_adapter import (
    SshAdapter,
    TransformFailed,
    render_nft,
    render_sshd_dropin,
)

VM = 110


class FakeExecutor:
    """Records every run/write in order. `canned` maps a substring of a script to
    an ExecResult-ish dict; anything unmatched succeeds with empty output."""

    def __init__(self, canned=None):
        self.log, self.canned = [], canned or {}

    def run(self, vmid, script, *, timeout_s=30, check=True):
        self.log.append(("run", script))
        res = {"exitcode": 0, "out": "", "err": ""}
        for needle, r in self.canned.items():
            if needle in script:
                res = {**res, **(r() if callable(r) else r)}
        result = ExecResult(res["exitcode"], res["out"], res["err"], False)
        if check and result.exitcode != 0:
            raise GuestCommandFailed(f"command failed (exit {result.exitcode}): {result.err}", result)
        return result

    def write_file(self, vmid, path, content, *, mode=None):
        self.log.append(("write", path, content, mode))

    # helpers for assertions
    def scripts(self):
        return [e[1] for e in self.log if e[0] == "run"]

    def index(self, needle):
        for i, e in enumerate(self.log):
            if needle in (e[1] if e[0] == "run" else e[1]):
                return i
        raise AssertionError(f"{needle!r} never ran: {self.log}")


def _ss(*ports):  # `ss -ltnH` output
    return "".join(f"LISTEN 0 128 0.0.0.0:{p} 0.0.0.0:*\n" for p in ports)


def _sshd_T(port, banner="none"):
    return f"port {port}\nbanner {banner}\n"


def _adapter(ex):
    return SshAdapter(ex, sleep=lambda s: None, verify_attempts=3)


def _ok_ssh(port, banner_path=None):
    return {
        "ss -ltnH": {"out": _ss(port)},
        "sshd -T": {"out": _sshd_T(port, banner_path or "none")},
    }


# --- pure renderers ---------------------------------------------------------------------------

def test_the_sshd_dropin_names_the_port_and_optional_banner():
    assert render_sshd_dropin(64322, None) == "# Managed by ForgeRange. Do not edit.\nPort 64322\n"
    assert render_sshd_dropin(2222, "/etc/ssh/forgerange-banner").endswith(
        "Port 2222\nBanner /etc/ssh/forgerange-banner\n"
    )


@pytest.mark.parametrize("bad", [0, 70000, -1, "22", None, True])
def test_a_bad_port_is_refused(bad):
    with pytest.raises(ValueError):
        render_sshd_dropin(bad, None)


def test_nft_renders_the_expert_ruleset_exactly():
    rules = [
        {"action": "drop", "proto": "icmp"},
        {"action": "drop", "proto": "tcp", "except_ports": [64322]},
    ]
    assert render_nft(rules, service_ports=[64322]) == (
        "# Managed by ForgeRange. Do not edit.\n"
        "add table inet forgerange\n"
        "delete table inet forgerange\n"
        "table inet forgerange {\n"
        "    chain input {\n"
        "        type filter hook input priority 0; policy accept;\n"
        "        ct state established,related accept\n"
        '        iifname "lo" accept\n'
        "        meta l4proto { icmp, ipv6-icmp } drop\n"
        "        tcp dport != { 64322 } drop\n"
        "    }\n"
        "}\n"
    )


def test_nft_rules_keep_their_order_and_allow_works():
    out = render_nft(
        [{"action": "allow", "proto": "tcp"}, {"action": "drop", "proto": "udp"}],
        service_ports=[22],
    )
    assert out.index("meta l4proto tcp accept") < out.index("meta l4proto udp drop")


def test_a_tcp_drop_without_exceptions_blocks_everything_tcp():
    with pytest.raises(ValueError, match="block"):
        render_nft([{"action": "drop", "proto": "tcp"}], service_ports=[22])


def test_a_ruleset_that_would_block_the_service_port_is_refused():
    with pytest.raises(ValueError, match="64322"):
        render_nft([{"action": "drop", "proto": "tcp", "except_ports": [2222]}], service_ports=[64322])


def test_an_earlier_allow_means_a_later_drop_does_not_block():
    rules = [{"action": "allow", "proto": "tcp"}, {"action": "drop", "proto": "tcp"}]
    assert "tcp accept" in render_nft(rules, service_ports=[22])


@pytest.mark.parametrize(
    "rule",
    [
        {"action": "reject", "proto": "tcp"},
        {"action": "drop", "proto": "sctp"},
        {"action": "drop", "proto": "icmp", "except_ports": [1]},
        {"action": "allow", "proto": "tcp", "except_ports": [1]},
        {"action": "drop", "proto": "tcp", "except_ports": [0]},
        {"action": "drop", "proto": "tcp", "except_ports": ["22; flush ruleset"]},
    ],
)
def test_malformed_firewall_rules_are_refused(rule):
    with pytest.raises(ValueError):
        render_nft([rule], service_ports=[22])


# --- ensure_service ------------------------------------------------------------------------------

def test_ensure_service_brings_up_sshd_in_a_safe_order():
    ex = FakeExecutor(_ok_ssh(64322, "/etc/ssh/forgerange-banner"))
    facts = _adapter(ex).ensure_service(VM, port=64322, banner="Authorized users only.")

    # masked baseline -> unmask first; socket activation would ignore Port, so it is disabled
    order = [ex.index(n) for n in ["unmask ssh.service", "ssh-keygen -A", "00-forgerange.conf",
                                   "sshd -t", "restart ssh.service", "ss -ltnH"]]
    assert order == sorted(order), f"wrong order: {order}"
    assert any("disable --now ssh.socket" in s for s in ex.scripts())
    assert (facts.port, facts.banner, 64322 in facts.listening) == (64322, "Authorized users only.", True)


def test_the_config_is_written_first_wins_and_the_banner_file_is_text_not_shell():
    ex = FakeExecutor(_ok_ssh(2222, "/etc/ssh/forgerange-banner"))
    _adapter(ex).ensure_service(VM, port=2222, banner="Line one\nLine 'two'; rm -rf /")
    writes = {e[1]: e for e in ex.log if e[0] == "write"}
    assert writes["/etc/ssh/sshd_config.d/00-forgerange.conf"][2] == render_sshd_dropin(
        2222, "/etc/ssh/forgerange-banner")
    assert writes["/etc/ssh/forgerange-banner"][2] == "Line one\nLine 'two'; rm -rf /\n"
    assert not any("rm -rf" in s for s in ex.scripts())  # banner text never reaches a shell


def test_without_a_banner_no_banner_file_is_written():
    ex = FakeExecutor(_ok_ssh(22))
    _adapter(ex).ensure_service(VM, port=22, banner=None)
    paths = [e[1] for e in ex.log if e[0] == "write"]
    assert "/etc/ssh/forgerange-banner" not in paths


def test_a_bad_config_is_caught_before_sshd_is_restarted():
    ex = FakeExecutor({**_ok_ssh(22), "sshd -t": {"exitcode": 255, "err": "Bad configuration option"}})
    with pytest.raises(TransformFailed, match="Bad configuration option"):
        _adapter(ex).ensure_service(VM, port=22, banner=None)
    assert not any("restart ssh.service" in s for s in ex.scripts())


def test_a_template_without_sshd_is_a_clear_error():
    ex = FakeExecutor({"test -x /usr/sbin/sshd": {"exitcode": 1}})
    with pytest.raises(TransformFailed, match="no sshd"):
        _adapter(ex).ensure_service(VM, port=22, banner=None)
    assert not any("unmask" in s for s in ex.scripts())  # nothing was changed


def test_it_fails_if_sshd_is_not_listening_on_the_port_and_says_what_is():
    ex = FakeExecutor({"ss -ltnH": {"out": _ss(22, 53)}, "sshd -T": {"out": _sshd_T(64322)}})
    with pytest.raises(TransformFailed) as e:
        _adapter(ex).ensure_service(VM, port=64322, banner=None)
    assert "64322" in str(e.value) and "22" in str(e.value)


def test_a_stale_listener_on_22_defeats_a_moved_port():
    ex = FakeExecutor({"ss -ltnH": {"out": _ss(22, 2222)}, "sshd -T": {"out": _sshd_T(2222)}})
    with pytest.raises(TransformFailed, match="still listening on 22"):
        _adapter(ex).ensure_service(VM, port=2222, banner=None)


def test_the_effective_sshd_config_must_match_not_just_the_sockets():
    # Something else also sets a Port: sshd would listen on both.
    ex = FakeExecutor({"ss -ltnH": {"out": _ss(2222)}, "sshd -T": {"out": "port 2222\nport 2200\nbanner none\n"}})
    with pytest.raises(TransformFailed, match="effective"):
        _adapter(ex).ensure_service(VM, port=2222, banner=None)


def test_a_wrong_effective_banner_is_caught():
    ex = FakeExecutor({"ss -ltnH": {"out": _ss(22)}, "sshd -T": {"out": _sshd_T(22, "/etc/issue.net")}})
    with pytest.raises(TransformFailed, match="banner"):
        _adapter(ex).ensure_service(VM, port=22, banner="hi")


def test_the_listening_check_retries_while_the_service_comes_up():
    outs = iter([_ss(), _ss(), _ss(2222)])
    ex = FakeExecutor({"ss -ltnH": lambda: {"out": next(outs)}, "sshd -T": {"out": _sshd_T(2222)}})
    assert _adapter(ex).ensure_service(VM, port=2222, banner=None).port == 2222


def test_ensure_service_is_idempotent():
    ex = FakeExecutor(_ok_ssh(2222))
    a = _adapter(ex)
    first = a.ensure_service(VM, port=2222, banner=None)
    writes1 = [e for e in ex.log if e[0] == "write"]
    second = a.ensure_service(VM, port=2222, banner=None)
    assert first == second
    assert [e for e in ex.log if e[0] == "write"] == writes1 * 2


# --- firewall ------------------------------------------------------------------------------------------

RULES = [{"action": "drop", "proto": "icmp"}, {"action": "drop", "proto": "tcp", "except_ports": [64322]}]
NFT_LIST = ("table inet forgerange {\n chain input {\n  ct state established,related accept\n"
            '  iifname "lo" accept\n  meta l4proto { icmp, ipv6-icmp } drop\n  tcp dport != 64322 drop\n }\n}\n')


def test_the_firewall_is_checked_before_it_is_loaded_and_verified_after():
    ex = FakeExecutor({"nft list table": {"out": NFT_LIST}})
    facts = _adapter(ex).apply_firewall(VM, RULES, service_ports=[64322])
    order = [ex.index(n) for n in ["command -v nft", "/etc/forgerange/firewall.nft", "nft -c -f", "nft -f ", "nft list table"]]
    assert order == sorted(order)
    assert facts.drop_rules == 2
    written = next(e for e in ex.log if e[0] == "write" and e[1] == "/etc/forgerange/firewall.nft")
    assert written[2] == render_nft(RULES, service_ports=[64322])


def test_a_ruleset_that_fails_the_check_is_never_loaded():
    ex = FakeExecutor({"nft -c -f": {"exitcode": 1, "err": "syntax error"}})
    with pytest.raises(TransformFailed, match="syntax error"):
        _adapter(ex).apply_firewall(VM, RULES, service_ports=[64322])
    assert not any(s.strip().startswith("nft -f") or " nft -f " in s for s in ex.scripts())


def test_a_template_without_nftables_is_a_clear_error():
    ex = FakeExecutor({"command -v nft": {"exitcode": 1}})
    with pytest.raises(TransformFailed, match="nftables"):
        _adapter(ex).apply_firewall(VM, RULES, service_ports=[64322])


def test_the_firewall_only_touches_its_own_table():
    ex = FakeExecutor({"nft list table": {"out": NFT_LIST}})
    _adapter(ex).apply_firewall(VM, RULES, service_ports=[64322])
    assert not any("flush ruleset" in s for s in ex.scripts())
    assert "flush ruleset" not in render_nft(RULES, service_ports=[64322])


def test_a_loaded_table_with_the_wrong_number_of_drops_is_caught():
    ex = FakeExecutor({"nft list table": {"out": NFT_LIST.replace("tcp dport != 64322 drop", "")}})
    with pytest.raises(TransformFailed, match="drop"):
        _adapter(ex).apply_firewall(VM, RULES, service_ports=[64322])


def test_a_firewall_that_would_block_the_service_is_refused_before_the_guest_is_touched():
    ex = FakeExecutor()
    with pytest.raises(TransformFailed, match="64322"):
        _adapter(ex).apply_firewall(VM, [{"action": "drop", "proto": "tcp", "except_ports": [2222]}],
                                    service_ports=[64322])
    assert ex.log == []
