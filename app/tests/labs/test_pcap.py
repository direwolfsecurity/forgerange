# The plain-Python pcap writer and the first generator. The files must read
# like real captures: right format, right checksums, a TCP conversation whose
# sequence numbers line up.

import base64
import random
import struct

import pytest

from app.services.pcap_generators import GeneratorError, http_basic_login
from app.services.pcap_writer import ACK, SYN, Capture, checksum, ipv4, read_pcap, tcp, udp

from .helpers import tcp_segments


def test_checksum_known_value():
    # The worked example from RFC 1071 section 3.
    data = bytes([0x00, 0x01, 0xF2, 0x03, 0xF4, 0xF5, 0xF6, 0xF7])
    assert checksum(data) == (~0xDDF2) & 0xFFFF


def test_ip_header_checksum_verifies():
    packet = ipv4("10.0.0.1", "10.0.0.2", 6, b"x" * 10, ident=7)
    assert checksum(packet[:20]) == 0


def test_tcp_and_udp_checksums_verify():
    def pseudo(proto, length):
        return bytes([10, 0, 0, 1, 10, 0, 0, 2, 0, proto]) + struct.pack("!H", length)

    seg = tcp("10.0.0.1", "10.0.0.2", 1234, 80, 1, 0, SYN, b"hello")
    assert checksum(pseudo(6, len(seg)) + seg) == 0
    dgram = udp("10.0.0.1", "10.0.0.2", 5353, 53, b"abc")
    assert checksum(pseudo(17, len(dgram)) + dgram) == 0


def test_capture_round_trip_and_ordering():
    cap = Capture(start=1000)
    cap.add(2_500_000, b"\x01" * 60)
    cap.add(10, b"\x02" * 60)
    packets = read_pcap(cap.to_bytes())
    assert [p[1][0] for p in packets] == [2, 1]
    assert packets[0][0] == pytest.approx(1000.00001)
    assert packets[1][0] == pytest.approx(1002.5)


def test_generator_is_deterministic():
    a = http_basic_login(random.Random(42), {})
    b = http_basic_login(random.Random(42), {})
    c = http_basic_login(random.Random(43), {})
    assert a.content == b.content and a.answers == b.answers
    assert a.content != c.content


def test_login_can_be_recovered_from_the_capture():
    made = http_basic_login(random.Random(7), {"client_ip": "192.168.103.100", "secret_text": "code FLAG{abc}"})
    token = base64.b64encode(f"{made.answers['username']}:{made.answers['password']}".encode()).decode()
    assert f"Authorization: Basic {token}".encode() in made.content
    assert made.answers["server_host"].encode()[:4] in made.content
    assert b"code FLAG{abc}" in made.content


def test_tcp_sequence_numbers_line_up():
    made = http_basic_login(random.Random(9), {})
    segments = tcp_segments([frame for _, frame in read_pcap(made.content)])
    assert len(segments) == 20  # two connections of 10 segments
    next_seq = {}
    for src, dst, sport, dport, seq, ack, flags, data in segments:
        me, peer = (src, sport), (dst, dport)
        if flags & SYN and not flags & ACK:
            next_seq = {k: v for k, v in next_seq.items() if k[0][1] != sport and k[1][1] != sport}
        if (me, peer) in next_seq:
            assert seq == next_seq[(me, peer)]
        if flags & ACK and (peer, me) in next_seq:
            assert ack == next_seq[(peer, me)]
        used = len(data) + (1 if flags & 0x03 else 0)
        next_seq[(me, peer)] = (seq + used) & 0xFFFFFFFF


@pytest.mark.parametrize("args", [
    {"client_ip": "not-an-ip"},
    {"decoys": 99},
    {"secret_text": "<script>"},
    {"surprise": 1},
])
def test_bad_args_refused(args):
    with pytest.raises(GeneratorError):
        http_basic_login(random.Random(1), args)
