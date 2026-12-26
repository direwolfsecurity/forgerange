# app/services/login_guard.py
#
# Every place that takes a ForgeRange password checks it here, so guesses are
# limited everywhere at once.
#
# - Counted per login AND address. Wrong guesses at the teacher's login from a
#   student's computer never lock the teacher out on their own.
# - After 5 wrong tries: wait 1 minute, then 2, 4, 8 and at most 15 minutes for
#   each wrong try after that. A right password starts over.
# - One address may be wrong 60 times in 10 minutes over all logins. A whole
#   class can share one address (NAT), so that number is high.
# - Kept in memory: ForgeRange runs as one process, and a restart forgets it.

from __future__ import annotations

import math
import threading
import time
from collections import deque
from typing import Callable, Optional

from fastapi import HTTPException, Request
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.models import User
from app.services import phone_codes
from app.services.operations.admin_log import log_admin

FREE_TRIES = 5
FIRST_WAIT = 60
LONGEST_WAIT = 15 * 60
FORGET_AFTER = 60 * 60
ADDRESS_TRIES = 60
ADDRESS_WINDOW = 10 * 60
CLEAN_UP_AT = 5_000              # entries kept before old ones are thrown out

CODE_NEEDED = "Type the code from your phone."
CODE_WRONG = "That phone code is wrong or was already used. Wait for the next one."


class Guesses:
    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self.clock = clock
        self.lock = threading.Lock()
        self.pairs: dict[tuple[str, str], list[float]] = {}      # (login, address) -> [wrong, last try, wait until]
        self.addresses: dict[str, deque[float]] = {}

    def start(self, login: str, address: str) -> float:
        """Count a try as wrong before it is checked, so many at once can't slip
        through. Returns the seconds to wait when it may not be checked at all."""
        with self.lock:
            now = self.clock()
            self._clean_up(now)
            tries = self.addresses.setdefault(address, deque())
            while tries and tries[0] <= now - ADDRESS_WINDOW:
                tries.popleft()
            pair = self.pairs.get((login, address))
            if pair is None or pair[1] <= now - FORGET_AFTER:
                pair = self.pairs[(login, address)] = [0, now, 0.0]
            wait = pair[2] - now
            if len(tries) >= ADDRESS_TRIES:
                wait = max(wait, tries[0] + ADDRESS_WINDOW - now)
            if wait > 0:
                return wait
            tries.append(now)
            pair[0], pair[1] = pair[0] + 1, now
            if pair[0] >= FREE_TRIES:
                pair[2] = now + min(FIRST_WAIT * 2 ** (int(pair[0]) - FREE_TRIES), LONGEST_WAIT)
            return 0

    def right(self, login: str, address: str) -> None:
        with self.lock:
            self.pairs.pop((login, address), None)
            self._give_back(address)

    def undo(self, login: str, address: str) -> None:
        """The try was no guess (right password, phone code still to come)."""
        with self.lock:
            pair = self.pairs.get((login, address))
            if pair is not None:
                pair[0], pair[2] = max(pair[0] - 1, 0), 0.0
            self._give_back(address)

    def just_blocked(self, login: str, address: str) -> bool:
        with self.lock:
            pair = self.pairs.get((login, address))
            return pair is not None and pair[0] == FREE_TRIES

    def _give_back(self, address: str) -> None:
        if self.addresses.get(address):
            self.addresses[address].pop()

    def _clean_up(self, now: float) -> None:
        if len(self.pairs) > CLEAN_UP_AT:
            self.pairs = {k: v for k, v in self.pairs.items() if v[1] > now - FORGET_AFTER}
        if len(self.addresses) > CLEAN_UP_AT:
            self.addresses = {k: v for k, v in self.addresses.items() if v and v[-1] > now - ADDRESS_WINDOW}


guesses = Guesses()
_nobody = ""


def _nobodys_hash() -> str:
    """Checked when the username doesn't exist, so both answers take as long."""
    global _nobody
    if not _nobody:
        _nobody = hash_password("no login has this password")
    return _nobody


def _wait_text(seconds: float) -> str:
    minutes = math.ceil(seconds / 60)
    return f"Too many wrong tries. Wait {minutes} minute{'' if minutes == 1 else 's'}, then try again."


def check(db: Session, request: Request, *, username: str, user: Optional[User], password: str, code: str = "",
          wrong: HTTPException, phone: bool = True) -> User:
    """The user, when the password (and the phone code, if they use one) is
    right. Raises `wrong` for a wrong password, 429 when they must wait, and
    403 when a phone code is needed or wrong. phone=False: don't ask for one.
    May commit."""
    login = username.strip().lower()[:200]
    address = request.client.host if request.client else ""
    wait = guesses.start(login, address)
    if wait > 0:
        raise HTTPException(status_code=429, detail=_wait_text(wait), headers={"Retry-After": str(math.ceil(wait))})

    if not verify_password(password, user.password_hash if user else _nobodys_hash()) or user is None:
        _log_block(db, user, login, address)
        raise wrong
    if phone and phone_codes.is_on(db, user):
        if not code.strip():
            guesses.undo(login, address)
            raise HTTPException(status_code=403, detail=CODE_NEEDED)
        if not phone_codes.use(db, user, code):
            _log_block(db, user, login, address)
            raise HTTPException(status_code=403, detail=CODE_WRONG)
        db.commit()                  # the code is used up, whatever happens next
    guesses.right(login, address)
    return user


def _log_block(db: Session, user: Optional[User], login: str, address: str) -> None:
    # Only real logins: people sometimes type their password in the username box.
    if user is not None and guesses.just_blocked(login, address):
        log_admin(db, actor_id=None, kind="login.blocked", target=user.username, ok=False,
                  detail=f"{FREE_TRIES} wrong passwords or phone codes from {address}")
        db.commit()
