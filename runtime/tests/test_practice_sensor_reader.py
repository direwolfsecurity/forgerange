"""SensorReader joins the sensor's output parts before reading lines.

Found on real hardware 2026-12-22: a full nmap scan made a 15 MB event file,
so dw-sensor wrote two parts and one line ran from the first into the second.
"""

from __future__ import annotations

import json

from runtime.guest_agent import ExecResult
from runtime.practice_sensor import SensorReader


class FakeGuest:
    def __init__(self, files: dict[str, str], manifest: dict):
        self.files = files
        self.manifest = manifest

    def run(self, vmid, script, *, timeout_s=30, check=True):
        return ExecResult(exitcode=0, out=json.dumps(self.manifest) + "\n", err="", timed_out=False)

    def read_file(self, vmid, path):
        return self.files[path]


def test_a_line_split_across_two_parts_is_read_whole():
    lines = [json.dumps({"t": "flow", "n": i, "src": "10.13.13.10"}) for i in range(5)]
    text = "\n".join(lines) + "\n"
    cut = len(lines[0]) + len(lines[1]) // 2  # inside the second line
    files = {"/out/run-x.jsonl.000": text[:cut], "/out/run-x.jsonl.001": text[cut:]}
    manifest = {"ok": True, "dir": "/out", "parts": ["run-x.jsonl.000", "run-x.jsonl.001"]}
    reader = SensorReader(None, node_hostname="pve", executor=FakeGuest(files, manifest))
    events, _ = reader.events("lab1001", 0.0, 1.0, "run-x")
    assert [e["n"] for e in events] == [0, 1, 2, 3, 4]


def test_a_capture_cut_inside_a_base64_group_is_decoded_whole():
    import base64

    raw = bytes(range(256)) * 10
    encoded = base64.b64encode(raw).decode()
    cut = 1001  # not a multiple of 4, like the sensor's real part size
    files = {"/out/run-x.pcap.b64.000": encoded[:cut], "/out/run-x.pcap.b64.001": encoded[cut:]}
    manifest = {"ok": True, "dir": "/out", "parts": ["run-x.pcap.b64.000", "run-x.pcap.b64.001"]}
    reader = SensorReader(None, node_hostname="pve", executor=FakeGuest(files, manifest))
    data, _ = reader.capture("lab1001", 0.0, 1.0, "run-x")
    assert data == raw
