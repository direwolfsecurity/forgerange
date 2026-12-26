# app/services/proxmox_signin.py
#
# One login for a team's Proxmox server. Proxmox trusts ForgeRange to say who
# is signing in (OpenID Connect, the same thing "Sign in with ..." buttons use).
# No password is ever passed on: ForgeRange doesn't have it either.
#
#   1. The student opens the server's link in ForgeRange.
#   2. Proxmox makes a sign-in request, and the browser brings it to /authorize.
#   3. ForgeRange checks that the student is logged in and on this server's
#      team, and sends the browser back to Proxmox with a one-time code.
#   4. Proxmox swaps the code for a signed note with the username (/token).
#
# A teacher gets in the same way with "Open as instructor", after typing their
# password again, and lands in the instructors' group: every VM, no server settings.
#
# The Proxmox side is a "realm" named forgerange. Proxmox makes a student's
# account at their first sign-in and puts it in the students' group. Lockdown
# makes that group and gives it its rights, so before lockdown a new account
# can do nothing.

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.core.security import ALGORITHM, SECRET_KEY, create_access_token, fernet_decrypt, fernet_encrypt
from app.models import Team, TeamMember, User
from app.models.enums import RoleType
from app.models.proxmox_signin import ProxmoxSignin, ProxmoxSigninCode
from app.models.team_asset import TeamAsset
from app.services.lockdown.target import GROUP, SELF_MADE_ACCOUNTS, SIGNIN_REALM, STAFF_GROUP, takes_self_made
from app.services.phone_codes import STAFF_ROLES
from app.services.team_equipment import assert_team_access, is_platform_admin

PATH = "/api/proxmox-signin"
CODE_SECONDS = 60
PASS_SECONDS = 120
PASS_COOKIE = "proxmox_staff"
TOKEN_SECONDS = 300


def _now() -> datetime:
    return datetime.now(timezone.utc)


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


# ------------------------------------------------------------------ one server's sign-in

def turn_on(db: Session, *, asset_id, site: str, origin: str, fingerprint: str) -> tuple[ProxmoxSignin, str]:
    """New client id, secret and key for a server (replacing any it had).
    The secret is only returned: Proxmox keeps it, ForgeRange a hash of it."""
    row = db.get(ProxmoxSignin, asset_id)
    if row is None:
        row = ProxmoxSignin(asset_id=asset_id)
        db.add(row)
    secret = secrets.token_hex(32)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption()).decode()
    row.client_id = secrets.token_hex(16)
    row.secret_hash = sha256_hex(secret)
    row.issuer = f"{site}{PATH}/{row.client_id}"
    row.origin = origin
    row.fingerprint = fingerprint
    row.signing_key_encrypted = fernet_encrypt(pem)
    db.flush()
    return row, secret


def by_client(db: Session, client_id: str) -> Optional[ProxmoxSignin]:
    return db.query(ProxmoxSignin).filter(ProxmoxSignin.client_id == client_id).first()


def realm_options(row: ProxmoxSignin, secret: str, version: str, *, default: bool = True) -> dict[str, Any]:
    """What Proxmox is told. A new student's account is made at their first
    sign-in, but it can do nothing until lockdown has made the students' group.
    An older Proxmox can't put it in a group, so there lockdown makes accounts.
    default: the realm its own login page starts on."""
    accounts = SELF_MADE_ACCOUNTS if takes_self_made(version) else {"autocreate": 0}
    return {"issuer-url": row.issuer, "client-id": row.client_id, "client-key": secret, "scopes": "profile",
            "query-userinfo": 0, "default": int(default), "comment": "ForgeRange (one login)", **accounts}


def write_realm(api, row: ProxmoxSignin, secret: str, *, default: bool = True) -> None:
    options = realm_options(row, secret, str((api.get("version") or {}).get("version") or ""),
                            default=default)
    if any(d.get("realm") == SIGNIN_REALM for d in api.get("access/domains") or []):
        api.put(f"access/domains/{SIGNIN_REALM}", options)
    else:
        # The claim is fixed for the life of a realm: Proxmox refuses it in a change.
        api.post("access/domains", {"realm": SIGNIN_REALM, "type": "openid",
                                    "username-claim": "preferred_username", **options})


