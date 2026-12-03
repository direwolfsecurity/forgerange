"""Scoring a flash card attempt. Pure functions."""

from __future__ import annotations

ANSWERS = {"known", "again"}


def score(answers: dict[str, str], card_ids: list[str]) -> dict:
    """seen = cards answered, known = cards marked known, score = known out
    of all cards (0-100), done = every card answered."""
    valid = {cid: a for cid, a in answers.items() if cid in set(card_ids) and a in ANSWERS}
    total = len(card_ids)
    known = sum(1 for a in valid.values() if a == "known")
    return {
        "answers": valid,
        "total": total,
        "seen": len(valid),
        "known": known,
        "score": round(100 * known / total) if total else 0,
        "done": total > 0 and len(valid) == total,
    }
