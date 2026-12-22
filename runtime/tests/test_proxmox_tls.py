# Certificate pinning for Proxmox connections. Uses a real local TLS server
# with a throwaway self-signed certificate, so the handshake-level behaviour is
# exercised for real (no mocks of ssl/requests). No network beyond localhost.

import asyncio
import datetime
import json
import ssl
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
import requests
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from runtime.proxmox_client import (
    ProxmoxAuthFailed,
    ProxmoxClient,
    ProxmoxTLSMismatch,
    ProxmoxUnreachable,
    clean_token_secret,
    is_api_token_id,
)
from runtime.proxmox_tls import (
    CertificateMismatch,
    PinnedAdapter,
    fetch_fingerprint,
    fingerprint_of_der,
    host_port,
    normalize_fingerprint,
    pinned_ssl_context,
)

OTHER_FP = ":".join(["AB"] * 32)


def _make_cert(tmp_path, name="pve"):
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject).issuer_name(subject)
        .public_key(key.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=30))
        .sign(key, hashes.SHA256())
    )
    cert_path, key_path = tmp_path / "c.pem", tmp_path / "k.pem"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption(),
    ))
    der = cert.public_bytes(serialization.Encoding.DER)
    return str(cert_path), str(key_path), fingerprint_of_der(der)


class _Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if self.path.endswith("/access/ticket"):
            code, body = self.server.ticket_reply
        else:
            code, body = 404, {}
        payload = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        # The API token check: GET /version with "Authorization: PVEAPIToken=...".
        self.server.seen_auth = self.headers.get("Authorization")
        if self.path.endswith("/version") and self.server.seen_auth == "PVEAPIToken=forgerange@pve!practice=pw":
            code, body = 200, {"data": {"version": "9.1.1"}}
        else:
            code, body = 401, {}
        payload = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *a):
        pass


@pytest.fixture
def pve(tmp_path):
    """A fake Proxmox login endpoint over TLS. Yields (url, fingerprint, server)."""
    cert, key, fp = _make_cert(tmp_path)
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    server.ticket_reply = (200, {"data": {"ticket": "T", "CSRFPreventionToken": "C"}})
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert, key)
    server.socket = ctx.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"https://127.0.0.1:{server.server_port}/api2/json", fp, server
    server.shutdown()
    server.server_close()


def _client(url, fingerprint=None, username="root@pam"):
    """A ProxmoxClient built without the DB or a login, ready for _login()."""
    c = ProxmoxClient.__new__(ProxmoxClient)
    c.node_id, c.verify_tls, c.timeout_s = "n", False, 5
    c.node_record = {"api_url": url, "username": username, "tls_fingerprint": fingerprint}
    c.password = "pw"
    c.tls_fingerprint = fingerprint
    c.session = requests.Session()
    c._mount_tls()
    return c


# --- pure helpers ------------------------------------------------------------

def test_normalize_accepts_common_spellings():
    raw = "ab" * 32
    want = ":".join(["AB"] * 32)
    assert normalize_fingerprint(raw) == want
    assert normalize_fingerprint(want.lower()) == want
    assert normalize_fingerprint(f"  {want}\n") == want


@pytest.mark.parametrize("bad", ["", "zz" * 32, "ab" * 31, "ab" * 33, "AB:CD", None])
def test_normalize_rejects_malformed(bad):
    with pytest.raises(ValueError):
        normalize_fingerprint(bad)


def test_host_port_defaults_and_explicit():
    assert host_port("https://10.0.0.5:8006/api2/json") == ("10.0.0.5", 8006)
    assert host_port("https://pve.lan/api2/json") == ("pve.lan", 443)


# --- fetching what a server presents ------------------------------------------

def test_fetch_fingerprint_matches_the_certificate(pve):
    url, fp, _ = pve
    host, port = host_port(url)
    assert fetch_fingerprint(host, port) == fp


# --- requests: pinned adapter --------------------------------------------------

def test_requests_with_the_right_pin_connects(pve):
    url, fp, _ = pve
    s = requests.Session()
    s.mount("https://", PinnedAdapter(fp))
    assert s.post(f"{url}/access/ticket", verify=False, timeout=5).status_code == 200


def test_requests_with_the_wrong_pin_is_refused(pve):
    url, _, _ = pve
    s = requests.Session()
    s.mount("https://", PinnedAdapter(OTHER_FP))
    with pytest.raises(requests.exceptions.SSLError):
        s.post(f"{url}/access/ticket", verify=False, timeout=5)


# --- the SSL context used by the console relay ----------------------------------

async def _handshake(url, fp):
    host, port = host_port(url)
    ctx = pinned_ssl_context(fp)
    reader, writer = await asyncio.open_connection(host, port, ssl=ctx)
    writer.close()
    await writer.wait_closed()


def test_ssl_context_with_the_right_pin_completes_the_handshake(pve):
    url, fp, _ = pve
    asyncio.run(_handshake(url, fp))


def test_ssl_context_with_the_wrong_pin_fails_during_the_handshake(pve):
    url, _, _ = pve
    with pytest.raises((CertificateMismatch, ssl.SSLError, ConnectionError)):
        asyncio.run(_handshake(url, OTHER_FP))


