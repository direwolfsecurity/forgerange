# runtime/practice_worker.py
#
# The Practice lab worker: one process (systemd unit forgerange-practice)
# that turns Play into VMs and back. Each pass of run_once():
#
#   1. ends running labs whose time is up (-> stopping, reason timeout)
#   2. gives queued runs a server and a free bridge, as far as each practice
#      server's limits allow (labs at once, labs booting at once)
#   3. builds every starting run and removes every stopping run, each in its
#      own thread so one slow lab does not hold up the rest
#   4. now and then, removes lab VMs that no run owns any more
#   5. reads each finished run's solve profile from the lab sensor, and once a
#      minute makes or checks each server's sensor (runtime/practice_profiles.py)
#
# Run exactly ONE worker. On start it treats any run left "starting" by a
# previous worker as failed and removes what it had built.
#
#   python -m runtime.practice_worker            # loop
#   python -m runtime.practice_worker --once     # one pass, for a test

from __future__ import annotations

import argparse
import logging
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any, Callable
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.practice import PracticeRun
from app.models.proxmox_node import ProxmoxNode
from app.services.practice.scoring import run_tasks, total_points
from app.services.practice.runs import VERB_LAUNCHED, VERB_TERMINATED, record
from runtime.practice_builder import (
    VM_NAME_PREFIX, LabBuild, PracticeBuilder, bridge_of_vmid,
)
from runtime import practice_profiles
from runtime.practice_profiles import SENSOR_CHECK_S, ProfileKeeper

LOG = logging.getLogger("practice_worker")

BUSY_STATES = ("starting", "running", "stopping")
RECONCILE_EVERY_S = 300
TEMPLATE_CHECK_S = 60      # how long a server's list of templates is trusted
FRIENDLY_FAILURE = "The lab could not start."


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def node_bridges(node: ProxmoxNode) -> list[str]:
    first = node.practice_bridge_first
    return [f"vmbr{n}" for n in range(first, first + node.practice_bridge_count)]


