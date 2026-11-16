from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from runtime.session_allocator import AllocationConflictError
from runtime.tests.fakes import FakeSessionRepository


def test_create_queued_session_defaults_to_queued_state():
    repo = FakeSessionRepository()
    experience_id = uuid4()
    participant_id = uuid4()
    node_id = uuid4()

    row = repo.create_queued_session(
        experience_id=experience_id, participant_id=participant_id, proxmox_node_id=node_id
    )

    assert row.state == "queued"
    assert row.started_at is None


def test_create_queued_session_rejects_duplicate_active_participant():
    repo = FakeSessionRepository()
    experience_id = uuid4()
    participant_id = uuid4()
    node_id = uuid4()

    repo.create_queued_session(
        experience_id=experience_id, participant_id=participant_id, proxmox_node_id=node_id
    )

    with pytest.raises(AllocationConflictError):
        repo.create_queued_session(
            experience_id=experience_id, participant_id=participant_id, proxmox_node_id=node_id
        )


def test_create_queued_session_allowed_after_prior_session_terminal():
    repo = FakeSessionRepository()
    experience_id = uuid4()
    participant_id = uuid4()
    node_id = uuid4()

    first = repo.create_queued_session(
        experience_id=experience_id, participant_id=participant_id, proxmox_node_id=node_id
    )
    repo.mark_error(first.id)

    # Repeat play: a terminal prior session must not block a new one — this
    # is exactly what the partial-unique-index fix (vs. the old full unique)
    # is for.
    second = repo.create_queued_session(
        experience_id=experience_id, participant_id=participant_id, proxmox_node_id=node_id
    )
    assert second.id != first.id


def test_claim_next_queued_returns_none_when_nothing_queued():
    repo = FakeSessionRepository()
    node_id = uuid4()

    assert repo.claim_next_queued(node_id) is None


def test_claim_next_queued_is_fifo():
    repo = FakeSessionRepository()
    node_id = uuid4()
    now = datetime.now(timezone.utc)

    first = repo.seed(state="queued", proxmox_node_id=node_id, created_at=now)
    repo.seed(state="queued", proxmox_node_id=node_id, created_at=now + timedelta(seconds=5))

    claimed = repo.claim_next_queued(node_id)

    assert claimed.id == first.id
    assert claimed.state == "starting"
    assert first.id in repo.claimed_at


def test_claim_next_queued_respects_per_node_cap():
    repo = FakeSessionRepository()
    node_id = uuid4()
    repo.max_concurrent_by_node[node_id] = 2

    repo.seed(state="starting", proxmox_node_id=node_id)
    repo.seed(state="running", proxmox_node_id=node_id)
    repo.seed(state="queued", proxmox_node_id=node_id)

    assert repo.claim_next_queued(node_id) is None


def test_claim_next_queued_only_considers_matching_node():
    repo = FakeSessionRepository()
    node_a = uuid4()
    node_b = uuid4()

    repo.seed(state="queued", proxmox_node_id=node_b)

    assert repo.claim_next_queued(node_a) is None


def test_count_ahead_in_queue():
    repo = FakeSessionRepository()
    node_id = uuid4()
    now = datetime.now(timezone.utc)

    repo.seed(state="queued", proxmox_node_id=node_id, created_at=now)
    repo.seed(state="queued", proxmox_node_id=node_id, created_at=now + timedelta(seconds=1))
    third_created_at = now + timedelta(seconds=2)

    assert repo.count_ahead_in_queue(node_id, third_created_at) == 2
    assert repo.count_ahead_in_queue(node_id, now) == 0
