# app/services/learn/pcap/protocols.py
#
# Application payloads: DNS, DHCP, HTTP and TLS. Each builder returns a
# Built (bytes + fields), with field offsets counted from the start of the
# payload. The transport layer (layers.udp / layers.tcp) moves them along.
#
# Field names are Wireshark's. Every one used here is checked against
# tshark in app/tests/learn/test_pcap_recipe.py.
#
# Standard library only.

from __future__ import annotations

import ipaddress
import struct

from .layers import Built, text_fields
from .trace import Field, mac_bytes

# ------------------------------------------------------------ DNS

DNS_TYPE_A = 1
DNS_CLASS_IN = 1


def _dns_name(name: str) -> bytes:
    out = b""
    for label in name.strip(".").split("."):
        piece = label.encode("ascii")
        if not 1 <= len(piece) <= 63:
            raise ValueError(f"not a DNS name: {name!r}")
        out += bytes([len(piece)]) + piece
    return out + b"\x00"


def dns(ident: int, name: str, response: bool, answer_ip: str | None = None, ttl: int = 300,
        nxdomain: bool = False) -> Built:
    """A DNS query for one A record, or the response to it."""
    if response:
        flags = 0x8183 if nxdomain else 0x8180   # response, recursion desired + available, rcode
    else:
        flags = 0x0100                           # standard query, recursion desired
    answers = 1 if response and not nxdomain and answer_ip else 0
    head = struct.pack("!HHHHHH", ident, flags, 1, answers, 0, 0)
    question = _dns_name(name) + struct.pack("!HH", DNS_TYPE_A, DNS_CLASS_IN)
    data = head + question
    fields = [
        Field("dns.id", 0, 2, f"0x{ident:04x}"),
        Field("dns.flags", 2, 2, f"0x{flags:04x}"),
        Field("dns.qry.name", 12, len(question) - 4, name.strip(".")),
        Field("dns.qry.type", 12 + len(question) - 4, 2, str(DNS_TYPE_A)),
    ]
    if response:
        fields.append(Field("dns.flags.rcode", 3, 1, "3" if nxdomain else "0"))
    if answers:
        # 0xc00c: "the same name as at byte 12" (DNS name compression)
        record = struct.pack("!HHHIH", 0xC00C, DNS_TYPE_A, DNS_CLASS_IN, ttl, 4)
        at = len(data)
        data += record + ipaddress.IPv4Address(answer_ip).packed
        fields.append(Field("dns.resp.ttl", at + 6, 4, str(ttl)))
        fields.append(Field("dns.a", at + 12, 4, answer_ip))
    return Built(data, fields)


# ------------------------------------------------------------ DHCP

DHCP_NAMES = {1: "Discover", 2: "Offer", 3: "Request", 5: "ACK"}
_MAGIC = bytes([99, 130, 83, 99])


def dhcp(message: int, xid: int, client_mac: str, your_ip: str = "0.0.0.0", server_ip: str = "0.0.0.0",
         requested_ip: str | None = None, server_id: str | None = None, subnet_mask: str | None = None,
         router: str | None = None, dns_server: str | None = None, lease: int | None = None,
         hostname: str | None = None) -> Built:
    """One DHCP message (BOOTP format): Discover, Offer, Request or ACK."""
    op = 1 if message in (1, 3) else 2
    head = struct.pack("!BBBBIHH4s4s4s4s", op, 1, 6, 0, xid, 0, 0,
                       bytes(4), ipaddress.IPv4Address(your_ip).packed,
                       ipaddress.IPv4Address(server_ip).packed, bytes(4))
    head += mac_bytes(client_mac) + bytes(10) + bytes(64) + bytes(128) + _MAGIC
    fields = [
        Field("dhcp.type", 0, 1, str(op)),
        Field("dhcp.id", 4, 4, f"0x{xid:08x}"),
        Field("dhcp.ip.your", 16, 4, your_ip),
        Field("dhcp.ip.server", 20, 4, server_ip),
        Field("dhcp.hw.mac_addr", 28, 6, client_mac),
    ]
    data = head

    def option(code: int, value: bytes, name: str, shows: str) -> None:
        nonlocal data
        fields.append(Field(name, len(data) + 2, len(value), shows))
        data += bytes([code, len(value)]) + value

    option(53, bytes([message]), "dhcp.option.dhcp", str(message))
    if server_id:
        option(54, ipaddress.IPv4Address(server_id).packed, "dhcp.option.dhcp_server_id", server_id)
    if requested_ip:
        option(50, ipaddress.IPv4Address(requested_ip).packed, "dhcp.option.requested_ip_address", requested_ip)
    if lease is not None:
        option(51, struct.pack("!I", lease), "dhcp.option.ip_address_lease_time", str(lease))
    if subnet_mask:
        option(1, ipaddress.IPv4Address(subnet_mask).packed, "dhcp.option.subnet_mask", subnet_mask)
    if router:
        option(3, ipaddress.IPv4Address(router).packed, "dhcp.option.router", router)
    if dns_server:
        option(6, ipaddress.IPv4Address(dns_server).packed, "dhcp.option.domain_name_server", dns_server)
    if hostname:
        option(12, hostname.encode("ascii"), "dhcp.option.hostname", hostname)
    data += b"\xff"                        # end of options
    data += bytes(max(0, 300 - len(data)))  # BOOTP messages are at least 300 bytes
    return Built(data, fields)


