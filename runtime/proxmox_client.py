from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional
from urllib.parse import quote
import time

import requests
from sqlalchemy import text

from app.db import SessionLocal
from app.core.security import fernet_decrypt
from app.services.guest_marks import is_protected
from runtime.proxmox_tls import PinnedAdapter, normalize_fingerprint

import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


@dataclass(frozen=True)
class ProxmoxAuth:
    base_api_url: str
    pve_auth_cookie: str          # "" when logged in with an API token
    csrf_token: str               # "" when logged in with an API token
    api_token: str = ""           # "USER@REALM!TOKENID=SECRET" when logged in with an API token


def is_api_token_id(username: str) -> bool:
    """An API token id looks like forgerange@pve!practice (user@realm!name).
    A node stored with one uses token login: its "password" is the token's secret."""
    return "!" in (username or "")


# Characters that come along when a token secret is copied out of a terminal
# table (pveum prints one with box-drawing borders): spaces, tabs, | and the
# box-drawing block U+2500-U+257F. A real secret is a UUID and has none.
_COPY_JUNK = " \t\r\n|" + "".join(chr(c) for c in range(0x2500, 0x2580))


def clean_token_secret(secret: str) -> str:
    """The token secret without the border characters a copy picks up."""
    return (secret or "").strip(_COPY_JUNK)


class ProxmoxAPIError(RuntimeError):
    pass


class ProxmoxDecryptFailed(ProxmoxAPIError):
    """The stored password could not be decrypted (wrong or missing key)."""


class ProxmoxUnreachable(ProxmoxAPIError):
    """No usable connection: refused, timed out, or the TLS handshake failed."""


class ProxmoxAuthFailed(ProxmoxAPIError):
    """Proxmox was reached but refused the stored credentials."""


class ProxmoxTLSMismatch(ProxmoxAPIError):
    """The node presented a certificate other than the pinned one."""


class ProtectedGuestError(ProxmoxAPIError):
    """A stop/destroy was refused because the guest is marked platform or
    development (proxmox_guest_marks), or because that could not be checked."""


