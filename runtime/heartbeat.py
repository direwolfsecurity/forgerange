# runtime/heartbeat.py
#
# Liveness reporting for background services (migration 012).
#
# A small daemon thread upserts a row in service_heartbeats every few seconds
# saying "this process is alive". It is deliberately independent of the
# service's work loop: the session worker blocks for minutes while it
# provisions a session, and that must not look like a dead worker. What the
# work loop is doing goes in `detail` (set_detail), e.g. busy / last_cycle_at.
#
# A failed write is logged and ignored: reporting problems must never stop a
# service from doing its job.

from __future__ import annotations

import json
import logging
import os
import socket
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Optional

from sqlalchemy import text

LOG = logging.getLogger(__name__)

HEARTBEAT_INTERVAL_S = 15
STALE_AFTER_BEATS = 3  # alive until this many beats have been missed

# The services the admin page expects, with display names.
SERVICES = {
    "node_health": "Node health checker",
    "session_worker": "Session worker",
    "reconciler": "Reconciler",
}


def service_state(
    last_beat: Optional[datetime], interval_s: float, now: datetime
) -> str:
    """alive | stale | never. Pure."""
    if last_beat is None:
        return "never"
    if last_beat.tzinfo is None:
        last_beat = last_beat.replace(tzinfo=timezone.utc)
    age = now - last_beat
    return "alive" if age <= timedelta(seconds=interval_s * STALE_AFTER_BEATS) else "stale"


def _write_db(service, interval_s, started_at, host, pid, detail) -> None:
    from app.db import SessionLocal

    with SessionLocal() as db:
        db.execute(
            text(
                """
                INSERT INTO forgerange.service_heartbeats
                    (service, started_at, last_beat, interval_s, host, pid, detail)
                VALUES (:s, :st, now(), :i, :h, :p, CAST(:d AS jsonb))
                ON CONFLICT (service) DO UPDATE
                   SET started_at = EXCLUDED.started_at,
                       last_beat  = now(),
                       interval_s = EXCLUDED.interval_s,
                       host = EXCLUDED.host,
                       pid = EXCLUDED.pid,
                       detail = EXCLUDED.detail
                """
            ),
            {
                "s": service, "st": started_at, "i": int(interval_s),
                "h": host, "p": pid, "d": json.dumps(detail),
            },
        )
        db.commit()


class Heartbeat:
    def __init__(
        self,
        service: str,
        interval_s: float = HEARTBEAT_INTERVAL_S,
        *,
        writer: Callable[..., None] = _write_db,
    ):
        self.service = service
        self.interval_s = interval_s
        self._writer = writer
        self._started_at = datetime.now(timezone.utc)
        self._host = socket.gethostname()
        self._pid = os.getpid()
        self._detail: dict[str, Any] = {}
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def set_detail(self, **fields: Any) -> None:
        with self._lock:
            self._detail.update(fields)

    def beat(self) -> None:
        with self._lock:
            detail = dict(self._detail)
        try:
            self._writer(
                self.service, self.interval_s, self._started_at,
                self._host, self._pid, detail,
            )
        except Exception:
            LOG.warning("Heartbeat write failed for %s", self.service, exc_info=True)

    def _run(self) -> None:
        while not self._stop.is_set():
            self.beat()
            self._stop.wait(self.interval_s)

    def start(self) -> "Heartbeat":
        self._thread = threading.Thread(
            target=self._run, name=f"heartbeat-{self.service}", daemon=True
        )
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