# ------------------------------------------------------------ HTTP

# Header name (lower case) -> Wireshark field. Other headers have no field
# of their own; an author can still mark them (see "marks" in recipes).
REQUEST_HEADER_FIELDS = {
    "host": "http.host",
    "user-agent": "http.user_agent",
    "authorization": "http.authorization",
    "cookie": "http.cookie",
    "referer": "http.referer",
    "content-type": "http.content_type",
    "content-length": "http.content_length_header",
    "accept": "http.accept",
}
RESPONSE_HEADER_FIELDS = {
    "server": "http.server",
    "content-type": "http.content_type",
    "content-length": "http.content_length_header",
    "set-cookie": "http.set_cookie",
    "location": "http.location",
    "www-authenticate": "http.www_authenticate",
    "last-modified": "http.last_modified",
}
REASONS = {200: "OK", 201: "Created", 204: "No Content", 301: "Moved Permanently", 302: "Found",
           304: "Not Modified", 400: "Bad Request", 401: "Unauthorized", 403: "Forbidden", 404: "Not Found",
           405: "Method Not Allowed", 500: "Internal Server Error", 503: "Service Unavailable"}


def _headers(lines: list[str], headers: list[tuple[str, str]], body: bytes, known: dict[str, str],
             fields: list[Field], data: bytes) -> bytes:
    """Add "Name: value" lines and a field for each known header's value."""
    # Responses always say how long the body is (0 too): without it, Wireshark
    # waits for the connection to close before it shows the response.
    if (body or known is RESPONSE_HEADER_FIELDS) and not any(name.lower() == "content-length" for name, _ in headers):
        headers = [*headers, ("Content-Length", str(len(body)))]
    for name, value in headers:
        line = f"{name}: {value}\r\n".encode("latin-1")
        field_name = known.get(name.lower())
        if field_name:
            fields.append(Field(field_name, len(data) + len(name) + 2, len(value.encode("latin-1")), value))
        data += line
    return data + b"\r\n"


def http_request(method: str, path: str, headers: list[tuple[str, str]], body: bytes = b"") -> Built:
    first = f"{method} {path} HTTP/1.1\r\n".encode("latin-1")
    fields = [
        Field("http.request.method", 0, len(method), method),
        Field("http.request.uri", len(method) + 1, len(path.encode("latin-1")), path),
        Field("http.request.version", len(method) + len(path.encode("latin-1")) + 2, 8, "HTTP/1.1"),
    ]
    data = _headers([], headers, body, REQUEST_HEADER_FIELDS, fields, first)
    if body:
        fields.append(Field("http.file_data", len(data), len(body), body.decode("latin-1")))
        if any(n.lower() == "content-type" and "x-www-form-urlencoded" in v for n, v in headers):
            fields += _form_fields(body, len(data))
    return Built(data + body, fields)


def _form_fields(body: bytes, start: int) -> list[Field]:
    """key=value&key=value: Wireshark shows these as urlencoded-form.key/value."""
    fields = []
    at = start
    for pair in body.split(b"&"):
        key, _, value = pair.partition(b"=")
        fields.append(Field("urlencoded-form.key", at, len(key), key.decode("latin-1")))
        if value:
            fields.append(Field("urlencoded-form.value", at + len(key) + 1, len(value), value.decode("latin-1")))
        at += len(pair) + 1
    return fields


def http_response(status: int, reason: str, headers: list[tuple[str, str]], body: bytes = b"") -> Built:
    code = str(status)
    first = f"HTTP/1.1 {code} {reason}\r\n".encode("latin-1")
    fields = [
        Field("http.response.version", 0, 8, "HTTP/1.1"),
        Field("http.response.code", 9, 3, code),
        Field("http.response.phrase", 13, len(reason.encode("latin-1")), reason),
    ]
    data = _headers([], headers, body, RESPONSE_HEADER_FIELDS, fields, first)
    if body:
        fields.append(Field("http.file_data", len(data), len(body), body.decode("latin-1")))
    return Built(data + body, fields)


