# Opt-in: send one claim-shaped statement to the REAL LRS and confirm it is
# accepted. Skipped unless FORGERANGE_LRS_SMOKE=1, because it writes a
# statement to the Analytics node. Uses a throwaway participant and session
# id that exist nowhere in the platform.

import asyncio
import os
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app.services import evidence_ingest
from app.services.anchor_play import VERB_ATTEMPTED, anchor_object_iri

pytestmark = pytest.mark.skipif(
    os.getenv("FORGERANGE_LRS_SMOKE") != "1",
    reason="set FORGERANGE_LRS_SMOKE=1 to write one statement to the real LRS",
)


def test_lrs_accepts_a_claim_statement():
    statement = {
        "actor": {
            "objectType": "Agent",
            "account": {"homePage": "https://forgerange.local", "name": str(uuid4())},
        },
        "verb": {"id": VERB_ATTEMPTED, "display": {"en-US": "attempted"}},
        "object": {
            "id": anchor_object_iri(uuid4(), "smoke"),
            "objectType": "Activity",
        },
        "context": {"extensions": {
            "https://forgerange.local/extensions/source": "player_claim_smoke",
        }},
        "result": {"success": False},
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    statement_id = asyncio.run(evidence_ingest.make_lrs_client().post_statement(statement))
    assert statement_id
    print("LRS statement id:", statement_id)
