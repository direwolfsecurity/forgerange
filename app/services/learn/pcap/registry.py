"""Every scenario ForgeRange can build. A pack can only name one of these."""

from __future__ import annotations

import random

from .arp import ARP
from .scenarios import Generated, Scenario, ScenarioError, resolve_options

SCENARIOS: dict[str, Scenario] = {
    ARP.key: ARP,
}


def get(key: str) -> Scenario:
    scenario = SCENARIOS.get(key)
    if scenario is None:
        raise ScenarioError(f"no scenario {key!r} (this ForgeRange has: {', '.join(sorted(SCENARIOS))})")
    return scenario


def generate(key: str, options: dict | None, seed: int) -> Generated:
    """One try's capture and facts. The same seed always gives the same ones."""
    scenario = get(key)
    rng = random.Random(seed)
    resolved = resolve_options(scenario, options, rng)
    frames, facts = scenario.build(rng, resolved)
    return Generated(frames=frames, facts=facts, options=resolved)