def test_ssl_context_without_a_pin_does_not_verify(pve):
    url, _, _ = pve
    asyncio.run(_handshake(url, None))  # today's behaviour: unverified


# --- ProxmoxClient login: one path, typed errors --------------------------------

def test_login_succeeds_pinned(pve):
    url, fp, _ = pve
    assert _client(url, fp)._login().csrf_token == "C"


def test_login_with_a_changed_certificate_is_a_tls_mismatch(pve):
    url, _, _ = pve
    with pytest.raises(ProxmoxTLSMismatch):
        _client(url, OTHER_FP)._login()


def test_login_bad_credentials_is_auth_failed(pve):
    url, fp, server = pve
    server.ticket_reply = (401, {})
    with pytest.raises(ProxmoxAuthFailed):
        _client(url, fp)._login()


def test_login_to_a_closed_port_is_unreachable():
    with pytest.raises(ProxmoxUnreachable):
        _client("https://127.0.0.1:1/api2/json", None)._login()


def test_unpinned_login_still_works_for_now(pve):
    url, _, _ = pve
    assert _client(url, None)._login().csrf_token == "C"


# --- API token login (practice servers) ----------------------------------------
TOKEN_ID = "forgerange@pve!practice"


def test_is_api_token_id():
    assert is_api_token_id(TOKEN_ID)
    assert not is_api_token_id("root@pam")
    assert not is_api_token_id("")


def test_token_login_sends_the_token_and_needs_no_ticket(pve):
    url, fp, server = pve
    client = _client(url, fp, username=TOKEN_ID)
    auth = client._login()
    assert server.seen_auth == "PVEAPIToken=forgerange@pve!practice=pw"
    assert auth.api_token == "forgerange@pve!practice=pw" and auth.csrf_token == "" and auth.pve_auth_cookie == ""
    client.auth = auth
    # No CSRF header with a token, and the console relay sends the token too.
    assert "CSRFPreventionToken" not in client._headers(include_csrf=True)
    assert client.websocket_auth_headers() == {"Authorization": "PVEAPIToken=forgerange@pve!practice=pw"}


def test_a_refused_token_is_auth_failed(pve):
    url, fp, _ = pve
    client = _client(url, fp, username="forgerange@pve!wrong")
    with pytest.raises(ProxmoxAuthFailed):
        client._login()


def test_password_login_keeps_the_cookie_for_the_console(pve):
    url, fp, _ = pve
    client = _client(url, fp)
    client.auth = client._login()
    assert client.websocket_auth_headers() == {"Cookie": "PVEAuthCookie=T"}
    assert client._headers(include_csrf=True)["CSRFPreventionToken"] == "C"


def test_a_secret_copied_with_table_borders_still_logs_in(pve):
    # pveum's table output puts a box-drawing border around the secret.
    url, fp, server = pve
    client = _client(url, fp, username=TOKEN_ID)
    client.password = "│ pw   │"
    assert client._login().api_token == "forgerange@pve!practice=pw"


def test_clean_token_secret():
    assert clean_token_secret(" │ 0f1e2d3c-1111-2222-3333-444455556666 │\n") == "0f1e2d3c-1111-2222-3333-444455556666"
    assert clean_token_secret("| abc |") == "abc"
    assert clean_token_secret("") == ""


def test_config_changes_wait_for_their_proxmox_task():
    """POST config is asynchronous on Proxmox: the change runs as a task that
    holds the VM's lock, so a lab must not start the VM before it ends."""
    from runtime.proxmox_client import ProxmoxClient

    client = ProxmoxClient.__new__(ProxmoxClient)
    waited = []
    client._node = lambda node_hostname: "pve"
    client._post = lambda path, data=None: "UPID:pve:0001:task"
    client.wait_for_task = lambda upid, **kw: waited.append(upid)
    client.set_vm_net_bridge(110020, bridge_name="vmbr1002", node_hostname="pve", wait_after_s=0)
    assert waited == ["UPID:pve:0001:task"]

    client._post = lambda path, data=None: None     # older answer: no task
    client.set_vm_cloudinit_ipconfig(110020, ip_address="10.13.13.10", prefix=24, node_hostname="pve", wait_after_s=0)
    assert waited == ["UPID:pve:0001:task"]


def test_cloudinit_ipconfig_can_set_the_dns_server():
    client = ProxmoxClient.__new__(ProxmoxClient)
    sent = []
    client.update_vm_config = lambda vmid, **kw: sent.append(kw)
    client.set_vm_cloudinit_ipconfig(110020, ip_address="10.13.13.10", prefix=24, node_hostname="pve",
                                     wait_after_s=0, nameserver="127.0.0.1", searchdomain="lab")
    assert sent[0]["ipconfig0"] == "ip=10.13.13.10/24"
    assert sent[0]["nameserver"] == "127.0.0.1" and sent[0]["searchdomain"] == "lab"
    client.set_vm_cloudinit_ipconfig(110020, ip_address="10.13.13.10", prefix=24, node_hostname="pve", wait_after_s=0)
    assert "nameserver" not in sent[1]
