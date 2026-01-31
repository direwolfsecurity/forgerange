from uuid import uuid4
from sqlalchemy import text


def test_frameworks_facet_write_enables_measurable(actor_with_write):
    """
    Writing at least one framework via the authoring write endpoint
    must enable measurability on the read-side validation.
    """

    actor = actor_with_write

    # ------------------------------------------------------------
    # Arrange: create framework row directly (no ORM exists)
    # ------------------------------------------------------------
    framework_id = uuid4()

    actor.db.execute(
        text(
            """
            INSERT INTO forgerange.frameworks (id, key, name, type)
            VALUES (:id, :key, :name, :type)
            """
        ),
        {
            "id": framework_id,
            "key": "mitre.attack",
            "name": "MITRE ATT&CK",
            "type": "mitre",
        },
    )
    actor.db.commit()

    # ------------------------------------------------------------
    # Create experience via API
    # ------------------------------------------------------------
    res = actor.post(
        "/api/experiences",
        json={
            "name": "Framework Test Experience",
            "description": "Testing frameworks facet write",
            "mode": "learn",
        },
    )
    assert res.status_code == 201
    exp_id = res.json()["id"]

    # ------------------------------------------------------------
    # Assert: not measurable before write
    # ------------------------------------------------------------
    res = actor.get(f"/api/read/experiences/{exp_id}/validation")
    assert res.status_code == 200
    assert res.json()["can_enter"]["measurable"] is False

    # ------------------------------------------------------------
    # Act: write frameworks facet
    # ------------------------------------------------------------
    res = actor.put(
        f"/api/authoring/{exp_id}/facets/frameworks",
        json={
            "frameworks": [
                {
                    "framework_id": str(framework_id),
                    "is_primary": True,
                    "notes": "Primary interpretation framework",
                }
            ]
        },
    )
    assert res.status_code == 204

    # ------------------------------------------------------------
    # Assert: now measurable
    # ------------------------------------------------------------
    res = actor.get(f"/api/read/experiences/{exp_id}/validation")
    assert res.status_code == 200
    assert res.json()["can_enter"]["measurable"] is True