class ProxmoxClient:
    """
    Requests-based Proxmox client.

    Responsibilities:
    - Load node record from DB
    - Decrypt stored password
    - Obtain Proxmox auth ticket + CSRF token
    - Perform minimal VM lifecycle + config operations via REST
    - Wait for asynchronous Proxmox tasks when requested

    This does NOT:
    - Apply tc mirroring
    - Configure guest OS internals directly
    - Interpret learning/evidence
    """

    def __init__(
        self,
        node_id: str,
        *,
        verify_tls: bool = False,
        timeout_s: int = 10,
    ):
        self.node_id = node_id
        self.verify_tls = verify_tls
        self.timeout_s = timeout_s

        self.node_record = self._load_node()
        self.password = self._decrypt_password(self.node_record["password_encrypted"])
        self.tls_fingerprint = self.node_record.get("tls_fingerprint")
        self.session = requests.Session()
        self._mount_tls()
        self.auth = self._login()

    # ------------------------------------------------------------------
    # DB + Secrets
    # ------------------------------------------------------------------

    def _load_node(self) -> dict:
        # SELECT * so a database that has not had migration 011 yet still works
        # (the node is then simply unpinned, as before).
        query = text("SELECT * FROM forgerange.proxmox_nodes WHERE id = :node_id")

        with SessionLocal() as db:
            result = db.execute(query, {"node_id": self.node_id})
            row = result.mappings().first()

        if not row:
            raise ValueError(f"Proxmox node {self.node_id} not found")

        return dict(row)

    def _decrypt_password(self, encrypted_password: str) -> str:
        try:
            return fernet_decrypt(encrypted_password)
        except Exception as e:
            raise ProxmoxDecryptFailed(f"Failed to decrypt Proxmox password: {e}") from e

    # ------------------------------------------------------------------
    # HTTP helpers
    # ------------------------------------------------------------------

    def _base_api_url(self) -> str:
        return str(self.node_record["api_url"]).rstrip("/")

    @property
    def ssh_host(self) -> str:
        """
        The SSH-reachable address for this node (for TrafficMirrorManager),
        as opposed to the Proxmox API's cluster node name used in API paths.
        """
        return str(self.node_record["ip_address"])

    def _mount_tls(self) -> None:
        """Pin the node's certificate if one is stored; otherwise unverified."""
        if self.tls_fingerprint:
            self.session.mount(
                "https://", PinnedAdapter(normalize_fingerprint(self.tls_fingerprint))
            )

    def _send(self, method: str, url: str, **kwargs):
        """The one place requests go out: TLS, timeout and error mapping."""
        kwargs.setdefault("verify", self.verify_tls)
        kwargs.setdefault("timeout", self.timeout_s)
        try:
            return self.session.request(method, url, **kwargs)
        except requests.exceptions.SSLError as e:
            if self.tls_fingerprint:
                raise ProxmoxTLSMismatch(
                    "The node's certificate does not match the pinned fingerprint"
                ) from e
            raise ProxmoxUnreachable(f"TLS error talking to Proxmox: {e}") from e
        except requests.exceptions.RequestException as e:
            raise ProxmoxUnreachable(f"Could not reach Proxmox: {e}") from e

    def _login(self) -> ProxmoxAuth:
        """
        POST /access/ticket to obtain PVEAuthCookie + CSRFPreventionToken.

        A node stored with an API token id (user@realm!name) instead logs in
        with the token: every request carries "Authorization: PVEAPIToken=...",
        and no ticket or CSRF token is needed. The practice servers use this
        (range assets/white/practice-proxmox/setup.sh makes the token).
        """
        base = self._base_api_url()
        if is_api_token_id(self.node_record["username"]):
            token = f"{self.node_record['username']}={clean_token_secret(self.password)}"
            self.session.headers["Authorization"] = f"PVEAPIToken={token}"
            # One cheap call, so a bad token fails here like a bad password does.
            resp = self._send("GET", f"{base}/version", headers={"Accept": "application/json"})
            if resp.status_code in (401, 403):
                raise ProxmoxAuthFailed("Proxmox refused the stored API token")
            if resp.status_code != 200:
                raise ProxmoxAPIError(f"Proxmox token check failed: HTTP {resp.status_code} - {resp.text}")
            return ProxmoxAuth(base_api_url=base, pve_auth_cookie="", csrf_token="", api_token=token)

        url = f"{base}/access/ticket"

        payload = {
            "username": self.node_record["username"],
            "password": self.password,
        }

        resp = self._send("POST", url, data=payload)

        if resp.status_code in (401, 403):
            raise ProxmoxAuthFailed("Proxmox refused the stored credentials")
        if resp.status_code != 200:
            raise ProxmoxAPIError(
                f"Proxmox login failed: HTTP {resp.status_code} - {resp.text}"
            )

        data = resp.json().get("data") or {}
        ticket = data.get("ticket")
        csrf = data.get("CSRFPreventionToken")

        if not ticket or not csrf:
            raise ProxmoxAPIError(
                f"Proxmox login response missing ticket/csrf: {resp.text}"
            )

        self.session.cookies.set("PVEAuthCookie", ticket)

        return ProxmoxAuth(
            base_api_url=base,
            pve_auth_cookie=ticket,
            csrf_token=csrf,
        )

    def _headers(self, *, include_csrf: bool) -> dict[str, str]:
        headers: dict[str, str] = {"Accept": "application/json"}
        if include_csrf and self.auth.csrf_token:
            headers["CSRFPreventionToken"] = self.auth.csrf_token
        return headers

    def websocket_auth_headers(self) -> dict[str, str]:
        """What the console relay sends when it opens Proxmox's vncwebsocket."""
        if self.auth.api_token:
            return {"Authorization": f"PVEAPIToken={self.auth.api_token}"}
        return {"Cookie": f"PVEAuthCookie={self.auth.pve_auth_cookie}"}

    def _node(self, node_hostname: Optional[str]) -> str:
        return node_hostname or self.discover_node_hostname()

    def _get(self, path: str) -> Any:
        url = f"{self.auth.base_api_url}/{path.lstrip('/')}"
        resp = self._send(
            "GET", url, headers=self._headers(include_csrf=False)
        )
        if resp.status_code != 200:
            raise ProxmoxAPIError(
                f"GET {path} failed: HTTP {resp.status_code} - {resp.text}"
            )
        return resp.json().get("data")

    def _post(self, path: str, data: Optional[dict[str, Any]] = None) -> Any:
        url = f"{self.auth.base_api_url}/{path.lstrip('/')}"
        resp = self._send(
            "POST", url, data=data or {}, headers=self._headers(include_csrf=True)
        )
        if resp.status_code not in (200, 201):
            raise ProxmoxAPIError(
                f"POST {path} failed: HTTP {resp.status_code} - {resp.text}"
            )
        return resp.json().get("data")

    # ------------------------------------------------------------------
    # Plain API calls (template copy: app/services/practice/template_sync.py)
    # ------------------------------------------------------------------

    def api_get(self, path: str, /, **params) -> Any:
        url = f"{self.auth.base_api_url}/{path.lstrip('/')}"
        resp = self._send("GET", url, params=params or None, headers=self._headers(include_csrf=False))
        if resp.status_code != 200:
            raise ProxmoxAPIError(f"GET {path} failed: HTTP {resp.status_code} - {resp.text}")
        return resp.json().get("data")

    def api_post(self, path: str, data: Optional[dict[str, Any]] = None) -> Any:
        return self._post(path, data)

    def api_delete(self, path: str, **params) -> Any:
        # Options go in the query string (Proxmox 9 refuses a DELETE with a body).
        url = f"{self.auth.base_api_url}/{path.lstrip('/')}"
        resp = self._send("DELETE", url, params=params or None, headers=self._headers(include_csrf=True))
        if resp.status_code not in (200, 201):
            raise ProxmoxAPIError(f"DELETE {path} failed: HTTP {resp.status_code} - {resp.text}")
        return (resp.json() or {}).get("data")

    # ------------------------------------------------------------------
    # Discovery / inventory
    # ------------------------------------------------------------------

    def list_nodes(self) -> list[dict[str, Any]]:
        """
        Returns list of Proxmox nodes, each with field 'node' (hostname).
        """
        return list(self._get("nodes") or [])

    def discover_node_hostname(self) -> str:
        """
        Resolve the actual Proxmox node hostname used in API paths.
        """
        nodes = self.list_nodes()
        if not nodes:
            raise ProxmoxAPIError("No nodes returned from Proxmox /nodes")

        label = str(self.node_record.get("name") or "").lower()

        for n in nodes:
            node_host = str(n.get("node", "")).lower()
            if label and label == node_host:
                return str(n["node"])

        return str(nodes[0]["node"])

    def next_vmid(self) -> int:
        """
        GET /cluster/nextid
        """
        return int(self._get("cluster/nextid"))

    def list_guests(self) -> list[dict[str, Any]]:
        """
        GET /cluster/resources?type=vm

        Every VM and container the cluster (or standalone node) knows about,
        templates included, with live status. Read-only.
        """
        return list(self._get("cluster/resources?type=vm") or [])

    def list_vms(self, *, node_hostname: Optional[str] = None) -> list[dict[str, Any]]:
        """
        GET /nodes/{node}/qemu
        """
        node = self._node(node_hostname)
        return list(self._get(f"nodes/{node}/qemu") or [])

    def find_vm_by_name(
        self,
        name: str,
        *,
        node_hostname: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        Return VM dict matching name.
        """
        node = self._node(node_hostname)
        vms = self.list_vms(node_hostname=node)

        for vm in vms:
            if vm.get("name") == name:
                return vm

        raise ProxmoxAPIError(f"VM named '{name}' not found on node {node}")

    def get_vm_config(
        self,
        vmid: int,
        *,
        node_hostname: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        GET /nodes/{node}/qemu/{vmid}/config
        """
        node = self._node(node_hostname)
        return dict(self._get(f"nodes/{node}/qemu/{vmid}/config") or {})

    def node_status(self, *, node_hostname: Optional[str] = None) -> dict[str, Any]:
        """GET /nodes/{node}/status: CPU, memory, load, versions. Read-only."""
        node = self._node(node_hostname)
        return dict(self._get(f"nodes/{node}/status") or {})

    def list_node_networks(
        self, *, node_hostname: Optional[str] = None
    ) -> list[dict[str, Any]]:
        """GET /nodes/{node}/network: the host's interfaces and bridges. Read-only."""
        node = self._node(node_hostname)
        return list(self._get(f"nodes/{node}/network") or [])

    def guest_config(
        self, vmid: int, guest_type: str, *, node_hostname: Optional[str] = None
    ) -> dict[str, Any]:
        """GET /nodes/{node}/{qemu|lxc}/{vmid}/config. Read-only."""
        if guest_type not in ("qemu", "lxc"):
            raise ProxmoxAPIError(f"Unknown guest type {guest_type!r}")
        node = self._node(node_hostname)
        return dict(self._get(f"nodes/{node}/{guest_type}/{int(vmid)}/config") or {})

    def list_node_storage(
        self,
        *,
        node_hostname: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """
        GET /nodes/{node}/storage
        """
        node = self._node(node_hostname)
        return list(self._get(f"nodes/{node}/storage") or [])

    # ------------------------------------------------------------------
    # Guest agent helpers
    # ------------------------------------------------------------------

    def get_guest_network_interfaces(
    self,
    vmid: int,
    *,
    node_hostname: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """
        GET /nodes/{node}/qemu/{vmid}/agent/network-get-interfaces
        Requires qemu-guest-agent in the guest.
        """
        node = self._node(node_hostname)
        data = self._get(f"nodes/{node}/qemu/{vmid}/agent/network-get-interfaces")

        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]

        if isinstance(data, dict):
            if isinstance(data.get("data"), list):
                return [item for item in data["data"] if isinstance(item, dict)]
            if isinstance(data.get("result"), list):
                return [item for item in data["result"] if isinstance(item, dict)]
            return []

        return []

    def wait_for_guest_agent(
        self,
        vmid: int,
        *,
        node_hostname: Optional[str] = None,
        poll_interval_s: float = 2.0,
        timeout_s: int = 60,
    ) -> list[dict[str, Any]]:
        """
        Wait until qemu-guest-agent is reachable at all (unlike
        wait_for_guest_ipv4_address, this does not require an IP to already
        be assigned — used before we set the IP ourselves via guest_exec).
        """
        deadline = time.monotonic() + timeout_s
        last_error: Exception | None = None

        while time.monotonic() < deadline:
            try:
                return self.get_guest_network_interfaces(
                    vmid, node_hostname=node_hostname
                )
            except Exception as exc:
                last_error = exc

            time.sleep(poll_interval_s)

        raise ProxmoxAPIError(
            f"Timed out waiting for guest agent on VM {vmid}. Last error: {last_error}"
        )

    def get_guest_ipv4_address(
        self,
        vmid: int,
        *,
        node_hostname: Optional[str] = None,
        preferred_interface_names: tuple[str, ...] = ("ens18", "eth0"),
    ) -> str | None:
        """
        Return the first non-loopback IPv4 on a preferred management interface.
        """
        interfaces = self.get_guest_network_interfaces(vmid, node_hostname=node_hostname)

        for preferred_name in preferred_interface_names:
            for iface in interfaces:
                if not isinstance(iface, dict):
                    continue
                if iface.get("name") != preferred_name:
                    continue

                for addr in (iface.get("ip-addresses") or []):
                    if not isinstance(addr, dict):
                        continue
                    if addr.get("ip-address-type") != "ipv4":
                        continue
                    ip = addr.get("ip-address")
                    if ip and not str(ip).startswith("127."):
                        return str(ip)

        for iface in interfaces:
            if not isinstance(iface, dict):
                continue

            for addr in (iface.get("ip-addresses") or []):
                if not isinstance(addr, dict):
                    continue
                if addr.get("ip-address-type") != "ipv4":
                    continue
                ip = addr.get("ip-address")
                if ip and not str(ip).startswith("127."):
                    return str(ip)

        return None

    def guest_exec(
        self,
        vmid: int,
        command: list[str],
        *,
        node_hostname: Optional[str] = None,
    ) -> int:
        """
        POST /nodes/{node}/qemu/{vmid}/agent/exec

        Runs directly, not in a shell — pass ["/bin/bash", "-c", "..."] for
        redirection/chaining, per the PVE 8+ agent/exec contract. Returns pid.
        """
        node = self._node(node_hostname)
        data = self._post(
            f"nodes/{node}/qemu/{vmid}/agent/exec",
            data={"command": command},
        )
        return int((data or {}).get("pid"))

    def guest_exec_status(
        self,
        vmid: int,
        pid: int,
        *,
        node_hostname: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        GET /nodes/{node}/qemu/{vmid}/agent/exec-status
        """
        node = self._node(node_hostname)
        return dict(
            self._get(f"nodes/{node}/qemu/{vmid}/agent/exec-status?pid={pid}") or {}
        )

    def wait_for_guest_exec(
        self,
        vmid: int,
        pid: int,
        *,
        node_hostname: Optional[str] = None,
        poll_interval_s: float = 0.5,
        timeout_s: int = 30,
    ) -> dict[str, Any]:
        node = self._node(node_hostname)
        deadline = time.monotonic() + timeout_s

        while time.monotonic() < deadline:
            status = self.guest_exec_status(vmid, pid, node_hostname=node)
            if status.get("exited"):
                exitcode = status.get("exitcode")
                if exitcode not in (0, None):
                    raise ProxmoxAPIError(
                        f"Guest exec pid={pid} on VM {vmid} exited with "
                        f"exitcode={exitcode}: {status}"
                    )
                return status

            time.sleep(poll_interval_s)

        raise ProxmoxAPIError(
            f"Timed out waiting for guest exec pid={pid} on VM {vmid}"
        )

    def guest_file_write(
        self,
        vmid: int,
        path: str,
        content: str,
        *,
        node_hostname: Optional[str] = None,
    ) -> None:
        """
        POST /nodes/{node}/qemu/{vmid}/agent/file-write

        The agent caps writes at about 60 KB. Raise rather than let a large
        write fail (or truncate) inside the guest. Verified to round-trip with
        guest_file_read on a real clone (2026-11-24).
        """
        if len(content.encode("utf-8")) > 60_000:
            raise ProxmoxAPIError(
                f"Refusing to write {path} on VM {vmid}: over the agent's ~60 KB write limit"
            )
        node = self._node(node_hostname)
        self._post(
            f"nodes/{node}/qemu/{int(vmid)}/agent/file-write",
            data={"file": path, "content": content},
        )

    def guest_file_read(
        self,
        vmid: int,
        path: str,
        *,
        node_hostname: Optional[str] = None,
    ) -> str:
        """
        GET /nodes/{node}/qemu/{vmid}/agent/file-read

        The agent caps file-read at 16 MiB and truncates past that. Raise
        rather than silently return a partial file — a truncated conn.log is
        worse than no conn.log, since a translator would parse it as
        complete.
        """
        node = self._node(node_hostname)
        data = self._get(
            f"nodes/{node}/qemu/{vmid}/agent/file-read?file={quote(path, safe='')}"
        )

        if not isinstance(data, dict):
            raise ProxmoxAPIError(
                f"Unexpected agent file-read response for {path} on VM {vmid}: {data}"
            )

        if data.get("truncated"):
            raise ProxmoxAPIError(
                f"Guest file {path} on VM {vmid} exceeds the agent's 16 MiB "
                "file-read cap and was truncated"
            )

        return str(data.get("content", ""))

    def get_console_ticket(
        self,
        vmid: int,
        *,
        node_hostname: Optional[str] = None,
        generate_password: bool = False,
    ) -> dict[str, Any]:
        """
        POST /nodes/{node}/qemu/{vmid}/vncproxy (websocket=1)

        The console asks the browser for a VNC password once the socket is
        open. With generate_password, Proxmox makes a one-time random one
        ("password" in the answer) so the browser never sees the ticket.
        Older Proxmox without that option: the ticket itself is the password.

        Mints a short-lived, single-use ticket for the noVNC websocket
        console. Returns {"ticket", "port", "upid", "user", ...}. Callers
        should mint a fresh ticket per connection rather than caching one —
        PVE vnc tickets are meant for one websocket handshake, not reuse.
        """
        node = self._node(node_hostname)
        path = f"nodes/{node}/qemu/{vmid}/vncproxy"
        if generate_password:
            try:
                data = self._post(path, data={"websocket": 1, "generate-password": 1})
            except ProxmoxAPIError as exc:
                if "generate-password" not in str(exc):
                    raise
                data = self._post(path, data={"websocket": 1})
        else:
            data = self._post(path, data={"websocket": 1})

        if not isinstance(data, dict) or not data.get("ticket"):
            raise ProxmoxAPIError(
                f"Unexpected vncproxy response for VM {vmid}: {data}"
            )

        return data

    # ------------------------------------------------------------------
    # Task handling
    # ------------------------------------------------------------------

    def get_task_status(
        self,
        upid: str,
        *,
        node_hostname: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        GET /nodes/{node}/tasks/{upid}/status
        """
        node = self._node(node_hostname)
        return dict(self._get(f"nodes/{node}/tasks/{upid}/status") or {})

    def wait_for_task(
        self,
        upid: str,
        *,
        node_hostname: Optional[str] = None,
        poll_interval_s: float = 1.0,
        timeout_s: int = 300,
    ) -> None:
        """
        Poll a Proxmox task until completion.
        """
        node = self._node(node_hostname)
        deadline = time.monotonic() + timeout_s

        while time.monotonic() < deadline:
            status = self.get_task_status(upid, node_hostname=node)
            if status.get("status") == "stopped":
                exitstatus = status.get("exitstatus")
                if exitstatus != "OK":
                    raise ProxmoxAPIError(
                        f"Task {upid} failed on node {node}: exitstatus={exitstatus}"
                    )
                return

            time.sleep(poll_interval_s)

        raise ProxmoxAPIError(f"Timed out waiting for task {upid} on node {node}")

    # ------------------------------------------------------------------
    # VM lifecycle
    # ------------------------------------------------------------------

    def clone_vm(
        self,
        template_vmid: int,
        new_name: str,
        *,
        node_hostname: Optional[str] = None,
        full: bool = True,
        newid: Optional[int] = None,
        pool: Optional[str] = None,
        wait: bool = True,
        timeout_s: int = 300,
    ) -> int:
        """
        POST /nodes/{node}/qemu/{template_vmid}/clone
        """
        node = self._node(node_hostname)
        new_vmid = int(newid) if newid is not None else self.next_vmid()

        payload = {
            "newid": new_vmid,
            "name": new_name,
            "full": 1 if full else 0,
        }
        if pool:
            # A token limited to a pool may only make VMs inside that pool.
            payload["pool"] = pool

        upid = self._post(f"nodes/{node}/qemu/{template_vmid}/clone", data=payload)

        if wait and upid:
            self.wait_for_task(
                str(upid),
                node_hostname=node,
                timeout_s=timeout_s,
            )

        return new_vmid

    def _guest_purpose(self, vmid: int) -> Optional[str]:
        with SessionLocal() as db:
            return db.execute(
                text(
                    "SELECT purpose FROM forgerange.proxmox_guest_marks"
                    " WHERE node_id = :n AND vmid = :v"
                ),
                {"n": self.node_id, "v": vmid},
            ).scalar()

    def _refuse_if_protected(self, vmid: int, action: str) -> None:
        """Fail closed: if the mark cannot be read, do not act."""
        try:
            purpose = self._guest_purpose(vmid)
        except Exception as e:
            raise ProtectedGuestError(
                f"Refusing to {action} guest {vmid}: could not check whether it "
                f"is protected ({e})"
            ) from e
        if is_protected(purpose):
            raise ProtectedGuestError(
                f"Refusing to {action} guest {vmid}: it is marked '{purpose}'"
            )

    def start_vm(
        self,
        vmid: int,
        *,
        node_hostname: Optional[str] = None,
        wait: bool = False,
        timeout_s: int = 120,
    ) -> None:
        """
        POST /nodes/{node}/qemu/{vmid}/status/start
        """
        node = self._node(node_hostname)
        upid = self._post(f"nodes/{node}/qemu/{vmid}/status/start")

        if wait and upid:
            self.wait_for_task(
                str(upid),
                node_hostname=node,
                timeout_s=timeout_s,
            )

    def stop_vm(
        self,
        vmid: int,
        *,
        node_hostname: Optional[str] = None,
        wait: bool = False,
        timeout_s: int = 120,
    ) -> None:
        """
        POST /nodes/{node}/qemu/{vmid}/status/stop
        """
        self._refuse_if_protected(vmid, "stop")
        node = self._node(node_hostname)
        upid = self._post(f"nodes/{node}/qemu/{vmid}/status/stop")

        if wait and upid:
            self.wait_for_task(
                str(upid),
                node_hostname=node,
                timeout_s=timeout_s,
            )

    def destroy_vm(
        self,
        vmid: int,
        *,
        node_hostname: Optional[str] = None,
        purge: bool = True,
        destroy_unreferenced_disks: bool = True,
        wait: bool = True,
        timeout_s: int = 180,
    ) -> None:
        """
        DELETE /nodes/{node}/qemu/{vmid}
        """
        self._refuse_if_protected(vmid, "destroy")
        node = self._node(node_hostname)
        url = f"{self.auth.base_api_url}/nodes/{node}/qemu/{vmid}"

        params = {
            "purge": 1 if purge else 0,
            "destroy-unreferenced-disks": 1 if destroy_unreferenced_disks else 0,
        }

        # Options go in the query string: Proxmox 9 answers a DELETE that carries
        # a form body with 501 "Unexpected content for method 'DELETE'".
        resp = self._send(
            "DELETE", url, params=params, headers=self._headers(include_csrf=True)
        )

        if resp.status_code not in (200, 201):
            raise ProxmoxAPIError(
                f"DELETE nodes/{node}/qemu/{vmid} failed: HTTP {resp.status_code} - {resp.text}"
            )

        upid = (resp.json() or {}).get("data")

        if wait and upid:
            self.wait_for_task(
                str(upid),
                node_hostname=node,
                timeout_s=timeout_s,
            )

    # ------------------------------------------------------------------
    # VM config updates
    # ------------------------------------------------------------------

    def update_vm_config(
        self,
        vmid: int,
        *,
        node_hostname: Optional[str] = None,
        wait_after_s: float = 0.0,
        **kwargs: Any,
    ) -> None:
        """
        POST /nodes/{node}/qemu/{vmid}/config
        """
        node = self._node(node_hostname)
        payload = {k: v for k, v in kwargs.items() if v is not None}

        if not payload:
            return

        upid = self._post(f"nodes/{node}/qemu/{vmid}/config", data=payload)

        # POST config is Proxmox's asynchronous form: it answers with a task
        # and makes the change in the background, holding the VM's lock. Wait
        # for it, or the next change or the start can find the VM locked, or
        # boot it before cloud-init has its address.
        if isinstance(upid, str) and upid.startswith("UPID:"):
            self.wait_for_task(upid, node_hostname=node, timeout_s=120)

        if wait_after_s > 0:
            time.sleep(wait_after_s)

    def set_vm_net_bridge(
        self,
        vmid: int,
        *,
        bridge_name: str,
        nic: str = "net0",
        model: str = "virtio",
        extras: Optional[str] = None,
        node_hostname: Optional[str] = None,
        wait_after_s: float = 0.5,
    ) -> None:
        """
        Set a VM NIC to a given bridge.
        """
        value = f"{model},bridge={bridge_name}"
        if extras:
            value = f"{value},{extras}"

        self.update_vm_config(
            vmid,
            node_hostname=node_hostname,
            wait_after_s=wait_after_s,
            **{nic: value},
        )
    def wait_for_guest_ipv4_address(
        self,
        vmid: int,
        *,
        node_hostname: Optional[str] = None,
        preferred_interface_names: tuple[str, ...] = ("ens18", "eth0"),
        poll_interval_s: float = 5.0,
        timeout_s: int = 240,
    ) -> str:
        """
        Wait until qemu-guest-agent reports a usable IPv4 address.
        """
        deadline = time.monotonic() + timeout_s
        last_error: Exception | None = None

        while time.monotonic() < deadline:
            try:
                ip_addr = self.get_guest_ipv4_address(
                    vmid,
                    node_hostname=node_hostname,
                    preferred_interface_names=preferred_interface_names,
                )
                if ip_addr:
                    return ip_addr
            except Exception as exc:
                last_error = exc

            time.sleep(poll_interval_s)

        if last_error:
            raise ProxmoxAPIError(
                f"Timed out waiting for guest IPv4 on VM {vmid}. "
                f"Last error: {last_error}"
            )

        raise ProxmoxAPIError(
            f"Timed out waiting for guest IPv4 on VM {vmid}"
        )

    def set_vm_cloudinit_ipconfig(
        self,
        vmid: int,
        *,
        ip_address: str,
        prefix: int,
        gateway: Optional[str] = None,
        slot: str = "ipconfig0",
        node_hostname: Optional[str] = None,
        wait_after_s: float = 0.5,
        nameserver: Optional[str] = None,
        searchdomain: Optional[str] = None,
    ) -> None:
        """
        Set Proxmox cloud-init IP config.

        Without a nameserver, Proxmox gives the VM the host's own DNS servers.
        """
        value = f"ip={ip_address}/{prefix}"
        if gateway:
            value = f"{value},gw={gateway}"

        settings = {slot: value}
        if nameserver:
            settings["nameserver"] = nameserver
        if searchdomain:
            settings["searchdomain"] = searchdomain
        self.update_vm_config(
            vmid,
            node_hostname=node_hostname,
            wait_after_s=wait_after_s,
            **settings,
        )

    def set_vm_cloudinit_dhcp(
        self,
        vmid: int,
        *,
        slot: str = "ipconfig0",
        node_hostname: Optional[str] = None,
        wait_after_s: float = 0.5,
    ) -> None:
        """
        Set cloud-init NIC config to DHCP.
        """
        self.update_vm_config(
            vmid,
            node_hostname=node_hostname,
            wait_after_s=wait_after_s,
            **{slot: "ip=dhcp"},
        )

    def set_vm_name(
        self,
        vmid: int,
        *,
        name: str,
        node_hostname: Optional[str] = None,
        wait_after_s: float = 0.25,
    ) -> None:
        self.update_vm_config(
            vmid,
            node_hostname=node_hostname,
            wait_after_s=wait_after_s,
            name=name,
        )

    def set_vm_protection(
        self,
        vmid: int,
        *,
        protected: bool,
        node_hostname: Optional[str] = None,
        wait_after_s: float = 0.0,
    ) -> None:
        """
        Clones inherit the `protection` flag from their template. Templates
        are deliberately protected; ephemeral session clones must not be, or
        destroy_vm can never remove them.
        """
        self.update_vm_config(
            vmid,
            node_hostname=node_hostname,
            wait_after_s=wait_after_s,
            protection=1 if protected else 0,
        )