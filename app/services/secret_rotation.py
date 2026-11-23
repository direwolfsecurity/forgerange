# app/services/secret_rotation.py
#
# Re-encrypt the Proxmox passwords stored in proxmox_nodes.password_encrypted
# under the newest Fernet key. Used by scripts/rotate_fernet.py (an operator
# step, run with the owner database role) and tested directly.
#
# Safety, in order of importance:
#   - nothing is written unless EVERY row can be decrypted by some listed key;
#   - a row already on the newest key is not rewritten;
#   - each new token is checked to decrypt to the same password, with the
#     newest key alone, before it is written;
#   - the caller owns the transaction, so it can persist a backup of the old
#     tokens before committing;
#   - reports and errors carry node names, ids and key positions, never a
#     password or a token.

from dataclasses import dataclass, field
from uuid import UUID

from cryptography.fernet import InvalidToken
from sqlalchemy import text

from app.core.fernet_keys import fernets


class RotationAborted(RuntimeError):
    pass


@dataclass(frozen=True)
class RowResult:
    node_id: UUID
    name: str | None
    key_position: int | None  # 0 = newest key; None = no listed key decrypts it
    action: str  # current | rotate | undecryptable


@dataclass
class RotationReport:
    rows: list[RowResult]
    changed: dict[UUID, str] = field(default_factory=dict)  # node id -> OLD token

    @property
    def ok(self) -> bool:
        return all(r.action != "undecryptable" for r in self.rows)

    def summary(self) -> str:
        n = lambda a: sum(1 for r in self.rows if r.action == a)
        return (
            f"{len(self.rows)} node(s): {n('current')} on the newest key, "
            f"{n('rotate')} to rotate, {n('undecryptable')} undecryptable"
        )


def rotate_nodes(conn, keys: str, *, apply: bool, only: set[UUID] | None = None) -> RotationReport:
    """Inspect (apply=False) or re-encrypt (apply=True) the stored passwords.

    `keys` is the FORGERANGE_FERNET_KEY value, newest first. Does not commit.
    `only` restricts the rows considered (tests; the script never uses it).
    """
    ring = fernets(keys)
    rows = conn.execute(
        text("SELECT id, name, password_encrypted FROM forgerange.proxmox_nodes ORDER BY name, id")
    ).all()

    results: list[RowResult] = []
    plans: list[tuple[UUID, str, str]] = []  # (id, old token, new token)
    for r in rows:
        if only is not None and r.id not in only:
            continue
        token = r.password_encrypted.encode()
        position, plaintext = None, None
        for i, f in enumerate(ring):
            try:
                plaintext = f.decrypt(token)
                position = i
                break
            except InvalidToken:
                continue

        if position is None:
            results.append(RowResult(r.id, r.name, None, "undecryptable"))
        elif position == 0:
            results.append(RowResult(r.id, r.name, 0, "current"))
        else:
            results.append(RowResult(r.id, r.name, position, "rotate"))
            new = ring[0].encrypt(plaintext)
            if ring[0].decrypt(new) != plaintext:  # belt and braces
                raise RotationAborted(f"Re-encryption check failed for node {r.name or r.id}")
            plans.append((r.id, r.password_encrypted, new.decode()))

    report = RotationReport(results)

    if not apply:
        return report

    if not report.ok:
        bad = ", ".join(str(r.name or r.node_id) for r in results if r.action == "undecryptable")
        raise RotationAborted(
            f"No listed key decrypts: {bad}. Nothing was changed. "
            "Is the old key missing from FORGERANGE_FERNET_KEY?"
        )

    for node_id, old, new in plans:
        done = conn.execute(
            text("UPDATE forgerange.proxmox_nodes SET password_encrypted = :t WHERE id = :n"),
            {"t": new, "n": node_id},
        )
        if done.rowcount != 1:
            raise RotationAborted(f"Node {node_id} changed or vanished during rotation")
        report.changed[node_id] = old
    return report
