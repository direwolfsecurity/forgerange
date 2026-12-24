# runtime/practice_profiles.py
#
# Solve profiles for Practice runs (migration 038). The Practice worker calls
# this; it never slows a lab down and never changes a score.
#
#   queue(db, run, now)   when a played run is over: a "waiting" profile row
#   due()                 the waiting profiles whose flows are written by now
#   process(profile_id)   ask the server's lab sensor for the run's flows,
#                         alerts and capture; fill in the profile
#   check_sensors()       now and then: make or start each server's sensor,
#                         keep its status for the admin page
#   prune_captures()      captures are kept 7 days, then deleted
#
# Why wait SETTLE_S after the run: Suricata writes a flow when it ends or
# times out (60 s for an open TCP connection in the sensor's config), and the
# lab's VMs are removed at Stop, so every flow is closed a minute later.

from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Callable
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.practice import LearningStatement, PracticeRun
from app.models.proxmox_node import ProxmoxNode
from app.models.solve_profile import PRACTICE_RUN, SolveProfile
from app.services.practice.environment import neighbor_addresses, statement_context
from app.services.practice.lab import LEVEL_NAMES, lab_addresses
from app.services.practice.solve_profile import summarize, xapi_result
from runtime.practice_sensor import (
    SENSOR_VMID, SensorReader, ensure_sensor, mirror_on, sensor_iface,
)

LOG = logging.getLogger("practice_profiles")

SETTLE_S = 90
MAX_TRIES = 5
PAD_S = 5                      # a little before and after the run, for clock jitter
CAPTURE_KEEP_DAYS = 7
SENSOR_CHECK_S = 60
VERB_OBSERVED = "https://forgerange.com/xapi/verbs/observed"


def capture_dir() -> str:
    return os.getenv("FORGERANGE_CAPTURE_DIR", "/var/lib/forgerange/captures")


def node_bridges(node: ProxmoxNode) -> list[str]:
    first = node.practice_bridge_first
    return [f"vmbr{n}" for n in range(first, first + node.practice_bridge_count)]


def queue(db: Session, run: PracticeRun, now: datetime) -> SolveProfile | None:
    """A waiting profile for a run that was played (its machines were ready)."""
    if run.ready_at is None or run.bridge is None:
        return None
    existing = (db.query(SolveProfile)
                .filter(SolveProfile.subject_kind == PRACTICE_RUN, SolveProfile.subject_id == run.id).first())
    if existing is not None:
        return existing
    profile = SolveProfile(subject_kind=PRACTICE_RUN, subject_id=run.id, user_id=run.user_id,
                           node_id=run.node_id, iface=sensor_iface(run.bridge),
                           window_start=run.ready_at, window_end=now, state="waiting")
    db.add(profile)
    db.flush()
    return profile


def lab_roles(run: PracticeRun) -> tuple[list[str], list[str]]:
    """(attacker addresses, target addresses) of the run's lab."""
    machines = (run.plan or {}).get("machines") or []
    addresses = lab_addresses(machines)
    attackers = [addresses[f"{m['id']}_ip"] for m in machines if m.get("role") == "attacker"]
    targets = [addresses[f"{m['id']}_ip"] for m in machines if m.get("role") == "target"]
    return attackers, targets


