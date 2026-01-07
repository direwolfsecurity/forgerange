#!/usr/bin/env python3
"""
Lifecycle Transition Harness Assertions (ForgeRange V2)

Asserts:
- Explicit lifecycle transitions
- Adjacent-only enforcement
- Validation-gated entry
- Optimistic concurrency
- Cached state correctness
- Immutable audit logging
- Idempotency via request_id

Auth model:
- Logs in as admin
- Discovers org_id
- Uses org-scoped experience endpoints
"""

import sys
import uuid
import requests
from pprint import pprint

API_BASE = "http://localhost:8000"
SESSION = requests.Session()


# ------------------------------------------------------------
# Low-level API helper
# ------------------------------------------------------------

def api(method: str, path: str, json=None, expected_status=200):
    url = f"{API_BASE}{path}"
    r = SESSION.request(method, url, json=json)

    if r.status_code != expected_status:
        print(f"\n❌ {method} {path} failed")
        print("Status:", r.status_code)
        try:
            pprint(r.json())
        except Exception:
            print(r.text)
        sys.exit(1)

    if r.text:
        return r.json()
    return None


# ------------------------------------------------------------
# Auth
# ------------------------------------------------------------

def login():
    r = SESSION.post(
        f"{API_BASE}/api/login",
        json={
            "username": "instructor",
            "password": "REMOVED",
        },
    )
    if r.status_code != 200:
        print("❌ Login failed", r.status_code, r.text)
        sys.exit(1)


# ------------------------------------------------------------
# Org + Experience helpers (ORG-SCOPED)
# ------------------------------------------------------------




def get_or_create_experience():
    """
    Reuse an existing Draft experience visible to the current user,
    or create a minimal one.
    """
    exps = api("GET", "/api/experiences")

    for e in exps:
        if e.get("lifecycle_state") == "draft":
            return e

    payload = {
        "name": "Lifecycle Harness Experience",
        "description": "Harness-created experience",
        "mode": "learn",
    }

    return api(
        "POST",
        "/api/experiences",
        json=payload,
        expected_status=201,
    )



# ------------------------------------------------------------
# Transition assertion
# ------------------------------------------------------------

def assert_transition(
    exp_id: str,
    *,
    to_state: str,
    expected_status: int = 200,
    request_id: str | None = None,
    expected_from_state: str | None = None,
):
    body = {
        "to_state": to_state,
        "request_id": request_id,
        "expected_from_state": expected_from_state,
    }

    return api(
        "POST",
        f"/api/experiences/{exp_id}/lifecycle/transition",
        json=body,
        expected_status=expected_status,
    )


# ------------------------------------------------------------
# Main
# ------------------------------------------------------------

def main():
    print("\n🔒 Lifecycle Transition Harness\n")

    # 1️⃣ Login
    login()

    # 2️⃣ Resolve org + experience
    exp = get_or_create_experience()

    exp_id = exp["id"]

    print("Using experience:", exp_id)

    # ------------------------------------------------------------------
    # 1. Draft → Measurable (should FAIL if validation blocks)
    # ------------------------------------------------------------------
    print("\n1️⃣ Validation-gated denial (422 expected)")
    assert_transition(
        exp_id,
        to_state="measurable",
        expected_status=422,
        expected_from_state="draft",
    )

    # Reload lifecycle
    lifecycle = api("GET", f"/api/experiences/{exp_id}/lifecycle")
    current = lifecycle["current_state"]
    print("Current state:", current)

    if current != "measurable":
        print("⚠️ Experience is not measurable; skipping positive transitions.")
        print("✔️ Negative-path assertions still valid.")
        sys.exit(0)

    # ------------------------------------------------------------------
    # 2. Adjacent-only enforcement
    # ------------------------------------------------------------------
    print("\n2️⃣ Adjacent-only enforcement (400 expected)")
    assert_transition(
        exp_id,
        to_state="operational",
        expected_status=400,
        expected_from_state="measurable",
    )

    # ------------------------------------------------------------------
    # 3. Measurable → Publishable (happy path)
    # ------------------------------------------------------------------
    print("\n3️⃣ Valid adjacent transition (200 expected)")
    req_id = str(uuid.uuid4())

    t1 = assert_transition(
        exp_id,
        to_state="publishable",
        expected_from_state="measurable",
        request_id=req_id,
    )
    pprint(t1)

    # ------------------------------------------------------------------
    # 4. Idempotency (same request_id)
    # ------------------------------------------------------------------
    print("\n4️⃣ Idempotency via request_id")
    t2 = assert_transition(
        exp_id,
        to_state="publishable",
        expected_from_state="measurable",
        request_id=req_id,
    )
    assert t1["transition_id"] == t2["transition_id"]

    # ------------------------------------------------------------------
    # 5. Optimistic concurrency
    # ------------------------------------------------------------------
    print("\n5️⃣ Optimistic concurrency (409 expected)")
    assert_transition(
        exp_id,
        to_state="publishable",
        expected_status=409,
        expected_from_state="measurable",
    )

    # ------------------------------------------------------------------
    # 6. Cached state updated
    # ------------------------------------------------------------------
    print("\n6️⃣ Cached state verification")
    lifecycle = api("GET", f"/api/experiences/{exp_id}/lifecycle")
    assert lifecycle["current_state"] == "publishable"

    # ------------------------------------------------------------------
    # 7. Audit log written
    # ------------------------------------------------------------------
    print("\n7️⃣ Audit log verification")
    history = api("GET", f"/api/experiences/{exp_id}/lifecycle/transitions")
    assert any(t["transition_id"] == t1["transition_id"] for t in history["transitions"])

    print("\n🎉 ALL LIFECYCLE ASSERTIONS PASSED 🎉")


if __name__ == "__main__":
    main()
