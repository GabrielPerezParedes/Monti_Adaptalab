"""Role-based filter for resolution fragments."""
from __future__ import annotations

from typing import Any


def filter_hits_for_role(hits: list[dict[str, Any]], role: str | None) -> list[dict[str, Any]]:
    """Students must not receive resolution bodies; omit those hits entirely."""
    if role in {'teacher', 'admin'}:
        return hits
    # student, anonymous, None → no resolutions
    return [h for h in hits if h.get('fragment_type') != 'resolution']