class ProfileKeeper:
    def __init__(
        self,
        *,
        session_factory: Callable[[], Session],
        pve_factory: Callable[[UUID], Any],
        now: Callable[[], datetime],
        reader_factory: Callable[[Any, str], SensorReader] | None = None,
        captures: str | None = None,
    ):
        self.session_factory = session_factory
        self.pve_factory = pve_factory
        self.now = now
        self.reader_factory = reader_factory or (lambda pve, host: SensorReader(pve, node_hostname=host))
        self.captures = captures or capture_dir()

    # -- which profiles are ready to read ----------------------------------------

    def due(self) -> list[UUID]:
        cutoff = self.now() - timedelta(seconds=SETTLE_S)
        with self.session_factory() as db:
            rows = (db.query(SolveProfile.id)
                    .filter(SolveProfile.state == "waiting", SolveProfile.window_end <= cutoff)
                    .order_by(SolveProfile.window_end).limit(20).all())
        return [row[0] for row in rows]

    # -- one profile ----------------------------------------------------------------

    def process(self, profile_id: UUID) -> None:
        with self.session_factory() as db:
            profile = db.get(SolveProfile, profile_id)
            if profile is None or profile.state != "waiting":
                return
            run = db.get(PracticeRun, profile.subject_id)
            node = db.get(ProxmoxNode, profile.node_id) if profile.node_id else None
            if run is None or node is None:
                profile.state = "no_sensor"
                profile.computed_at = self.now()
                db.commit()
                return
            node_id, iface = node.id, profile.iface
            start, end = profile.window_start.timestamp(), profile.window_end.timestamp()
            attackers, targets = lab_roles(run)
            neighbors = neighbor_addresses(run.plan)
            answers = dict(run.answers or {})
            name = "run-" + str(run.id).replace("-", "")

        try:
            pve = self.pve_factory(node_id)
            host = pve.discover_node_hostname()
            vms = pve.list_vms(node_hostname=host)
            sensor_vm = next((vm for vm in vms if int(vm["vmid"]) == SENSOR_VMID and not vm.get("template")), None)
            if sensor_vm is None:
                self._finish(profile_id, state="no_sensor")
                return
            copied = mirror_on(sensor_vm)
            reader = self.reader_factory(pve, host)
            status = reader.status()
            # The sensor keeps its own clock: correct for any drift.
            offset = float(status.get("now") or 0) - self.now().timestamp() if status.get("now") else 0.0
            since, until = start + offset - PAD_S, end + offset + PAD_S
            events, _ = reader.events(iface, since, until, name)
            capture, manifest = reader.capture(iface, since, until, name)
            reader.clean(name)
        except Exception as e:  # noqa: BLE001 - any failure (SensorError or the API): try again, then give up
            self._failed(profile_id, str(e) or e.__class__.__name__)
            return

        # Events are in the sensor's clock; move them back to ForgeRange's.
        for event in events:
            for key in ("start", "end", "ts"):
                if isinstance(event.get(key), (int, float)):
                    event[key] = event[key] - offset
        profile_data = summarize(events, attackers=attackers, targets=targets, neighbors=neighbors, window_start=start,
                                 window_end=end, answers=answers, rules=int(status.get("rules") or 0),
                                 copied=copied)
        path = self._save_capture(name, capture)
        self._finish(profile_id, state="done", data=profile_data, capture_path=path,
                     capture_bytes=len(capture) if path else None,
                     capture_truncated=bool(manifest.get("truncated")))

    def _save_capture(self, name: str, data: bytes) -> str | None:
        if len(data) <= 24:          # only the pcap header: nothing was captured
            return None
        try:
            os.makedirs(self.captures, mode=0o750, exist_ok=True)
            path = os.path.join(self.captures, name + ".pcap")
            with open(path, "wb") as handle:
                handle.write(data)
            return path
        except OSError as e:
            LOG.warning("could not keep the capture %s: %s", name, e)
            return None

    def _failed(self, profile_id: UUID, error: str) -> None:
        with self.session_factory() as db:
            profile = db.get(SolveProfile, profile_id)
            if profile is None:
                return
            profile.tries += 1
            profile.error = error[:1000]
            if profile.tries >= MAX_TRIES:
                profile.state = "error"
                profile.computed_at = self.now()
            db.commit()
        LOG.warning("solve profile %s: %s", profile_id, error)

    def _finish(self, profile_id: UUID, *, state: str, data: dict | None = None, capture_path: str | None = None,
                capture_bytes: int | None = None, capture_truncated: bool = False) -> None:
        with self.session_factory() as db:
            profile = db.get(SolveProfile, profile_id)
            if profile is None:
                return
            profile.state = state
            profile.computed_at = self.now()
            profile.error = None
            if data is not None:
                profile.descriptors = data["descriptors"]
                profile.alerts = data["alerts"]
                profile.contradiction = bool(data["contradiction"])
                profile.capture_path = capture_path
                profile.capture_bytes = capture_bytes
                profile.capture_truncated = capture_truncated
                run = db.get(PracticeRun, profile.subject_id)
                if run is not None:
                    db.add(LearningStatement(
                        user_id=run.user_id, verb=VERB_OBSERVED, object_id=f"lab:{run.pack_key}",
                        object_name=run.title, result=xapi_result(data), practice_run_id=run.id,
                        context={"level": run.level, "level_name": LEVEL_NAMES[run.level],
                                 "pack_version": run.pack_version, "source": "lab-sensor", **statement_context(run.plan)},
                    ))
            db.commit()

    # -- sensors and old captures ----------------------------------------------------

    def check_sensors(self) -> None:
        with self.session_factory() as db:
            nodes = [(n.id, n.practice_pool, node_bridges(n))
                     for n in db.query(ProxmoxNode).filter(ProxmoxNode.practice_labs.is_(True)).all()]
        for node_id, pool, bridges in nodes:
            status: dict
            try:
                pve = self.pve_factory(node_id)
                host = pve.discover_node_hostname()
                check = ensure_sensor(pve, node_hostname=host, pool=pool, bridges=bridges)
                status = {"state": check.state, "detail": check.detail}
                if check.state == "running":
                    try:
                        status["sensor"] = self.reader_factory(pve, host).status()
                    except Exception as e:  # noqa: BLE001 - still booting, or no guest agent yet
                        status["detail"] = f"not answering yet: {e}"[:300]
            except Exception as e:  # noqa: BLE001 - an unreachable server is reported, not fatal
                status = {"state": "error", "detail": str(e)[:300]}
            with self.session_factory() as db:
                node = db.get(ProxmoxNode, node_id)
                if node is not None:
                    node.sensor_status = status
                    node.sensor_checked_at = self.now()
                    db.commit()

    def prune_captures(self) -> int:
        cutoff = self.now() - timedelta(days=CAPTURE_KEEP_DAYS)
        removed = 0
        with self.session_factory() as db:
            old = (db.query(SolveProfile)
                   .filter(SolveProfile.capture_path.isnot(None), SolveProfile.computed_at < cutoff).all())
            for profile in old:
                try:
                    os.remove(profile.capture_path)
                except FileNotFoundError:
                    pass
                except OSError as e:
                    LOG.warning("could not remove %s: %s", profile.capture_path, e)
                    continue
                profile.capture_path = None
                removed += 1
            db.commit()
        return removed


def utcnow() -> datetime:
    return datetime.now(timezone.utc)