def remove_realm(api) -> None:
    if any(d.get("realm") == SIGNIN_REALM for d in api.get("access/domains") or []):
        api.delete(f"access/domains/{SIGNIN_REALM}")


def test_realm(api, row: ProxmoxSignin) -> None:
    """Proxmox fetches ForgeRange's sign-in page details to answer this, so it
    proves the network path and the certificate. Raises when it can't."""
    url = api.post("access/openid/auth-url", {"realm": SIGNIN_REALM, "redirect-url": row.origin})
    if not is_our_address(row, url):
        raise RuntimeError("Proxmox gave an unexpected sign-in address.")


def is_our_address(row: ProxmoxSignin, url: Any) -> bool:
    return str(url or "").startswith(f"{row.issuer}/authorize?")


def turn_on_and_test(db: Session, api, row: ProxmoxSignin, secret: str, *, write=write_realm, remove=remove_realm,
                     repair=None) -> str:
    """Set the server up and have it try. When that fails it is taken off again, and
    the reason is returned ("" when it works). repair: called once between two tries,
    most often to make the server trust the range's certificate."""
    try:
        write(api, row, secret)
        try:
            test_realm(api, row)
        except Exception:  # noqa: BLE001
            if repair is None:
                raise
            repair()
            test_realm(api, row)
        return ""
    except Exception as e:  # noqa: BLE001 - any failure means off, with the reason
        error = str(e).replace(secret, "(secret)")[:300]
        try:
            remove(api)
        except Exception:  # noqa: BLE001
            error += f" The realm {SIGNIN_REALM} could not be removed: do it on the server's own Realms page."
        db.delete(row)
        return error


# ------------------------------------------------------------------ signing a student in

def may_sign_in(db: Session, row: ProxmoxSignin, user) -> bool:
    """A player on the team that has this server right now."""
    if getattr(user, "role", None) != RoleType.player:
        return False
    return (db.query(TeamMember.user_id)
            .join(TeamAsset, TeamAsset.team_id == TeamMember.team_id)
            .join(Team, Team.id == TeamMember.team_id)
            .filter(TeamAsset.asset_id == row.asset_id, TeamMember.user_id == user.id).first()) is not None


def may_open_as_instructor(db: Session, row: ProxmoxSignin, user) -> bool:
    """Staff who may change the team that has this server, or a platform admin."""
    if getattr(user, "role", None) not in STAFF_ROLES:
        return False
    if is_platform_admin(user):
        return True
    team = db.query(Team).join(TeamAsset, TeamAsset.team_id == Team.id).filter(
        TeamAsset.asset_id == row.asset_id).first()
    if team is None:
        return False
    try:
        assert_team_access(user, team, write=True)
    except HTTPException:
        return False
    return True


def group_for(db: Session, row: ProxmoxSignin, user) -> Optional[str]:
    """The Proxmox group this person signs in to, or None when they may not."""
    if may_sign_in(db, row, user):
        return GROUP
    return STAFF_GROUP if may_open_as_instructor(db, row, user) else None


# "Open as instructor" asks for the password first. This note, in a cookie,
# carries that yes to /authorize: for one person, one server and two minutes.
# It has no "sub", so it can never pass for a ForgeRange session.

def make_pass(row: ProxmoxSignin, user) -> str:
    return create_access_token({"proxmox_staff": str(user.id), "server": row.client_id},
                               timedelta(seconds=PASS_SECONDS))


