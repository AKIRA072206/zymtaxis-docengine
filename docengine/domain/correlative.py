"""Correlative (document number) domain service.

Format: ``{PREFIX}-{YEAR}-{SEQ:04d}``  e.g. ``REC-2026-0001``.
Uniqueness is enforced per document type + year by the repository/DB unique
constraint; this module is the pure generator/parser used everywhere so the
format can never drift between layers.
"""
from __future__ import annotations

import re
from typing import Optional

CORRELATIVE_RE = re.compile(r"^(?P<prefix>[A-Z]{2,6})-(?P<year>\d{4})-(?P<seq>\d{1,})$")


def build_correlative(prefix: str, year: int, sequence: int) -> str:
    return f"{prefix}-{year}-{sequence:04d}"


def parse_correlative(correlative: str) -> Optional[dict]:
    m = CORRELATIVE_RE.match(correlative or "")
    if not m:
        return None
    return {
        "prefix": m.group("prefix"),
        "year": int(m.group("year")),
        "sequence": int(m.group("seq")),
    }


def next_sequence(last_correlative: Optional[str]) -> int:
    """Return the next sequence number given the last issued correlative."""
    if not last_correlative:
        return 1
    parsed = parse_correlative(last_correlative)
    if not parsed:
        return 1
    return parsed["sequence"] + 1


def is_valid(correlative: str) -> bool:
    return CORRELATIVE_RE.match(correlative or "") is not None
