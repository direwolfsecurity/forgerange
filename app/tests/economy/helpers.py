import datetime
from uuid import uuid4

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from app.core.security import hash_password
from app.models import Organization, User
from app.models.enums import RoleType
from app.services import economy


def make_org(db):
    org = Organization(name=f"Org-{uuid4().hex[:8]}")
    db.add(org)
    db.flush()
    return org


def make_user(db, org, name=None, role=RoleType.player):
    user = User(username=name or f"u{uuid4().hex[:10]}", password_hash=hash_password("pw-not-used-12"),
                role=role, platform_roles=[role.value], org_id=org.id if org else None)
    db.add(user)
    db.flush()
    return user


def make_ca() -> str:
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Test classroom CA")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
        .serial_number(1).not_valid_before(now).not_valid_after(now + datetime.timedelta(days=2))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    return cert.public_bytes(serialization.Encoding.PEM).decode()


def connection(*names):
    return {
        "kind": "classcoin-economy", "version": 1, "ca": make_ca(),
        "resources": [
            {"name": n, "url": f"https://192.0.2.{i + 10}:8443", "public_url": f"https://{n}.lab:8443",
             "token": f"secret-token-{n}"} for i, n in enumerate(names)
        ],
    }


class FakeServers:
    """Stands in for economy.call: {resource name: {alias: address}}."""

    def __init__(self, *names):
        self.players = {n: {} for n in names}
        self.down: set[str] = set()
        self.calls: list[tuple] = []

    def __call__(self, resource, method, path, body=None):
        self.calls.append((resource.name, method, path))
        if resource.name in self.down:
            raise economy.EconomyError("it is not answering")
        mine = self.players[resource.name]
        if path == "/module/v1/info":
            return {"resource": resource.name.capitalize(), "unit": "kWh"}
        if path == "/module/v1/status":
            return {"healthy": True, "items": []}
        if path == "/module/v1/players" and method == "GET":
            return {"players": [{"alias": a, "address": w} for a, w in mine.items()]}
        if path == "/module/v1/players":
            skipped, sent, added = [], set(), []
            for item in body["players"]:
                if "." in item["alias"]:
                    skipped.append({"alias": item["alias"], "reason": "bad alias"})
                    continue
                sent.add(item["alias"])
                if item["alias"] not in mine:
                    added.append(item["alias"])
                mine[item["alias"]] = item["address"] or mine.get(item["alias"], "")
            return {"added": added, "changed": [], "skipped": skipped,
                    "not_in_list": [a for a in mine if a not in sent]}
        if path.endswith("/enter"):
            if path.split("/")[-2] not in mine:
                raise economy.EconomyError("no such player", 404)
            return {"path": "/enter/abc123"}
        if path == "/module/v1/rigs/join":
            return {"command": f"curl -fsS http://{resource.name}.lab:8080/join/x | sudo bash"}
        raise AssertionError(path)