def pass_is_good(row: ProxmoxSignin, user, note: str) -> bool:
    try:
        claims = jwt.decode(note, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        return False
    return claims.get("proxmox_staff") == str(user.id) and claims.get("server") == row.client_id


def make_code(db: Session, row: ProxmoxSignin, user, *, nonce: str, challenge: str) -> str:
    db.query(ProxmoxSigninCode).filter(ProxmoxSigninCode.expires_at < _now()).delete()
    code = secrets.token_urlsafe(32)
    db.add(ProxmoxSigninCode(code_hash=sha256_hex(code), asset_id=row.asset_id, user_id=user.id, nonce=nonce,
                             challenge=challenge, expires_at=_now() + timedelta(seconds=CODE_SECONDS)))
    db.flush()
    return code


def secret_matches(row: ProxmoxSignin, secret: str) -> bool:
    return hmac.compare_digest(row.secret_hash, sha256_hex(secret))


def use_code(db: Session, row: ProxmoxSignin, *, code: str, verifier: str) -> Optional[dict]:
    """The answer to Proxmox, or None. A code is gone after one try, right or wrong."""
    found = (db.query(ProxmoxSigninCode)
             .filter(ProxmoxSigninCode.code_hash == sha256_hex(code), ProxmoxSigninCode.asset_id == row.asset_id)
             .with_for_update().first())
    if found is None:
        return None
    user_id, nonce, challenge, expires = found.user_id, found.nonce, found.challenge, found.expires_at
    db.delete(found)
    db.flush()
    if expires < _now() or not hmac.compare_digest(challenge, _b64(hashlib.sha256(verifier.encode()).digest())):
        return None
    user = db.get(User, user_id)
    group = group_for(db, row, user) if user is not None else None
    if group is None:
        return None
    now = int(_now().timestamp())
    claims = {"iss": row.issuer, "sub": str(user.id), "aud": row.client_id, "iat": now, "exp": now + TOKEN_SECONDS,
              "nonce": nonce, "preferred_username": user.username,
              "groups": [group]}
    note = jwt.encode(claims, fernet_decrypt(row.signing_key_encrypted), algorithm="RS256",
                      headers={"kid": row.client_id})
    # The backup server asks once more who this is, with this second note. It
    # opens nothing else: it is made out to that one page.
    ask = jwt.encode({**claims, "aud": _userinfo(row)}, fernet_decrypt(row.signing_key_encrypted), algorithm="RS256",
                     headers={"kid": row.client_id})
    return {"access_token": ask, "token_type": "Bearer", "expires_in": TOKEN_SECONDS, "id_token": note}


def _userinfo(row: ProxmoxSignin) -> str:
    return f"{row.issuer}/userinfo"


def who_is(row: ProxmoxSignin, note: str) -> Optional[dict]:
    """The person an access token was made for, or None."""
    try:
        claims = jwt.decode(note, public_keys(row), algorithms=["RS256"], audience=_userinfo(row), issuer=row.issuer)
    except JWTError:
        return None
    return {"sub": claims["sub"], "preferred_username": claims["preferred_username"]}


# ------------------------------------------------------------------ what Proxmox reads

def discovery(row: ProxmoxSignin) -> dict:
    return {
        "issuer": row.issuer,
        "authorization_endpoint": f"{row.issuer}/authorize",
        "token_endpoint": f"{row.issuer}/token",
        "userinfo_endpoint": _userinfo(row),
        "jwks_uri": f"{row.issuer}/keys",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code"],
        "subject_types_supported": ["public"],
        "id_token_signing_alg_values_supported": ["RS256"],
        "token_endpoint_auth_methods_supported": ["client_secret_basic"],
        "code_challenge_methods_supported": ["S256"],
        "scopes_supported": ["openid", "profile"],
        "claims_supported": ["sub", "preferred_username"],
    }


def public_keys(row: ProxmoxSignin) -> dict:
    key = serialization.load_pem_private_key(fernet_decrypt(row.signing_key_encrypted).encode(), password=None)
    numbers = key.public_key().public_numbers()

    def number(n: int) -> str:
        return _b64(n.to_bytes((n.bit_length() + 7) // 8, "big"))
    return {"keys": [{"kty": "RSA", "use": "sig", "alg": "RS256", "kid": row.client_id,
                      "n": number(numbers.n), "e": number(numbers.e)}]}
