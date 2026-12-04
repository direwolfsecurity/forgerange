# app/services/learn/pcap/arp.py
#
# The "arp" scenario: one small office network talking ARP.
#
# ARP (Address Resolution Protocol) turns an IP address into a MAC address
# on the local network. A host shouts a REQUEST to everyone ("Who has
# 10.0.0.5? Tell 10.0.0.9") and the owner answers with a REPLY straight back
# to the asker ("10.0.0.5 is at 00:50:56:12:34:56").
#
# Every try picks a new network, new hosts, new MAC addresses, new noise and
# a new order, so the answers change every time.
#
# What is always in the capture:
#   - the main exchange: the ASKER asks for the TARGET, the target replies.
#   - noise_pairs other request/reply pairs between other hosts.
# Optional parts (options, all off unless the exercise turns them on):
#   - unanswered: a host asks 2 to 4 times for an address nobody has.
#   - gratuitous: a host announces its own address without being asked.
#   - spoof:      ARP spoofing. The asker gets the real gateway's MAC, then an
#                 attacker sends replies nobody asked for, saying the gateway's
#                 IP is at the ATTACKER's MAC.
#
# An ARP frame on Ethernet is 42 bytes (no padding, as the sender sees it):
#   0-5   eth.dst          6-11  eth.src         12-13 eth.type (0x0806)
#   14-15 hardware type    16-17 protocol type   18 hw size  19 proto size
#   20-21 arp.opcode (1 = request, 2 = reply)
#   22-27 arp.src.hw_mac   28-31 arp.src.proto_ipv4
#   32-37 arp.dst.hw_mac   38-41 arp.dst.proto_ipv4

from __future__ import annotations

import ipaddress
import random
import struct

from .scenarios import Fact, FactSpec, OptionSpec, Scenario
from .trace import BROADCAST_MAC, Field, Frame, Trace, mac_bytes

ETHERTYPE_ARP = 0x0806
REQUEST = 1
REPLY = 2
ZERO_MAC = "00:00:00:00:00:00"

# Real company prefixes (OUIs), checked against Wireshark's own list
# (epan/manuf-data.c). Wireshark shows these as "VMware_12:34:56" and so on.
VENDORS = {
    "Apple": "00:03:93",
    "Dell": "00:14:22",
    "Google": "00:1a:11",
    "Raspberry Pi": "b8:27:eb",
    "VMware": "00:50:56",
}
GATEWAY_VENDOR = ("Cisco", "00:00:0c")

# How long the capture lasts, in microseconds.
SPAN_US = 20_000_000


# ------------------------------------------------------------ frames

def arp_frame(trace: Trace, at_us: int, op: int, sender_mac: str, sender_ip: str,
              target_mac: str, target_ip: str, eth_dst: str) -> Frame:
    data = (
        mac_bytes(eth_dst) + mac_bytes(sender_mac) + struct.pack("!H", ETHERTYPE_ARP)
        + struct.pack("!HHBBH", 1, 0x0800, 6, 4, op)
        + mac_bytes(sender_mac) + ipaddress.IPv4Address(sender_ip).packed
        + mac_bytes(target_mac) + ipaddress.IPv4Address(target_ip).packed
    )
    if op == REQUEST and sender_ip == target_ip:
        info = f"ARP Announcement for {sender_ip}"  # Wireshark calls a gratuitous request this
    elif op == REQUEST:
        info = f"Who has {target_ip}? Tell {sender_ip}"
    else:
        info = f"{sender_ip} is at {sender_mac}"
    fields = [
        Field("eth.dst", 0, 6, eth_dst),
        Field("eth.src", 6, 6, sender_mac),
        Field("eth.type", 12, 2, "0x0806 (ARP)"),
        Field("arp.opcode", 20, 2, f"{'request' if op == REQUEST else 'reply'} ({op})"),
        Field("arp.src.hw_mac", 22, 6, sender_mac),
        Field("arp.src.proto_ipv4", 28, 4, sender_ip),
        Field("arp.dst.hw_mac", 32, 6, target_mac),
        Field("arp.dst.proto_ipv4", 38, 4, target_ip),
    ]
    frame = Frame(number=0, time_us=at_us, data=data, source=sender_mac,
                  destination="Broadcast" if eth_dst == BROADCAST_MAC else eth_dst,
                  protocol="ARP", info=info, fields=fields)
    return trace.add(frame)