# ------------------------------------------------------------ TLS (1.2)

TLS_HANDSHAKE, TLS_CCS, TLS_APP_DATA = 22, 20, 23
TLS12 = 0x0303
CIPHER = 0xC02F  # TLS_ECDHE_RSA_WITH_AES_128_GCM_SHA256


def _record(content_type: int, body: bytes, at: int, fields: list[Field]) -> bytes:
    fields.append(Field("tls.record.content_type", at, 1, str(content_type)))
    return struct.pack("!BHH", content_type, TLS12, len(body)) + body


def tls_client_hello(random_bytes: bytes, session_id: bytes, sni: str | None) -> Built:
    extensions = b""
    sni_at = None
    if sni:
        name = sni.encode("ascii")
        server_name = struct.pack("!HBH", len(name) + 3, 0, len(name)) + name
        sni_at = len(extensions) + 4 + 5
        extensions += struct.pack("!HH", 0, len(server_name)) + server_name
    extensions += struct.pack("!HHH", 10, 4, 2) + struct.pack("!H", 23)         # supported groups: secp256r1
    extensions += struct.pack("!HHB", 11, 2, 1) + b"\x00"                        # point formats: uncompressed
    extensions += struct.pack("!HHH", 13, 4, 2) + struct.pack("!H", 0x0401)      # signature algorithms
    ciphers = struct.pack("!HHHH", 6, CIPHER, 0xC030, 0x009C)
    hello = (struct.pack("!H", TLS12) + random_bytes + bytes([len(session_id)]) + session_id
             + ciphers + b"\x01\x00" + struct.pack("!H", len(extensions)) + extensions)
    handshake = bytes([1]) + struct.pack("!I", len(hello))[1:] + hello
    fields: list[Field] = []
    data = _record(TLS_HANDSHAKE, handshake, 0, fields)
    fields.append(Field("tls.handshake.type", 5, 1, "1"))
    if sni_at is not None:
        start = 5 + 4 + 2 + 32 + 1 + len(session_id) + len(ciphers) + 2 + 2 + sni_at
        fields.append(Field("tls.handshake.extensions_server_name", start, len(sni), sni))
    return Built(data, fields)


def tls_server_hello(random_bytes: bytes, session_id: bytes) -> Built:
    hello = (struct.pack("!H", TLS12) + random_bytes + bytes([len(session_id)]) + session_id
             + struct.pack("!HB", CIPHER, 0) + struct.pack("!H", 0))
    handshake = bytes([2]) + struct.pack("!I", len(hello))[1:] + hello
    done = bytes([14, 0, 0, 0])  # ServerHelloDone (no certificate here, to keep the capture short)
    fields: list[Field] = []
    data = _record(TLS_HANDSHAKE, handshake + done, 0, fields)
    fields.append(Field("tls.handshake.type", 5, 1, "2"))
    fields.append(Field("tls.handshake.ciphersuite", 5 + 4 + 2 + 32 + 1 + len(session_id), 2, f"0x{CIPHER:04x}"))
    return Built(data, fields)


def tls_finish(key_exchange: bytes | None, encrypted: bytes) -> Built:
    """Client: ClientKeyExchange + ChangeCipherSpec + encrypted Finished.
    Server: ChangeCipherSpec + encrypted Finished."""
    fields: list[Field] = []
    data = b""
    if key_exchange is not None:
        body = bytes([len(key_exchange)]) + key_exchange
        data += _record(TLS_HANDSHAKE, bytes([16]) + struct.pack("!I", len(body))[1:] + body, len(data), fields)
    data += _record(TLS_CCS, b"\x01", len(data), fields)
    data += _record(TLS_HANDSHAKE, encrypted, len(data), fields)
    return Built(data, fields)


def tls_app_data(encrypted: bytes) -> Built:
    fields: list[Field] = []
    data = _record(TLS_APP_DATA, encrypted, 0, fields)
    fields.append(Field("tls.app_data", 5, len(encrypted), encrypted.hex()))
    return Built(data, fields)


# ------------------------------------------------------------ plain text

def text_payload(data: bytes, marks: list[tuple[str, str]]) -> Built:
    """A payload (FTP, telnet, SMTP, a made-up protocol ...) with fields an
    author named: (Wireshark field name, the exact text it covers)."""
    return Built(data, text_fields(data, marks))
