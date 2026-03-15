from __future__ import annotations

import logging
import re
import shlex
import subprocess
from dataclasses import dataclass


LOG = logging.getLogger(__name__)


class TrafficMirrorError(RuntimeError):
    pass


@dataclass(frozen=True)
class MirrorRule:
    src_dev: str
    dst_dev: str


class TrafficMirrorManager:
    """
    Manage tc ingress mirroring on a remote Proxmox host.

    Notes:
    - Tap devices are created by Proxmox/QEMU when VMs are running.
    - This class does not create tap devices; it only manages qdisc/filter rules.
    - participant and target traffic are assumed to be on net0 -> tap<vmid>i0
    - sensor observation NIC is assumed to be on net1 -> tap<vmid>i1
    """

    INGRESS_PARENT = "ffff:"

    def __init__(
        self,
        proxmox_host: str,
        ssh_user: str = "root",
        ssh_options: list[str] | None = None,
    ) -> None:
        self.proxmox_host = proxmox_host
        self.ssh_user = ssh_user
        self.ssh_options = ssh_options or [
            "-o",
            "BatchMode=yes",
            "-o",
            "StrictHostKeyChecking=accept-new",
        ]

    @staticmethod
    def proxmox_tap_name(vmid: int, nic_index: int) -> str:
        return f"tap{vmid}i{nic_index}"

    def _ssh_base(self) -> list[str]:
        return [
            "ssh",
            *self.ssh_options,
            f"{self.ssh_user}@{self.proxmox_host}",
        ]

    def _run_remote(
        self,
        remote_args: list[str],
        *,
        check: bool = True,
    ) -> subprocess.CompletedProcess[str]:
        cmd = self._ssh_base() + remote_args
        LOG.debug("Running remote command: %s", shlex.join(cmd))

        result = subprocess.run(
            cmd,
            text=True,
            capture_output=True,
            check=False,
        )

        if check and result.returncode != 0:
            raise TrafficMirrorError(
                f"Command failed on node {self.proxmox_host}\n"
                f"cmd: {shlex.join(cmd)}\n"
                f"rc={result.returncode}\n"
                f"stdout:\n{result.stdout}\n"
                f"stderr:\n{result.stderr}"
            )
        return result

    def device_exists(self, dev: str) -> bool:
        result = self._run_remote(["ip", "link", "show", "dev", dev], check=False)
        return result.returncode == 0

    def require_device(self, dev: str) -> None:
        if not self.device_exists(dev):
            raise TrafficMirrorError(
                f"Expected device {dev} does not exist on node {self.proxmox_host}"
            )

    def ingress_exists(self, dev: str) -> bool:
        result = self._run_remote(["tc", "qdisc", "show", "dev", dev], check=False)
        output = result.stdout or ""
        return "ingress" in output and self.INGRESS_PARENT in output

    def ensure_ingress(self, dev: str) -> None:
        self.require_device(dev)

        if self.ingress_exists(dev):
            LOG.info("Ingress qdisc already present on %s", dev)
            return

        self._run_remote(["tc", "qdisc", "add", "dev", dev, "ingress"])
        LOG.info("Added ingress qdisc on %s (node=%s)", dev, self.proxmox_host)

    def remove_ingress(self, dev: str) -> None:
        if not self.device_exists(dev):
            LOG.info("Skipping ingress removal; device missing: %s", dev)
            return

        self._run_remote(["tc", "qdisc", "del", "dev", dev, "ingress"], check=False)
        LOG.info("Removed ingress qdisc on %s if present (node=%s)", dev, self.proxmox_host)

    def list_filters(self, dev: str) -> str:
        result = self._run_remote(
            ["tc", "filter", "show", "dev", dev, "parent", self.INGRESS_PARENT],
            check=False,
        )
        return result.stdout or ""

    def mirror_exists(self, src_dev: str, dst_dev: str) -> bool:
        output = self.list_filters(src_dev)
        return f"mirred egress mirror dev {dst_dev}" in output

    def add_mirror(self, src_dev: str, dst_dev: str) -> None:
        self.require_device(src_dev)
        self.require_device(dst_dev)
        self.ensure_ingress(src_dev)

        if self.mirror_exists(src_dev, dst_dev):
            LOG.info("Mirror already exists: %s -> %s", src_dev, dst_dev)
            return

        self._run_remote([
            "tc", "filter", "add",
            "dev", src_dev,
            "parent", self.INGRESS_PARENT,
            "protocol", "all",
            "u32", "match", "u32", "0", "0",
            "action", "mirred", "egress", "mirror", "dev", dst_dev,
        ])
        LOG.info("Added mirror: %s -> %s (node=%s)", src_dev, dst_dev, self.proxmox_host)

    def remove_mirror(self, src_dev: str, dst_dev: str) -> None:
        if not self.device_exists(src_dev):
            LOG.info("Skipping mirror removal; source device missing: %s", src_dev)
            return

        output = self.list_filters(src_dev)
        if not output.strip():
            LOG.info("No filters present on %s", src_dev)
            return

        blocks = self._split_filter_blocks(output)
        removed = False

        for block in blocks:
            if f"mirred egress mirror dev {dst_dev}" not in block:
                continue

            pref = self._extract_pref(block)
            if not pref:
                LOG.warning("Could not extract pref for %s -> %s", src_dev, dst_dev)
                continue

            self._run_remote(
                ["tc", "filter", "del", "dev", src_dev, "parent", self.INGRESS_PARENT, "pref", pref, "u32"],
                check=False,
            )
            removed = True
            LOG.info(
                "Removed mirror: %s -> %s (pref=%s, node=%s)",
                src_dev,
                dst_dev,
                pref,
                self.proxmox_host,
            )

        if not removed:
            LOG.info("No mirror found to remove: %s -> %s", src_dev, dst_dev)

    def ensure_session_mirrors(
        self,
        *,
        participant_vmid: int,
        target_vmids: list[int],
        sensor_vmid: int,
        participant_nic_index: int = 0,
        target_nic_index: int = 0,
        sensor_nic_index: int = 1,
    ) -> list[MirrorRule]:
        rules = self._build_rules(
            participant_vmid=participant_vmid,
            target_vmids=target_vmids,
            sensor_vmid=sensor_vmid,
            participant_nic_index=participant_nic_index,
            target_nic_index=target_nic_index,
            sensor_nic_index=sensor_nic_index,
        )

        for rule in rules:
            self.add_mirror(rule.src_dev, rule.dst_dev)

        return rules

    def remove_session_mirrors(
        self,
        *,
        participant_vmid: int,
        target_vmids: list[int],
        sensor_vmid: int,
        participant_nic_index: int = 0,
        target_nic_index: int = 0,
        sensor_nic_index: int = 1,
    ) -> list[MirrorRule]:
        rules = self._build_rules(
            participant_vmid=participant_vmid,
            target_vmids=target_vmids,
            sensor_vmid=sensor_vmid,
            participant_nic_index=participant_nic_index,
            target_nic_index=target_nic_index,
            sensor_nic_index=sensor_nic_index,
        )

        for rule in rules:
            self.remove_mirror(rule.src_dev, rule.dst_dev)

        return rules

    def _build_rules(
        self,
        *,
        participant_vmid: int,
        target_vmids: list[int],
        sensor_vmid: int,
        participant_nic_index: int,
        target_nic_index: int,
        sensor_nic_index: int,
    ) -> list[MirrorRule]:
        dst_dev = self.proxmox_tap_name(sensor_vmid, sensor_nic_index)

        rules: list[MirrorRule] = [
            MirrorRule(
                src_dev=self.proxmox_tap_name(participant_vmid, participant_nic_index),
                dst_dev=dst_dev,
            )
        ]

        for target_vmid in target_vmids:
            rules.append(
                MirrorRule(
                    src_dev=self.proxmox_tap_name(target_vmid, target_nic_index),
                    dst_dev=dst_dev,
                )
            )

        return rules

    @staticmethod
    def _split_filter_blocks(output: str) -> list[str]:
        lines = output.splitlines()
        blocks: list[list[str]] = []
        current: list[str] = []

        for line in lines:
            if line.startswith("filter "):
                if current:
                    blocks.append(current)
                current = [line]
            elif current:
                current.append(line)

        if current:
            blocks.append(current)

        return ["\n".join(block) for block in blocks]

    @staticmethod
    def _extract_pref(block: str) -> str | None:
        match = re.search(r"\bpref\s+(\d+)\b", block)
        return match.group(1) if match else None