# runtime/proxmox_tls.py
#
# Certificate pinning for Proxmox connections.
#
# Proxmox serves a self-signed (or private-CA) certificate, so ordinary
# verification cannot work. Instead a node stores the SHA-256 fingerprint of
# its certificate (the one the Proxmox UI shows under Certificates) and every
# connection to it must present exactly that certificate. This is how Proxmox
# itself authenticates cluster peers.
#
# A node with no stored fingerprint is unverified, as before; the admin UI
# flags it and offers to pin it. Pinning is checked during the TLS handshake,
# before any request (and so before any credential or ticket) is sent.

from __future__ import annotations

import hashlib
import re
import socket
import ssl
from urllib.parse import urlparse

from requests.adapters import HTTPAdapter

_HEX64 = re.compile(r"^[0-9A-F]{64}$")


class CertificateMismatch(ssl.SSLError):
    """The server presented a certificate other than the pinned one."""


def normalize_fingerprint(value) -> str:
    """Canonical form: 32 uppercase hex bytes joined by colons.

    Accepts the spellings people copy around (with or without colons, either
    case, surrounding whitespace). Raises ValueError for anything else.
    """
    if not isinstance(value, str):
        raise ValueError("fingerprint must be a string")
    compact = re.sub(r"[\s:]", "", value).upper()
    if not _HEX64.match(compact):
        raise ValueError("fingerprint must be a SHA-256 value: 64 hex digits")
    return ":".join(compact[i : i + 2] for i in range(0, 64, 2))


def fingerprint_of_der(der: bytes) -> str:
    return normalize_fingerprint(hashlib.sha256(der).hexdigest())


def host_port(api_url: str) -> tuple[str, int]:
    u = urlparse(str(api_url))
    if not u.hostname:
        raise ValueError(f"no host in {api_url!r}")
    return u.hostname, u.port or 443


def fetch_fingerprint(host: str, port: int, timeout: float = 5.0) -> str:
    """The fingerprint of the certificate the server presents right now.

    Deliberately unverified: it is how an admin discovers what to compare
    against the Proxmox UI before trusting it. Sends no credentials.
    """
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    with socket.create_connection((host, port), timeout=timeout) as sock:
        with ctx.wrap_socket(sock, server_hostname=host) as tls:
            der = tls.getpeercert(binary_form=True)
    return fingerprint_of_der(der)


# --- requests ---------------------------------------------------------------

class PinnedAdapter(HTTPAdapter):
    """Makes urllib3 enforce the fingerprint on every connection it opens."""

    def __init__(self, fingerprint: str, *args, **kwargs):
        self._pin = normalize_fingerprint(fingerprint).replace(":", "").lower()
        super().__init__(*args, **kwargs)

    def init_poolmanager(self, connections, maxsize, block=False, **pool_kwargs):
        pool_kwargs["assert_fingerprint"] = self._pin
        super().init_poolmanager(connections, maxsize, block=block, **pool_kwargs)


# --- asyncio / websockets -----------------------------------------------------

def _pinned_sslobject(pin: str):
    class _Pinned(ssl.SSLObject):
        def do_handshake(self):
            super().do_handshake()  # raises WANT_READ/WANT_WRITE until done
            der = self.getpeercert(binary_form=True)
            if der is None or fingerprint_of_der(der) != pin:
                raise CertificateMismatch(
                    "Proxmox presented a certificate that does not match the "
                    "pinned fingerprint"
                )

    return _Pinned


def pinned_ssl_context(fingerprint: str | None) -> ssl.SSLContext:
    """A client context for asyncio (the console relay).

    With a fingerprint, the handshake fails unless the server presents that
    certificate, and it fails before any data is written. Without one it is
    unverified, as before.
    """
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    if fingerprint:
        ctx.sslobject_class = _pinned_sslobject(normalize_fingerprint(fingerprint))
    return ctx
