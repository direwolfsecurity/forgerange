# app/orchestrator/proxmox_provider.py

from __future__ import annotations

from typing import Any, Dict, Optional
import requests
from requests import Session

from app.core.security import fernet_decrypt
from app.models.target_instance import TargetInstance
from app.models.target_template import TargetTemplate
from app.models.proxmox_node import ProxmoxNode


class ProxmoxProvisionError(Exception):
    pass


class ProxmoxProvider:
    """
    Basic Proxmox VM/CT provisioner.

    Uses username + decrypted password for now.
    Later we can swap this to API token (token_id + secret) with minimal changes.
    """

    def __init__(self, node: ProxmoxNode):
        self.node = node
        self.base_url = node.api_url.rstrip("/")
        self._session: Optional[Session] = None
        self._csrf_token: Optional[str] = None

    # --------------------------------------------------
    # Auth helpers
    # --------------------------------------------------
    def _login_with_password(self) -> None:
        """
        Authenticate using username + encrypted password from ProxmoxNode.
        Stores ticket + CSRF token in a persistent Session.
        """
        password = fernet_decrypt(self.node.password_encrypted)
        username = self.node.username

        url = f"{self.base_url}/access/ticket"
        data = {
            "username": username,
            "password": password,
        }

        s = requests.Session()
        resp = s.post(url, data=data, timeout=10)
        if not resp.ok:
            raise ProxmoxProvisionError(
                f"Failed to authenticate to Proxmox node {self.node.name}: "
                f"{resp.status_code} {resp.text}"
            )

        payload = resp.json().get("data", {})
        ticket = payload.get("ticket")
        csrf_token = payload.get("CSRFPreventionToken")
        if not ticket or not csrf_token:
            raise ProxmoxProvisionError("Missing ticket or CSRFPreventionToken in response")

        s.cookies.set("PVEAuthCookie", ticket)
        self._session = s
        self._csrf_token = csrf_token

    def _ensure_session(self) -> Session:
        if self._session is None:
            self._login_with_password()
        return self._session

    # --------------------------------------------------
    # Core Proxmox actions
    # --------------------------------------------------
    def _api_post(self, path: str, data: Dict[str, Any]) -> Dict[str, Any]:
        s = self._ensure_session()
        url = f"{self.base_url}{path}"
        headers = {"CSRFPreventionToken": self._csrf_token or ""}
        resp = s.post(url, data=data, headers=headers, timeout=20)
        if not resp.ok:
            raise ProxmoxProvisionError(f"POST {path} failed: {resp.status_code} {resp.text}")
        return resp.json()

    def _api_get(self, path: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        s = self._ensure_session()
        url = f"{self.base_url}{path}"
        resp = s.get(url, params=params or {}, timeout=20)
        if not resp.ok:
            raise ProxmoxProvisionError(f"GET {path} failed: {resp.status_code} {resp.text}")
        return resp.json()

    # --------------------------------------------------
    # High-level provisioning flow
    # --------------------------------------------------
    def provision_vm_from_template(
        self,
        instance: TargetInstance,
        template: TargetTemplate,
    ) -> Dict[str, Any]:
        """
        Clone a VM template, configure it, start it, and attempt to fetch IP.

        Expects template.default_settings (and/or instance.metadata_json) to contain:
          - node_name: Proxmox node name (e.g., "pve")
          - vm_template: VMID or name of template to clone
          - vm_storage: storage target (e.g., "local-lvm")
          - vm_pool: optional pool name
          - vm_cores: optional int
          - vm_memory: optional MB
        """
        settings = dict(template.default_settings or {})
        settings.update(instance.metadata_json or {})

        node_name = settings.get("node_name")
        vm_template = settings.get("vm_template")
        vm_storage = settings.get("vm_storage", "local-lvm")
        vm_pool = settings.get("vm_pool")
        vm_cores = settings.get("vm_cores", 2)
        vm_memory = settings.get("vm_memory", 4096)

        if not node_name or not vm_template:
            raise ProxmoxProvisionError(
                "node_name and vm_template must be set in TargetTemplate.default_settings or metadata_json"
            )

        # Step 1: get a new VMID
        vmid_resp = self._api_get(f"/cluster/nextid")
        new_vmid = vmid_resp.get("data")
        if not new_vmid:
            raise ProxmoxProvisionError("Unable to fetch next VMID from Proxmox")

        # Step 2: clone template
        clone_data = {
            "newid": new_vmid,
            "full": 1,
            "storage": vm_storage,
        }
        if vm_pool:
            clone_data["pool"] = vm_pool

        self._api_post(f"/nodes/{node_name}/qemu/{vm_template}/clone", clone_data)

        # Step 3: configure CPU/memory (optional)
        if vm_cores:
            self._api_post(f"/nodes/{node_name}/qemu/{new_vmid}/config", {"cores": vm_cores})
        if vm_memory:
            self._api_post(f"/nodes/{node_name}/qemu/{new_vmid}/config", {"memory": vm_memory})

        # Step 4: start VM
        self._api_post(f"/nodes/{node_name}/qemu/{new_vmid}/status/start", {})

        # Step 5: try guest-agent for IP (best-effort)
        ip_address = None
        try:
            ga_resp = self._api_get(
                f"/nodes/{node_name}/qemu/{new_vmid}/agent/network-get-interfaces"
            )
            # This is heuristic: pick the first non-loopback IPv4
            data = ga_resp.get("data", {})
            for iface in data.get("result", []):
                for addr in iface.get("ip-addresses", []):
                    if addr.get("ip-address-type") == "ipv4":
                        ip = addr.get("ip-address")
                        if ip and not ip.startswith("127."):
                            ip_address = ip
                            break
                if ip_address:
                    break
        except Exception:
            # Do not hard-fail on guest-agent
            ip_address = None

        infra_ref = f"proxmox:{node_name}:vmid={new_vmid}"
        metadata = {
            "proxmox_node": node_name,
            "proxmox_vmid": new_vmid,
            "provisioned_from_template": str(vm_template),
        }
        return {
            "ip_address": ip_address,
            "infra_ref": infra_ref,
            "metadata": metadata,
        }

    # --------------------------------------------------
    # Public entrypoint for ForgeRange
    # --------------------------------------------------
    def provision_instance(
        self,
        instance: TargetInstance,
        template: TargetTemplate,
    ) -> Dict[str, Any]:
        """
        Generic entrypoint; dispatch based on template.category.
        For now, we handle "vm" and "container" as QEMU.
        """
        category = template.category

        if category in ("vm", "container"):
            return self.provision_vm_from_template(instance, template)

        raise ProxmoxProvisionError(f"Unsupported Proxmox category: {category}")