class PracticeWorker:
    def __init__(
        self,
        *,
        session_factory: Callable[[], Session],
        pve_factory: Callable[[UUID], Any],
        builder_factory: Callable[[Any, str, Callable[[str], None]], PracticeBuilder] | None = None,
        now: Callable[[], datetime] = utcnow,
        threads: int = 6,
        template_sync_every_s: float | None = None,
        profiles: ProfileKeeper | None = None,
        sensor_check_every_s: float | None = None,
    ):
        self.session_factory = session_factory
        self.pve_factory = pve_factory
        self.builder_factory = builder_factory or (
            lambda pve, node_hostname, progress: PracticeBuilder(pve, node_hostname=node_hostname, progress=progress)
        )
        self.now = now
        self.pool = ThreadPoolExecutor(max_workers=threads, thread_name_prefix="lab")
        self.in_flight: dict[UUID, Future] = {}
        self.lock = threading.Lock()
        self.last_reconcile = 0.0
        # node id -> (when read, template names on it, or None when it could not be read)
        self._templates: dict[UUID, tuple[float, set[str] | None]] = {}
        self.not_ready_warned: set[tuple[UUID, frozenset[str]]] = set()
        # Copy lab templates to every practice server now and then (None: never).
        self.template_sync_every_s = template_sync_every_s
        self.last_template_sync = 0.0
        self.template_sync_thread: threading.Thread | None = None
        # Solve profiles and lab sensors (optional: a server without a sensor just gets "no sensor").
        self.profiles = profiles or ProfileKeeper(session_factory=session_factory, pve_factory=pve_factory, now=now)
        self.profiles_in_flight: dict[UUID, Future] = {}
        self.sensor_check_every_s = sensor_check_every_s
        self.last_sensor_check = 0.0
        self.sensor_thread: threading.Thread | None = None

    # -- one pass ---------------------------------------------------------------

    def run_once(self, *, wait: bool = False) -> None:
        self.expire()
        self.claim()
        self.dispatch()
        if wait:
            self.wait()
        if time.monotonic() - self.last_reconcile > RECONCILE_EVERY_S:
            self.last_reconcile = time.monotonic()
            self.reconcile_all()
        self.maybe_sync_templates()
        self.read_profiles(wait=wait)
        self.maybe_check_sensors()

    # -- solve profiles -----------------------------------------------------------

    def read_profiles(self, *, wait: bool = False) -> None:
        """Read each finished run's profile from its lab sensor, one thread each."""
        try:
            due = self.profiles.due()
        except Exception:  # noqa: BLE001 - e.g. the table is not there yet: labs keep working
            LOG.exception("solve profiles: could not list the waiting ones")
            return
        with self.lock:
            for profile_id in due:
                if profile_id in self.profiles_in_flight:
                    continue
                self.profiles_in_flight[profile_id] = self.pool.submit(self._profile_job, profile_id)
            futures = list(self.profiles_in_flight.values())
        if wait:
            for future in futures:
                future.result()

    def _profile_job(self, profile_id: UUID) -> None:
        try:
            self.profiles.process(profile_id)
        except Exception:  # noqa: BLE001
            LOG.exception("solve profile %s failed", profile_id)
        finally:
            with self.lock:
                self.profiles_in_flight.pop(profile_id, None)

    def maybe_check_sensors(self) -> None:
        """Once a minute, in the background: make, start and check each server's lab sensor."""
        if self.sensor_check_every_s is None:
            return
        if self.sensor_thread is not None and self.sensor_thread.is_alive():
            return
        if self.last_sensor_check and time.monotonic() - self.last_sensor_check < self.sensor_check_every_s:
            return
        self.last_sensor_check = time.monotonic()

        def job() -> None:
            try:
                self.profiles.check_sensors()
                self.profiles.prune_captures()
            except Exception:  # noqa: BLE001
                LOG.exception("lab sensor check failed")

        self.sensor_thread = threading.Thread(target=job, name="lab-sensors", daemon=True)
        self.sensor_thread.start()

    def maybe_sync_templates(self) -> None:
        """Start a template copy in the background when one is due. It can take
        many minutes (restores on hard disks), so labs keep starting meanwhile."""
        if self.template_sync_every_s is None:
            return
        if self.template_sync_thread is not None and self.template_sync_thread.is_alive():
            return
        if self.last_template_sync and time.monotonic() - self.last_template_sync < self.template_sync_every_s:
            return
        self.last_template_sync = time.monotonic()
        self.template_sync_thread = threading.Thread(target=self.sync_templates, name="template-copy", daemon=True)
        self.template_sync_thread.start()

    def sync_templates(self) -> None:
        from runtime.practice_templates import log_template_copy, sync_templates
        try:
            report = sync_templates(self.session_factory, self.pve_factory, say=lambda text: LOG.info("%s", text))
        except Exception:  # noqa: BLE001 - try again next time
            LOG.exception("template copy failed")
            return
        if report is None:
            return
        for problem in report.problems:
            LOG.warning("template copy: %s", problem)
        log_template_copy(self.session_factory, report, actor_id=None)
        # Restored templates: read every server's list again on the next claim.
        self._templates = {}
        self.not_ready_warned.clear()

    def wait(self) -> None:
        while True:
            with self.lock:
                futures = list(self.in_flight.values())
            if not futures:
                return
            for future in futures:
                future.result()

    def recover_on_start(self) -> int:
        """Runs a previous worker left half-built: remove what was built."""
        with self.session_factory() as db:
            stuck = db.query(PracticeRun).filter(PracticeRun.state == "starting").all()
            for run in stuck:
                run.state = "stopping"
                run.stop_reason = run.stop_reason or "worker"
                run.error = "the lab worker restarted while this lab was starting"
                run.progress = "Removing the lab"
            db.commit()
            return len(stuck)

    def expire(self) -> int:
        with self.session_factory() as db:
            due = (db.query(PracticeRun)
                   .filter(PracticeRun.state == "running", PracticeRun.expires_at <= self.now())
                   .all())
            for run in due:
                run.state = "stopping"
                run.stop_reason = "timeout"
                run.progress = "Time is up. Removing the lab"
            db.commit()
            return len(due)

    def claim(self) -> list[UUID]:
        """Give queued runs (oldest first) a practice server and a free bridge."""
        claimed: list[UUID] = []
        with self.session_factory() as db:
            nodes = db.query(ProxmoxNode).filter(ProxmoxNode.practice_labs.is_(True)).all()
            if not nodes:
                return claimed
            queued = (db.query(PracticeRun).filter(PracticeRun.state == "queued")
                      .order_by(PracticeRun.created_at.asc())
                      .with_for_update(skip_locked=True).all())
            for run in queued:
                needed = {m.get("template") for m in (run.plan or {}).get("machines") or [] if m.get("template")}
                ready = [n for n in nodes if self._has_templates(n, needed)]
                spot = self._free_spot(db, ready)
                if spot is None:
                    # Wait in the queue: a lab that needs templates no server has
                    # must not hold up a different lab behind it.
                    continue
                node, bridge = spot
                run.state = "starting"
                run.node_id = node.id
                run.bridge = bridge
                run.claimed_at = self.now()
                run.progress = "Getting your machines ready"
                db.flush()
                claimed.append(run.id)
            db.commit()
        return claimed

    def templates_on(self, node_id: UUID) -> set[str] | None:
        """Template names on a practice server (read at most once a minute).
        None when the server cannot be read right now."""
        cached = self._templates.get(node_id)
        if cached is not None and time.monotonic() - cached[0] < TEMPLATE_CHECK_S:
            return cached[1]
        names: set[str] | None
        try:
            pve = self.pve_factory(node_id)
            vms = pve.list_vms(node_hostname=pve.discover_node_hostname())
            names = {str(vm.get("name")) for vm in vms if vm.get("template")}
        except Exception as e:  # noqa: BLE001 - an unreachable server just gets no labs
            LOG.warning("practice server %s cannot be read: %s", node_id, e)
            names = None
        self._templates[node_id] = (time.monotonic(), names)
        return names

    def _has_templates(self, node: ProxmoxNode, needed: set[str]) -> bool:
        """Only send a lab to a server that has every template it is built from.
        A server added but not given its templates yet gets no labs, instead of
        failing every student sent to it."""
        names = self.templates_on(node.id)
        if names is None:
            return False
        missing = needed - names
        if missing:
            key = (node.id, frozenset(missing))
            if key not in self.not_ready_warned:
                self.not_ready_warned.add(key)
                LOG.warning("practice server %s (%s) gets no labs: templates %s are not on it "
                            "(Admin > Proxmox > Set up a practice server restores them from the backup server)",
                            node.name, node.id, ", ".join(sorted(missing)))
            return False
        return True

    def _free_spot(self, db: Session, nodes: list[ProxmoxNode]) -> tuple[ProxmoxNode, str] | None:
        best: tuple[int, ProxmoxNode, str] | None = None
        for node in nodes:
            busy = (db.query(PracticeRun.state, PracticeRun.bridge)
                    .filter(PracticeRun.node_id == node.id, PracticeRun.state.in_(BUSY_STATES)).all())
            starting = sum(1 for state, _ in busy if state == "starting")
            if len(busy) >= node.practice_max_labs or starting >= node.practice_max_starting:
                continue
            used = {bridge for _, bridge in busy}
            free = [b for b in node_bridges(node) if b not in used]
            if not free:
                continue
            # The least busy server first, so labs spread over the boxes.
            if best is None or len(busy) < best[0]:
                best = (len(busy), node, free[0])
        return None if best is None else (best[1], best[2])

    def dispatch(self) -> None:
        with self.session_factory() as db:
            work = (db.query(PracticeRun.id, PracticeRun.state)
                    .filter(PracticeRun.state.in_(("starting", "stopping"))).all())
        with self.lock:
            for run_id, state in work:
                if run_id in self.in_flight:
                    continue
                job = self.build_run if state == "starting" else self.teardown_run
                future = self.pool.submit(self._guarded, job, run_id)
                self.in_flight[run_id] = future

    def _guarded(self, job: Callable[[UUID], None], run_id: UUID) -> None:
        try:
            job(run_id)
        except Exception:  # noqa: BLE001 - logged; the run is retried next pass
            LOG.exception("lab run %s: %s failed", run_id, job.__name__)
        finally:
            with self.lock:
                self.in_flight.pop(run_id, None)

    # -- build and teardown -----------------------------------------------------

    def _set_progress(self, run_id: UUID, text: str) -> None:
        with self.session_factory() as db:
            run = db.get(PracticeRun, run_id)
            if run is not None and run.state == "starting" and not run.stop_reason:
                run.progress = text
                db.commit()

    def _lab(self, db: Session, run: PracticeRun) -> tuple[LabBuild, ProxmoxNode]:
        node = db.get(ProxmoxNode, run.node_id)
        if node is None:
            raise RuntimeError("the run's practice server is gone")
        lab = LabBuild(bridge=run.bridge, pool=node.practice_pool, machines=run.plan.get("machines") or [],
                       setup=run.plan.get("setup") or [], flags=dict(run.flags or {}),
                       environment=run.plan.get("environment"))
        return lab, node

    def build_run(self, run_id: UUID) -> None:
        with self.session_factory() as db:
            run = db.get(PracticeRun, run_id)
            if run is None or run.state != "starting":
                return
            lab, node = self._lab(db, run)
            # Record the VMIDs before cloning, so a failure can always be cleaned up.
            run.vmids = lab.planned_vmids()
            db.commit()
            node_id = node.id

        try:
            pve = self.pve_factory(node_id)
            builder = self.builder_factory(pve, pve.discover_node_hostname(),
                                           lambda text: self._set_progress(run_id, text))
            builder.build(lab)
            built_facts = dict(builder.facts or {})
        except Exception as e:  # noqa: BLE001 - every failure ends the same way
            LOG.exception("lab run %s failed to build", run_id)
            with self.session_factory() as db:
                run = db.get(PracticeRun, run_id)
                run.state = "stopping"
                run.stop_reason = "failed"
                run.error = str(e)[:2000] or e.__class__.__name__
                run.progress = FRIENDLY_FAILURE
                db.commit()
            return

        with self.session_factory() as db:
            run = db.get(PracticeRun, run_id)
            now = self.now()
            run.ready_at = now
            if built_facts:
                run.facts = built_facts
            if run.stop_reason:
                # The student pressed Stop while it was starting.
                run.state = "stopping"
                run.progress = "Removing the lab"
            else:
                run.state = "running"
                run.expires_at = now + timedelta(minutes=run.minutes)
                run.progress = "Ready"
                record(db, user_id=run.user_id, verb=VERB_LAUNCHED, run=run)
            db.commit()

    def teardown_run(self, run_id: UUID) -> None:
        with self.session_factory() as db:
            run = db.get(PracticeRun, run_id)
            if run is None or run.state != "stopping":
                return
            vmids = [int(v) for v in (run.vmids or {}).values()]
            node_id = run.node_id

        problems: list[str] = []
        if vmids and node_id is not None:
            pve = self.pve_factory(node_id)
            builder = self.builder_factory(pve, pve.discover_node_hostname(), lambda text: None)
            problems = builder.destroy(vmids)
        if problems:
            # Keep the run (and so its bridge) until the VMs are really gone; try again next pass.
            LOG.warning("lab run %s: teardown not finished: %s", run_id, "; ".join(problems))
            with self.session_factory() as db:
                run = db.get(PracticeRun, run_id)
                run.error = ("teardown: " + "; ".join(problems))[:2000]
                db.commit()
            return

        with self.session_factory() as db:
            run = db.get(PracticeRun, run_id)
            now = self.now()
            failed = run.stop_reason in ("failed", "worker")
            run.state = "error" if failed else "stopped"
            run.stopped_at = now
            run.progress = FRIENDLY_FAILURE if failed else "Stopped"
            if run.ready_at is not None:
                seconds = int((now - run.ready_at).total_seconds())
                record(db, user_id=run.user_id, verb=VERB_TERMINATED, run=run,
                       result={"duration": f"PT{max(seconds, 0)}S",
                               "score": {"raw": run.score, "max": total_points(run_tasks(db, run))}},
                       extra={"reason": run.stop_reason or "student"})
                # The lab sensor's view of the run, read a little later (practice_profiles.SETTLE_S).
                practice_profiles.queue(db, run, now)
            db.commit()

    # -- leftovers --------------------------------------------------------------

    def reconcile_all(self) -> None:
        with self.session_factory() as db:
            node_ids = [n.id for n in db.query(ProxmoxNode).filter(ProxmoxNode.practice_labs.is_(True)).all()]
        for node_id in node_ids:
            try:
                self.reconcile_node(node_id)
            except Exception:  # noqa: BLE001
                LOG.exception("reconcile of practice server %s failed", node_id)

    def reconcile_node(self, node_id: UUID) -> list[int]:
        """Remove lab VMs (pr-*, in this server's bridge range) whose bridge holds no run."""
        with self.session_factory() as db:
            node = db.get(ProxmoxNode, node_id)
            numbers = {int(b[4:]) for b in node_bridges(node)}
            held = {int(b[4:]) for (b,) in db.query(PracticeRun.bridge)
                    .filter(PracticeRun.node_id == node_id, PracticeRun.state.in_(BUSY_STATES)).all() if b}
        pve = self.pve_factory(node_id)
        node_hostname = pve.discover_node_hostname()
        orphans = []
        for vm in pve.list_vms(node_hostname=node_hostname):
            vmid = int(vm["vmid"])
            number = bridge_of_vmid(vmid)
            if (vm.get("template") or number not in numbers or number in held
                    or not str(vm.get("name") or "").startswith(VM_NAME_PREFIX)):
                continue
            orphans.append(vmid)
        if orphans:
            LOG.warning("removing %d leftover lab VMs on %s: %s", len(orphans), node_id, orphans)
            builder = self.builder_factory(pve, node_hostname, lambda text: None)
            for problem in builder.destroy(orphans):
                LOG.warning("leftover: %s", problem)
        return orphans

    # -- loop -------------------------------------------------------------------

    def run_forever(self, interval_s: float = 3.0) -> None:
        recovered = self.recover_on_start()
        if recovered:
            LOG.warning("%d lab(s) were starting when the worker last stopped; removing them", recovered)
        while True:
            try:
                self.run_once()
            except Exception:  # noqa: BLE001 - a database blip must not end the worker
                LOG.exception("practice worker pass failed")
            time.sleep(interval_s)


def main() -> None:
    parser = argparse.ArgumentParser(description="ForgeRange Practice lab worker")
    parser.add_argument("--once", action="store_true", help="one pass, then exit")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    from app.db import SessionLocal
    from runtime.proxmox_client import ProxmoxClient

    from runtime.practice_templates import SYNC_EVERY_S

    worker = PracticeWorker(session_factory=SessionLocal, pve_factory=lambda node_id: ProxmoxClient(str(node_id)),
                            template_sync_every_s=None if args.once else SYNC_EVERY_S,
                            sensor_check_every_s=None if args.once else SENSOR_CHECK_S)
    if args.once:
        worker.recover_on_start()
        worker.run_once(wait=True)
        return
    worker.run_forever()


if __name__ == "__main__":
    main()
