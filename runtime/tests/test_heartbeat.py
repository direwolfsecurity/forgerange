# Service heartbeats: how the admin page knows the node health loop, the
# session worker and the reconciler are actually running. No DB, no real
# threads' timing luck: the writer is a fake and the interval is tiny.

import threading
from datetime import datetime, timedelta, timezone

from runtime.heartbeat import STALE_AFTER_BEATS, Heartbeat, service_state

NOW = datetime(2026, 11, 24, 12, 0, 0, tzinfo=timezone.utc)


def test_no_row_means_never_started():
    assert service_state(None, 15, NOW) == "never"


def test_recent_beat_is_alive():
    assert service_state(NOW - timedelta(seconds=10), 15, NOW) == "alive"


def test_alive_until_several_beats_are_missed():
    edge = 15 * STALE_AFTER_BEATS
    assert service_state(NOW - timedelta(seconds=edge), 15, NOW) == "alive"
    assert service_state(NOW - timedelta(seconds=edge + 1), 15, NOW) == "stale"


def test_naive_timestamps_are_treated_as_utc():
    assert service_state(datetime(2026, 11, 24, 11, 59, 55), 15, NOW) == "alive"


class FakeWriter:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail
        self.two = threading.Event()

    def __call__(self, service, interval_s, started_at, host, pid, detail):
        if self.fail:
            raise RuntimeError("db down")
        self.calls.append((service, interval_s, dict(detail)))
        if len(self.calls) >= 2:
            self.two.set()


def test_beat_writes_service_interval_and_detail():
    w = FakeWriter()
    hb = Heartbeat("session_worker", 15, writer=w)
    hb.set_detail(busy=True)
    hb.beat()
    assert w.calls == [("session_worker", 15, {"busy": True})]


def test_a_failing_write_never_raises_into_the_service():
    hb = Heartbeat("reconciler", 15, writer=FakeWriter(fail=True))
    hb.beat()  # a heartbeat problem must not take the worker down


def test_background_thread_beats_repeatedly_and_stops():
    w = FakeWriter()
    hb = Heartbeat("node_health", 0.01, writer=w)
    hb.start()
    assert w.two.wait(timeout=2), "thread did not beat twice"
    hb.stop()
    n = len(w.calls)
    threading.Event().wait(0.05)
    assert len(w.calls) == n  # stopped
