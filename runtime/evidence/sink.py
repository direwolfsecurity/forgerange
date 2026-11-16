from __future__ import annotations

from typing import Protocol

import httpx


class EvidenceSink(Protocol):
    def emit(self, statement: dict) -> None:
        ...


class HttpEvidenceSink:
    """
    POSTs an xAPI statement to the existing, already-tested
    POST /api/evidence/xapi route (app/routes/evidence.py), which forwards to
    the LRS, records an EvidenceRecord, and runs anchor awarding.

    Real service-to-service auth against that admin-gated route is not solved
    here — auth_headers is supplied by the caller (e.g. a service JWT once
    one exists). This class only shapes and sends the request.
    """

    def __init__(
        self,
        *,
        api_base_url: str,
        auth_headers: dict | None = None,
        timeout_s: float = 15.0,
    ):
        self.api_base_url = api_base_url.rstrip("/")
        self.auth_headers = auth_headers or {}
        self.timeout_s = timeout_s

    def emit(self, statement: dict) -> None:
        url = f"{self.api_base_url}/api/evidence/xapi"
        resp = httpx.post(
            url,
            json=statement,
            headers=self.auth_headers,
            timeout=self.timeout_s,
        )
        if resp.status_code >= 400:
            raise RuntimeError(
                f"Evidence sink POST {url} failed: HTTP {resp.status_code} - "
                f"{resp.text}"
            )
