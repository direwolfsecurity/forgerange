# runtime/practice_sensor.py
#
# The Practice lab sensor on each practice server (range
# assets/white/practice-proxmox, "Lab sensor"): make it, check it, and read
# one run's flows, alerts and capture from it. Only Proxmox and guest-agent
# work happens here; the database side is runtime/practice_worker.py.
#
# The sensor is VM 8999, a linked clone of template "practice-sensor". It has
# card i on lab bridge first+i, with a MAC that names the bridge, and no
# address anywhere, so it can only listen. The host service
# direwolf-lab-mirror copies each lab VM's traffic to it. ForgeRange never
# logs in: it runs /usr/local/bin/dw-sensor through the guest agent and
# reads the files it writes (in parts, under the agent's 16 MiB read limit).
#
# Optional by design: a server without the template simply has no sensor,
# and its runs get a profile that says so.

from __future__ import annotations

import base64
import json
import re
import shlex
from dataclasses import dataclass
from typing import Any

from runtime.guest_agent import GuestExecutor

SENSOR_TEMPLATE = "practice-sensor"
SENSOR_VMID = 8999
SENSOR_NAME = "practice-sensor-live"
# The host's copier (range sensor-host.sh, direwolf-lab-mirror) tags the sensor VM
# with this while it copies lab traffic to it. No tag: the sensor sees only broadcasts.
MIRROR_TAG = "dw-mirror"
SENSOR_BIN = "/usr/local/bin/dw-sensor"
MAC_PREFIX = "02:44:57:53"
MAX_CARDS = 32               # Proxmox allows net0 .. net31
CLONE_TIMEOUT_S = 600
COMMAND_TIMEOUT_S = 120
CAPTURE_MAX_MB = 50

_PART = re.compile(r"^[A-Za-z0-9_.-]+$")


class SensorError(RuntimeError):
    """The sensor could not be made or read. The message is for the admin page."""


def sensor_mac(bridge_number: int) -> str:
    """vmbr1003 -> 02:44:57:53:03:EB (dw-sensor names that card lab1003)."""
    return f"{MAC_PREFIX}:{bridge_number >> 8:02X}:{bridge_number & 0xFF:02X}"


def sensor_iface(bridge: str) -> str:
    if not bridge.startswith("vmbr") or not bridge[4:].isdigit():
        raise ValueError(f"not a lab bridge: {bridge!r}")
    return "lab" + bridge[4:]


def card_settings(bridges: list[str]) -> dict[str, str]:
    """net0..netN for the sensor: one listen-only card per lab bridge."""
    if len(bridges) > MAX_CARDS:
        raise SensorError(f"a VM can have at most {MAX_CARDS} cards; this server has {len(bridges)} lab bridges")
    return {f"net{i}": f"virtio={sensor_mac(int(bridge[4:]))},bridge={bridge},firewall=0"
            for i, bridge in enumerate(bridges)}


@dataclass
class SensorCheck:
    state: str                 # running | started | made | no_template | taken | error
    detail: str = ""
    status: dict | None = None


def ensure_sensor(pve: Any, *, node_hostname: str, pool: str, bridges: list[str]) -> SensorCheck:
    """Make the sensor VM if the template is here and it is missing; start it if stopped."""
    vms = pve.list_vms(node_hostname=node_hostname)
    by_id = {int(vm["vmid"]): vm for vm in vms}
    current = by_id.get(SENSOR_VMID)
    if current is not None:
        if current.get("template") or current.get("name") != SENSOR_NAME:
            return SensorCheck("taken", f"VM {SENSOR_VMID} is used by something else ({current.get('name')})")
        if current.get("status") != "running":
            pve.start_vm(SENSOR_VMID, node_hostname=node_hostname, wait=True)
            return SensorCheck("started")
        return SensorCheck("running")
    template = next((vm for vm in vms if vm.get("template") and vm.get("name") == SENSOR_TEMPLATE), None)
    if template is None:
        return SensorCheck("no_template")
    pve.clone_vm(int(template["vmid"]), SENSOR_NAME, node_hostname=node_hostname, full=False,
                 newid=SENSOR_VMID, pool=pool, wait=True, timeout_s=CLONE_TIMEOUT_S)
    pve.update_vm_config(SENSOR_VMID, node_hostname=node_hostname, onboot=1, **card_settings(bridges))
    pve.start_vm(SENSOR_VMID, node_hostname=node_hostname, wait=True)
    return SensorCheck("made")


class SensorReader:
    """Runs dw-sensor in the sensor VM and reads what it wrote."""

    def __init__(self, pve: Any, *, node_hostname: str, executor: GuestExecutor | None = None):
        self.guest = executor or GuestExecutor(pve, node_hostname=node_hostname)

    def _run(self, *args: str) -> dict:
        script = " ".join(shlex.quote(a) for a in (SENSOR_BIN, *args))
        result = self.guest.run(SENSOR_VMID, script, timeout_s=COMMAND_TIMEOUT_S, check=False)
        if result.timed_out:
            raise SensorError(f"dw-sensor {args[0]} timed out")
        text = (result.out or "").strip().splitlines()
        try:
            data = json.loads(text[-1]) if text else {}
        except ValueError:
            data = {}
        if result.exitcode != 0 or not data.get("ok"):
            detail = data.get("error") or (result.err or result.out or "").strip()[:300]
            raise SensorError(f"dw-sensor {args[0]} failed: {detail}")
        return data

    def _parts(self, manifest: dict) -> list[str]:
        folder = str(manifest.get("dir") or "")
        out = []
        for part in manifest.get("parts") or []:
            if not _PART.match(str(part)):
                raise SensorError(f"odd part name from the sensor: {part!r}")
            out.append(self.guest.read_file(SENSOR_VMID, f"{folder}/{part}"))
        return out

    def status(self) -> dict:
        return self._run("status")

    def events(self, iface: str, since: float, until: float, name: str) -> tuple[list[dict], dict]:
        manifest = self._run("events", "--iface", iface, "--since", f"{since:.3f}", "--until", f"{until:.3f}",
                             "--out", name)
        # The sensor cuts its output into parts by size, so a line can run from
        # one part into the next. Join the parts first, then split the lines.
        text = "".join(self._parts(manifest))
        events = []
        for line in text.split("\n"):
            if line.strip():
                events.append(json.loads(line))
        return events, manifest

    def capture(self, iface: str, since: float, until: float, name: str,
                max_mb: int = CAPTURE_MAX_MB) -> tuple[bytes, dict]:
        manifest = self._run("capture", "--iface", iface, "--since", f"{since:.3f}", "--until", f"{until:.3f}",
                             "--out", name, "--max-mb", str(max_mb))
        # Same here: the parts are one base64 text cut by size, not by 4-character
        # groups, so decode them together.
        data = base64.b64decode("".join(self._parts(manifest)))
        return data, manifest

    def clean(self, name: str) -> None:
        self._run("clean", name)


def mirror_on(vm: dict) -> bool:
    """True when the sensor VM (a row of the Proxmox VM list) carries the copier's tag."""
    tags = str(vm.get("tags") or "").replace(",", ";").replace(" ", ";")
    return MIRROR_TAG in [t for t in tags.split(";") if t]
