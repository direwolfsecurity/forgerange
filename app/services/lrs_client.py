from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict
import httpx


@dataclass(frozen=True)
class LRSConfig:
    base_url: str
    username: str  # LRSQL credential pair ID
    password: str  # LRSQL credential pair secret


class LRSClient:
    def __init__(self, cfg: LRSConfig):
        self.cfg = cfg

    async def post_statement(self, statement: Dict[str, Any]) -> str:
        """
        Sends a single xAPI statement.
        Returns statementId from the LRS (string UUID typically).
        """
        url = f"{self.cfg.base_url.rstrip('/')}/xapi/statements"

        headers = {
            "X-Experience-API-Version": "1.0.3",
            "Content-Type": "application/json",
        }

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                url,
                headers=headers,
                json=statement,
                auth=(self.cfg.username, self.cfg.password),
            )

        if resp.status_code >= 400:
            # Preserve LRS error detail verbatim for debugging (no inference)
            raise RuntimeError(f"LRS error {resp.status_code}: {resp.text}")

        data = resp.json()

        # Many LRS implementations return an array of IDs for POST /statements
        if isinstance(data, list) and len(data) == 1:
            return str(data[0])

        # Some may return a single ID or object; handle conservatively
        if isinstance(data, str):
            return data

        raise RuntimeError(f"Unexpected LRS response: {data}")