class Host:
    def __init__(self, ip: str, mac: str, vendor: str):
        self.ip = ip
        self.mac = mac
        self.vendor = vendor


def ask(trace: Trace, at_us: int, asker: Host, wanted_ip: str) -> Frame:
    return arp_frame(trace, at_us, REQUEST, asker.mac, asker.ip, ZERO_MAC, wanted_ip, BROADCAST_MAC)


def answer(trace: Trace, at_us: int, owner: Host, asker: Host) -> Frame:
    return arp_frame(trace, at_us, REPLY, owner.mac, owner.ip, asker.mac, asker.ip, asker.mac)


# ------------------------------------------------------------ the network

def _network(rng: random.Random) -> ipaddress.IPv4Network:
    """A private /24, different every try."""
    family = rng.randrange(3)
    if family == 0:
        return ipaddress.IPv4Network(f"192.168.{rng.randrange(0, 255)}.0/24")
    if family == 1:
        return ipaddress.IPv4Network(f"10.{rng.randrange(0, 256)}.{rng.randrange(0, 256)}.0/24")
    return ipaddress.IPv4Network(f"172.{rng.randrange(16, 32)}.{rng.randrange(0, 256)}.0/24")


class _Hosts:
    """Hands out unused host numbers and MAC addresses."""

    def __init__(self, rng: random.Random, net: ipaddress.IPv4Network):
        self.rng = rng
        self.net = net
        self.used_ips: set[int] = set()
        self.used_macs: set[str] = set()

    def ip(self, number: int | None = None) -> str:
        while number is None or number in self.used_ips:
            number = self.rng.randrange(2, 254)
        self.used_ips.add(number)
        return str(self.net.network_address + number)

    def mac(self, oui: str) -> str:
        while True:
            mac = oui + ":" + ":".join(f"{self.rng.randrange(256):02x}" for _ in range(3))
            if mac not in self.used_macs:
                self.used_macs.add(mac)
                return mac

    def host(self, vendor: str | None = None) -> Host:
        vendor = vendor or self.rng.choice(sorted(VENDORS))
        return Host(self.ip(), self.mac(VENDORS[vendor]), vendor)


def _at(rng: random.Random, low_us: int = 200_000, high_us: int = SPAN_US) -> int:
    return rng.randrange(low_us, high_us)


def _reply_gap(rng: random.Random) -> int:
    # A reply comes back fast: 0.15 to 3 milliseconds.
    return rng.randrange(150, 3_000)


def _count(frames: list[Frame], test) -> int:
    return sum(1 for f in frames if test(f))


def _opcode(frame: Frame) -> int:
    return struct.unpack_from("!H", frame.data, 20)[0]


# ------------------------------------------------------------ build

