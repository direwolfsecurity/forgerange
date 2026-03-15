from __future__ import annotations

import logging
import os
import shlex
import shutil
import subprocess
import tempfile
import textwrap
import time
from dataclasses import dataclass

from runtime.proxmox_client import ProxmoxClient


LOG = logging.getLogger(__name__)


class ZeekProvisioningError(RuntimeError):
    pass


@dataclass(frozen=True)
class ZeekSSHConfig:
    host: str
    username: str
    password: str
    port: int = 22


@dataclass(frozen=True)
class ZeekRuntimeConfig:
    management_ip: str
    runtime_interface: str = "ens19"
    node_cfg_path: str = "/opt/zeek/etc/node.cfg"
    logs_path: str = "/opt/zeek/logs/current"


class ZeekProvisioner:
    """
    Provision Zeek inside the sensor VM over SSH.

    Assumptions:
    - Zeek sensor gets DHCP on management net0
    - sensor is reachable over SSH
    - sshpass is available on ForgeRange host VM
    - runtime observation NIC is ens19
    - remote SSH user can run required commands with sudo -n
    """

    ZEEKCTL = "/opt/zeek/bin/zeekctl"

    def __init__(
        self,
        proxmox: ProxmoxClient,
        ssh_config: ZeekSSHConfig,
    ) -> None:
        self.proxmox = proxmox
        self.ssh = ssh_config
        self._assert_local_dependencies()

    def _assert_local_dependencies(self) -> None:
        if shutil.which("sshpass") is None:
            raise ZeekProvisioningError(
                "sshpass is not installed on the ForgeRange host. "
                "Install it with: sudo apt install sshpass"
            )

    def wait_for_ssh(
        self,
        *,
        management_ip: str,
        timeout_s: int = 120,
        poll_interval_s: float = 5.0,
    ) -> None:
        deadline = time.monotonic() + timeout_s
        last_error: str | None = None

        while time.monotonic() < deadline:
            try:
                output = self._ssh_capture(management_ip, "echo OK").strip()
                if output == "OK":
                    return
            except Exception as exc:
                last_error = str(exc)

            time.sleep(poll_interval_s)

        raise ZeekProvisioningError(
            f"Timed out waiting for SSH on {management_ip}. Last error: {last_error}"
        )

    def discover_management_ip(
        self,
        *,
        sensor_vmid: int,
        node_hostname: str,
        timeout_s: int = 240,
        poll_interval_s: float = 5.0,
    ) -> str:
        try:
            ip_addr = self.proxmox.wait_for_guest_ipv4_address(
                sensor_vmid,
                node_hostname=node_hostname,
                preferred_interface_names=("ens18", "eth0"),
                poll_interval_s=poll_interval_s,
                timeout_s=timeout_s,
            )
            LOG.info(
                "Discovered Zeek management IP for VM %s: %s",
                sensor_vmid,
                ip_addr,
            )
            return ip_addr
        except Exception as exc:
            raise ZeekProvisioningError(
                f"Timed out discovering management IP for Zeek VM {sensor_vmid}: {exc}"
            ) from exc

    def render_node_cfg(self, runtime_interface: str) -> str:
        return textwrap.dedent(
            f"""\
            [zeek]
            type=standalone
            host=localhost
            interface={runtime_interface}
            """
        )

    def push_node_cfg(
        self,
        *,
        management_ip: str,
        runtime_interface: str = "ens19",
        node_cfg_path: str = "/opt/zeek/etc/node.cfg",
    ) -> None:
        content = self.render_node_cfg(runtime_interface)

        with tempfile.NamedTemporaryFile("w", delete=False) as tmp:
            tmp.write(content)
            local_path = tmp.name

        try:
            remote_tmp = "/tmp/node.cfg.forgerange"

            self._scp_to_host(
                local_path=local_path,
                remote_host=management_ip,
                remote_path=remote_tmp,
            )
            self._ssh(
                management_ip,
                f"sudo -n mv {shlex.quote(remote_tmp)} {shlex.quote(node_cfg_path)} && "
                f"sudo -n chown root:root {shlex.quote(node_cfg_path)} && "
                f"sudo -n chmod 644 {shlex.quote(node_cfg_path)}",
            )
            LOG.info("Pushed Zeek node.cfg to %s", management_ip)
        finally:
            try:
                os.unlink(local_path)
            except OSError:
                pass

    def configure_sensor(
        self,
        *,
        management_ip: str,
        runtime_interface: str = "ens19",
    ) -> ZeekRuntimeConfig:
        self.assert_interface_exists(
            management_ip=management_ip,
            interface_name=runtime_interface,
        )
        self.assert_sudo_ready(management_ip=management_ip)
        self.push_node_cfg(
            management_ip=management_ip,
            runtime_interface=runtime_interface,
        )
        return ZeekRuntimeConfig(
            management_ip=management_ip,
            runtime_interface=runtime_interface,
        )

    def start_zeek(self, *, management_ip: str) -> None:
        self._ssh(
            management_ip,
            f"sudo -n systemctl stop zeek || true; "
            f"sudo -n {self.ZEEKCTL} deploy",
        )
        LOG.info("Started Zeek on %s", management_ip)

    def stop_zeek(self, *, management_ip: str) -> None:
        self._ssh(
            management_ip,
            f"sudo -n {self.ZEEKCTL} stop || true",
        )
        LOG.info("Stopped Zeek on %s", management_ip)

    def zeek_status(self, *, management_ip: str) -> str:
        return self._ssh_capture(
            management_ip,
            f"sudo -n {self.ZEEKCTL} status || true",
        )

    def assert_zeek_running(self, *, management_ip: str) -> None:
        status = self.zeek_status(management_ip=management_ip)
        if "running" not in status.lower():
            raise ZeekProvisioningError(
                f"Zeek does not appear to be running on {management_ip}\n{status}"
            )

    def assert_interface_exists(
        self,
        *,
        management_ip: str,
        interface_name: str,
    ) -> None:
        output = self._ssh_capture(
            management_ip,
            f"ip link show {shlex.quote(interface_name)} >/dev/null 2>&1 && echo OK || echo MISSING",
        ).strip()
        if output != "OK":
            raise ZeekProvisioningError(
                f"Interface {interface_name} not present on Zeek sensor {management_ip}"
            )

    def assert_sudo_ready(self, *, management_ip: str) -> None:
        output = self._ssh_capture(
            management_ip,
            "sudo -n true >/dev/null 2>&1 && echo OK || echo NO",
        ).strip()
        if output != "OK":
            raise ZeekProvisioningError(
                f"Passwordless sudo is not available for SSH user on {management_ip}"
            )

    def verify_logs_path(
        self,
        *,
        management_ip: str,
        logs_path: str = "/opt/zeek/logs/current",
        required_file: str = "loaded_scripts.log",
    ) -> None:
        required_path = f"{logs_path}/{required_file}"
        output = self._ssh_capture(
            management_ip,
            f"sudo -n test -f {shlex.quote(required_path)} && echo OK || echo MISSING",
        ).strip()
        if output != "OK":
            raise ZeekProvisioningError(
                f"Zeek required log missing on {management_ip}: {required_path}"
            )

    def conn_log_exists(
        self,
        *,
        management_ip: str,
        logs_path: str = "/opt/zeek/logs/current",
    ) -> bool:
        conn_log = f"{logs_path}/conn.log"
        output = self._ssh_capture(
            management_ip,
            f"sudo -n test -f {shlex.quote(conn_log)} && echo YES || echo NO",
        ).strip()
        return output == "YES"

    def tail_conn_log(
        self,
        *,
        management_ip: str,
        lines: int = 10,
        logs_path: str = "/opt/zeek/logs/current",
    ) -> str:
        conn_log = f"{logs_path}/conn.log"
        return self._ssh_capture(
            management_ip,
            f"sudo -n tail -n {int(lines)} {shlex.quote(conn_log)} || true",
        )

    def tcpdump_sample(
        self,
        *,
        management_ip: str,
        runtime_interface: str = "ens19",
        packet_count: int = 10,
        timeout_s: int = 10,
    ) -> str:
        return self._ssh_capture(
            management_ip,
            f"sudo -n timeout {int(timeout_s)} tcpdump -nn -i {shlex.quote(runtime_interface)} "
            f"-c {int(packet_count)} || true",
        )

    def _ssh(self, host: str, remote_command: str) -> None:
        cmd = self._ssh_command(host, remote_command)
        result = subprocess.run(
            cmd,
            text=True,
            capture_output=True,
            check=False,
            timeout=30,
        )
        if result.returncode != 0:
            raise ZeekProvisioningError(
                f"SSH command failed on {host}\n"
                f"cmd={' '.join(cmd)}\n"
                f"stdout:\n{result.stdout}\n"
                f"stderr:\n{result.stderr}"
            )

    def _ssh_capture(self, host: str, remote_command: str) -> str:
        cmd = self._ssh_command(host, remote_command)
        result = subprocess.run(
            cmd,
            text=True,
            capture_output=True,
            check=False,
            timeout=30,
        )
        if result.returncode != 0:
            raise ZeekProvisioningError(
                f"SSH command failed on {host}\n"
                f"cmd={' '.join(cmd)}\n"
                f"stdout:\n{result.stdout}\n"
                f"stderr:\n{result.stderr}"
            )
        return result.stdout

    def _scp_to_host(
        self,
        *,
        local_path: str,
        remote_host: str,
        remote_path: str,
    ) -> None:
        cmd = [
            "sshpass",
            "-p",
            self.ssh.password,
            "scp",
            "-o",
            "StrictHostKeyChecking=no",
            "-o",
            "UserKnownHostsFile=/dev/null",
            "-P",
            str(self.ssh.port),
            local_path,
            f"{self.ssh.username}@{remote_host}:{remote_path}",
        ]
        result = subprocess.run(
            cmd,
            text=True,
            capture_output=True,
            check=False,
            timeout=30,
        )
        if result.returncode != 0:
            raise ZeekProvisioningError(
                f"SCP failed to {remote_host}\n"
                f"stdout:\n{result.stdout}\n"
                f"stderr:\n{result.stderr}"
            )

    def _ssh_command(self, host: str, remote_command: str) -> list[str]:
        return [
            "sshpass",
            "-p",
            self.ssh.password,
            "ssh",
            "-o",
            "StrictHostKeyChecking=no",
            "-o",
            "UserKnownHostsFile=/dev/null",
            "-p",
            str(self.ssh.port),
            f"{self.ssh.username}@{host}",
            remote_command,
        ]