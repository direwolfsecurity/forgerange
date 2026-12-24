#!/usr/bin/env python3
"""End-to-end check of a Practice lab's environment, without Proxmox.

Builds a pretend lab from Linux network namespaces (a Kali and a target on one
bridge, a real sshd on the target), runs the real builder code
(runtime/practice_environment.py) on the target, and looks at it from Kali with
nmap, like a student would.

Needs root on a throwaway Linux box, not a server: iproute2, nftables, nmap,
openssh-server, ping, python3. From the repo root:

    sudo python3 scripts/practice_environment_e2e.py
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.practice.environment import resolve  # noqa: E402
from runtime import practice_environment  # noqa: E402

BRIDGE, KALI_IP, TARGET_IP = "drlab0", "10.13.13.10", "10.13.13.50"
failures = 0


def sh(command: str, **kw) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", "-c", command], capture_output=True, text=True, **kw)


def check(name: str, ok: bool, detail: str = "") -> None:
    global failures
    failures += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + (f"\n{detail}" if not ok else ""))


class Box:
    """A pretend VM: its own network, and its own list of network namespaces."""

    def __init__(self, card: str, ip: str):
        self.process = subprocess.Popen(["unshare", "-n", "-m", "-p", "-f", "--kill-child", "--mount-proc",
                                         "sh", "-c", "echo up; exec sleep 600"],
                                        stdout=subprocess.PIPE, text=True)
        self.process.stdout.readline()
        # Everything started in the box lives in its own process namespace, so it ends with the box.
        inside = sh(f"pgrep -P {self.process.pid}").stdout.strip()
        self.enter = ["nsenter", "-t", inside, "-n", "-m", "-p"]
        done = sh(f"ip link add {card} type veth peer name eth0 netns {inside} && "
                  f"ip link set {card} master {BRIDGE} up")
        assert done.returncode == 0, done.stderr
        self.run_text(f"mkdir -p /run/netns /etc/forgerange; mount -t tmpfs none /run/netns; "
                      f"mount -t tmpfs none /etc/forgerange; "
                      f"ip link set lo up; ip addr add {ip}/24 dev eth0; ip link set eth0 up")

    def run_text(self, script: str, timeout: float = 90) -> str:
        done = subprocess.run([*self.enter, "bash", "-c", script], capture_output=True, text=True, timeout=timeout)
        if done.returncode:
            raise RuntimeError(done.stderr or done.stdout)
        return done.stdout


class Guest:
    """Stands in for GuestExecutor: same calls, run inside the pretend target."""

    def __init__(self, box: Box, shims: str):
        self.box, self.shims = box, shims

    def run(self, vmid, script, *, timeout_s=30, check=True):
        return self.box.run_text(f"export PATH={self.shims}:$PATH\n{script}", timeout=timeout_s)

    def write_file(self, vmid, path, content, *, mode=None):
        subprocess.run([*self.box.enter, "bash", "-c", f"cat > {path} && chmod {mode or '0644'} {path}"],
                       input=content, text=True, check=True)


def open_ports(text: str) -> list[int]:
    return [int(p) for p in re.findall(r"^(\d+)/tcp\s+open", text, re.M)]


def main() -> int:
    missing = [tool for tool in ("ip", "nft", "nmap", "ping", "unshare", "nsenter") if not shutil.which(tool)]
    if os.geteuid() != 0 or missing:
        print("Run as root, with these installed:", ", ".join(missing) or "(all there)")
        return 2
    shims = tempfile.mkdtemp()
    # No systemd in a namespace: start the command in the background instead.
    Path(shims, "systemd-run").write_text(
        '#!/bin/bash\nwhile [[ "$1" == --* ]]; do shift; done\nsetsid "$@" >/dev/null 2>&1 </dev/null &\n')
    os.chmod(f"{shims}/systemd-run", 0o755)
    os.makedirs("/run/sshd", exist_ok=True)
    sh("ssh-keygen -A")
    sh(f"ip link add {BRIDGE} type bridge && ip link set {BRIDGE} up")
    boxes: list[Box] = []
    try:
        kali, target = Box("drkali", KALI_IP), Box("drtarget", TARGET_IP)
        boxes = [kali, target]
        guest = Guest(target, shims)
        target.run_text("/usr/sbin/sshd -p 22 -o PidFile=/run/netns/sshd.pid")
        lab = {"machine": "target", "port": 22, "neighbors": ["web", "mail", "printer"]}

        facts = practice_environment.build(guest, 1, resolve(lab, 1), target_ip=TARGET_IP, facts={})
        check("Novice: the answer is the normal port", facts == {"port": "22"})
        check("Novice: only port 22 is open", open_ports(kali.run_text(f"nmap -n -sT {TARGET_IP}")) == [22])

        plan = resolve(lab, 3)
        port = plan["moved_port"]
        facts = practice_environment.build(guest, 1, plan, target_ip=TARGET_IP, facts={})
        scan = kali.run_text(f"nmap -n -sT {TARGET_IP}")
        check("Competent: a plain scan finds only the moved port",
              open_ports(scan) == [port] and facts == {"port": str(port)}, scan)
        scan = kali.run_text(f"nmap -n -sV -p 22,{port} {TARGET_IP}")
        check("Competent: SSH answers on the moved port, 22 is closed",
              bool(re.search(rf"^{port}/tcp\s+open\s+ssh\s+OpenSSH", scan, re.M)) and "22/tcp" in scan
              and bool(re.search(r"^22/tcp\s+closed", scan, re.M)), scan)

        plan = resolve(lab, 5)
        port = plan["moved_port"]
        practice_environment.build(guest, 1, plan, target_ip=TARGET_IP, facts={})
        scan = kali.run_text(f"nmap -n -sT {TARGET_IP}")
        check("Expert: only the moved port, everything else is filtered",
              open_ports(scan) == [port] and "999 filtered" in scan, scan)
        ping = kali.run_text(f"ping -c1 -W2 {TARGET_IP}")
        check("Expert: ping still answers with ttl=64", "ttl=64" in ping, ping)
        everyone = [TARGET_IP, *(n["ip"] for n in plan["neighbors"])]
        sweep = kali.run_text(f"nmap -n -sn {' '.join(everyone)}")
        macs = re.findall(r"MAC Address: (\S+)", sweep)
        check("Expert: every machine shows up with its own MAC", len(set(macs)) == 4, sweep)
        check("Expert: neighbor MACs look like Proxmox VMs", sum(m.startswith("BC:24:11") for m in macs) == 3, sweep)
        for neighbor, want in zip(plan["neighbors"], (80, 25, 631)):
            scan = kali.run_text(f"nmap -n -sV -p 21,22,25,80,631,{port} {neighbor['ip']}")
            check(f"Expert: the {neighbor['kind']} neighbor answers on {want} only", open_ports(scan) == [want], scan)
            print("     " + "; ".join(line for line in scan.splitlines() if " open " in line))

        try:
            practice_environment.build(guest, 1, {**plan, "port": 2323, "neighbors": []}, target_ip=TARGET_IP, facts={})
            check("A service that never starts stops the lab", False)
        except (RuntimeError, subprocess.TimeoutExpired) as e:
            check("A service that never starts stops the lab", "listens on TCP port 2323" in str(e), str(e))
    finally:
        for box in boxes:
            box.process.kill()
            box.process.wait()
        sh(f"ip link del {BRIDGE}")
        shutil.rmtree(shims, ignore_errors=True)
    print("ALL OK" if not failures else f"{failures} FAILED")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