def build(rng: random.Random, options: dict) -> tuple[list[Frame], dict[str, Fact]]:
    net = _network(rng)
    hosts = _Hosts(rng, net)
    trace = Trace()

    gateway_number = rng.choice((1, 254))
    gateway = Host(hosts.ip(gateway_number), hosts.mac(GATEWAY_VENDOR[1]), GATEWAY_VENDOR[0])
    asker = hosts.host()
    target = hosts.host()

    # The main exchange. Nothing else ever asks for the target, and the asker
    # asks for nothing else except (with spoof) the gateway, so questions
    # about "the request for {target_ip}" have one answer.
    t = _at(rng, 500_000, SPAN_US - 2_000_000)
    request = ask(trace, t, asker, target.ip)
    reply = answer(trace, t + _reply_gap(rng), target, asker)

    # Noise: other hosts (and the gateway) asking each other.
    noise_pairs = int(options["noise_pairs"])
    others = [hosts.host() for _ in range(min(4, max(2, noise_pairs)))] if noise_pairs else []
    talkers = others + [gateway]
    for _ in range(noise_pairs):
        who, wanted = rng.sample(talkers, 2)
        t = _at(rng)
        ask(trace, t, who, wanted.ip)
        answer(trace, t + _reply_gap(rng), wanted, who)

    facts: dict[str, Fact] = {}

    unanswered_frames: list[Frame] = []
    if options["unanswered"]:
        lonely = others[0] if others else gateway
        missing_ip = hosts.ip()
        tries = rng.randint(2, 4)
        t = _at(rng, 300_000, SPAN_US - 4_500_000)
        for _ in range(tries):
            unanswered_frames.append(ask(trace, t, lonely, missing_ip))
            t += rng.randrange(900_000, 1_100_000)  # most systems try again about once a second

    announce = None
    if options["gratuitous"]:
        newcomer = hosts.host()
        announce = arp_frame(trace, _at(rng), REQUEST, newcomer.mac, newcomer.ip, ZERO_MAC, newcomer.ip,
                             BROADCAST_MAC)

    spoof_frames: list[Frame] = []
    gateway_reply = attacker_ask = None
    if options["spoof"]:
        attacker = hosts.host()
        t = rng.randrange(200_000, 3_000_000)
        ask(trace, t, asker, gateway.ip)
        gateway_reply = answer(trace, t + _reply_gap(rng), gateway, asker)
        # The attacker first learns the victim's MAC the honest way ...
        t += rng.randrange(1_000_000, 3_000_000)
        attacker_ask = ask(trace, t, attacker, asker.ip)
        answer(trace, t + _reply_gap(rng), asker, attacker)
        # ... then keeps telling the victim "the gateway is at MY MAC".
        for _ in range(rng.randint(3, 6)):
            t += rng.randrange(1_500_000, 2_500_000)
            spoof_frames.append(arp_frame(trace, t, REPLY, attacker.mac, gateway.ip, asker.mac, asker.ip,
                                          asker.mac))

    frames = trace.finish()

    def here(value: str, frame: Frame, field_name: str, filter_text: str) -> Fact:
        frame.find(field_name)  # the field must really be in that frame
        return Fact(value=value, frame=frame.number, field=field_name, filter=filter_text)

    asked_for_target = f"arp.opcode == 1 && arp.dst.proto_ipv4 == {target.ip}"
    target_said = f"arp.opcode == 2 && arp.src.proto_ipv4 == {target.ip}"
    facts.update({
        "asker_ip": here(asker.ip, request, "arp.src.proto_ipv4", asked_for_target),
        "asker_mac": here(asker.mac, request, "arp.src.hw_mac", asked_for_target),
        "target_ip": here(target.ip, request, "arp.dst.proto_ipv4", asked_for_target),
        "target_mac": here(target.mac, reply, "arp.src.hw_mac", target_said),
        "target_vendor": here(target.vendor, reply, "eth.src", target_said),
        "request_frame": here(str(request.number), request, "arp.dst.proto_ipv4", asked_for_target),
        "reply_frame": here(str(reply.number), reply, "arp.src.proto_ipv4", target_said),
        "request_eth_dst": here(BROADCAST_MAC, request, "eth.dst", asked_for_target),
        "request_target_mac": here(ZERO_MAC, request, "arp.dst.hw_mac", asked_for_target),
        "reply_eth_dst": here(asker.mac, reply, "eth.dst", target_said),
        "request_opcode": here(str(REQUEST), request, "arp.opcode", "arp.opcode == 1"),
        "reply_opcode": here(str(REPLY), reply, "arp.opcode", "arp.opcode == 2"),
        "frame_count": Fact(value=str(len(frames)), filter=""),
        "request_count": Fact(value=str(_count(frames, lambda f: _opcode(f) == REQUEST)), filter="arp.opcode == 1"),
        "reply_count": Fact(value=str(_count(frames, lambda f: _opcode(f) == REPLY)), filter="arp.opcode == 2"),
        "broadcast_count": Fact(value=str(_count(frames, lambda f: f.destination == "Broadcast")),
                                filter=f"eth.dst == {BROADCAST_MAC}"),
        "network": Fact(value=str(net)),
    })

    if unanswered_frames:
        first = unanswered_frames[0]
        lonely_filter = f"arp.dst.proto_ipv4 == {first.find('arp.dst.proto_ipv4').shows}"
        facts["unanswered_ip"] = here(first.find("arp.dst.proto_ipv4").shows, first, "arp.dst.proto_ipv4",
                                      lonely_filter)
        facts["unanswered_asker_ip"] = here(first.find("arp.src.proto_ipv4").shows, first, "arp.src.proto_ipv4",
                                            lonely_filter)
        facts["unanswered_tries"] = Fact(value=str(len(unanswered_frames)), filter=lonely_filter)

    if announce is not None:
        announced = "arp.isgratuitous == 1"
        facts["gratuitous_ip"] = here(announce.find("arp.src.proto_ipv4").shows, announce, "arp.src.proto_ipv4",
                                      announced)
        facts["gratuitous_mac"] = here(announce.find("arp.src.hw_mac").shows, announce, "arp.src.hw_mac", announced)
        facts["gratuitous_frame"] = here(str(announce.number), announce, "arp.src.proto_ipv4", announced)

    if spoof_frames:
        spoof_frames.sort(key=lambda f: f.number)
        claims = f"arp.opcode == 2 && arp.src.proto_ipv4 == {gateway.ip}"
        attacker_mac = spoof_frames[0].find("arp.src.hw_mac").shows
        facts["gateway_ip"] = here(gateway.ip, gateway_reply, "arp.src.proto_ipv4", claims)
        facts["gateway_mac"] = here(gateway.mac, gateway_reply, "arp.src.hw_mac", claims)
        facts["attacker_mac"] = here(attacker_mac, spoof_frames[0], "arp.src.hw_mac", claims)
        facts["attacker_ip"] = here(attacker_ask.find("arp.src.proto_ipv4").shows, attacker_ask,
                                    "arp.src.proto_ipv4", f"arp.src.hw_mac == {attacker_mac}")
        facts["spoof_frame"] = here(str(spoof_frames[0].number), spoof_frames[0], "arp.src.hw_mac", claims)
        facts["victim_ip"] = here(asker.ip, spoof_frames[0], "arp.dst.proto_ipv4", claims)
        facts["victim_mac"] = here(asker.mac, spoof_frames[0], "eth.dst", claims)
        facts["spoof_count"] = Fact(value=str(len(spoof_frames)),
                                    filter=f"arp.opcode == 2 && arp.src.hw_mac == {attacker_mac}"
                                           f" && arp.src.proto_ipv4 == {gateway.ip}")
    return frames, facts


_VENDOR_CHOICES = tuple(sorted(VENDORS))

ARP = Scenario(
    key="arp",
    version=1,
    title="ARP on a small office network",
    about="One host asks who has an IP address and the owner replies, among other ARP traffic. "
          "Optional: an address nobody answers for, a gratuitous ARP, and ARP spoofing of the gateway.",
    options=(
        OptionSpec("noise_pairs", "int", 3, "Other request and reply pairs between other hosts.", 0, 12),
        OptionSpec("unanswered", "bool", False, "A host asks 2 to 4 times for an address nobody has."),
        OptionSpec("gratuitous", "bool", False, "A new host announces its own address (gratuitous ARP)."),
        OptionSpec("spoof", "bool", False,
                   "ARP spoofing: an attacker keeps telling the asker that the gateway's IP is at the attacker's MAC."),
    ),
    facts=(
        FactSpec("asker_ip", "ip", "The IP address that asks for the target (sender of the main request).",
                 "192.168.1.23"),
        FactSpec("asker_mac", "mac", "The asker's MAC address.", "00:50:56:3a:11:9c"),
        FactSpec("target_ip", "ip", "The IP address the asker wants to reach (the main request asks for it).",
                 "192.168.1.40"),
        FactSpec("target_mac", "mac", "The MAC address in the target's reply: the answer to the main request.",
                 "b8:27:eb:5d:02:e1"),
        FactSpec("target_vendor", "text", "The company that made the target's network card (from its MAC).",
                 "Raspberry Pi", choices=_VENDOR_CHOICES),
        FactSpec("request_frame", "number", "Frame number of the main request.", "7"),
        FactSpec("reply_frame", "number", "Frame number of the target's reply.", "8"),
        FactSpec("request_eth_dst", "mac", "Ethernet destination of the main request (always broadcast).",
                 "ff:ff:ff:ff:ff:ff"),
        FactSpec("request_target_mac", "mac", "Target MAC field inside the request (all zeros: not known yet).",
                 "00:00:00:00:00:00"),
        FactSpec("reply_eth_dst", "mac", "Ethernet destination of the reply (the asker's MAC: replies are unicast).",
                 "00:50:56:3a:11:9c"),
        FactSpec("request_opcode", "number", "The opcode number of an ARP request (1).", "1"),
        FactSpec("reply_opcode", "number", "The opcode number of an ARP reply (2).", "2"),
        FactSpec("frame_count", "number", "How many frames are in the capture.", "14", located=False),
        FactSpec("request_count", "number", "How many ARP requests (opcode 1) are in the capture.", "8",
                 located=False),
        FactSpec("reply_count", "number", "How many ARP replies (opcode 2) are in the capture.", "6", located=False),
        FactSpec("broadcast_count", "number", "How many frames went to the broadcast MAC address.", "8",
                 located=False),
        FactSpec("network", "text", "The /24 network the hosts are on.", "192.168.1.0/24", located=False),
        FactSpec("unanswered_ip", "ip", "The address that was asked for but never answered.", "192.168.1.77",
                 needs="unanswered"),
        FactSpec("unanswered_asker_ip", "ip", "Who kept asking for the unanswered address.", "192.168.1.12",
                 needs="unanswered"),
        FactSpec("unanswered_tries", "number", "How many times the unanswered address was asked for.", "3",
                 needs="unanswered", located=False),
        FactSpec("gratuitous_ip", "ip", "The address a host announced for itself (gratuitous ARP).",
                 "192.168.1.88", needs="gratuitous"),
        FactSpec("gratuitous_mac", "mac", "The MAC address of the host that announced itself.",
                 "00:14:22:7e:01:aa", needs="gratuitous"),
        FactSpec("gratuitous_frame", "number", "Frame number of the gratuitous ARP.", "5", needs="gratuitous"),
        FactSpec("gateway_ip", "ip", "The gateway's IP address (the one the attacker pretends to be).",
                 "192.168.1.1", needs="spoof"),
        FactSpec("gateway_mac", "mac", "The gateway's real MAC address (its own reply to the asker).",
                 "00:00:0c:4b:20:19", needs="spoof"),
        FactSpec("attacker_mac", "mac", "The attacker's MAC address (in the replies nobody asked for).",
                 "00:03:93:61:7d:05", needs="spoof"),
        FactSpec("attacker_ip", "ip", "The attacker's own IP address (from its own honest request).",
                 "192.168.1.66", needs="spoof"),
        FactSpec("spoof_frame", "number", "Frame number of the first spoofed reply.", "11", needs="spoof"),
        FactSpec("victim_ip", "ip", "Who gets the spoofed replies (the asker's IP, shown in a spoofed reply).",
                 "192.168.1.23", needs="spoof"),
        FactSpec("victim_mac", "mac", "Where the spoofed replies are sent (the asker's MAC).",
                 "00:50:56:3a:11:9c", needs="spoof"),
        FactSpec("spoof_count", "number", "How many spoofed replies the attacker sent.", "4", needs="spoof",
                 located=False),
    ),
    build=build,
)
