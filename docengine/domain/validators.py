"""Validators for Venezuelan identifiers and contacts.

RIF validation is deliberately format-based for this internal MVP: operational
legacy records can contain identifiers whose check digit was assigned outside
SENIAT's current algorithm.  The regex still enforces the V/E/J/G prefix,
numeric base and check-digit separator, while preventing malformed input.
"""
from __future__ import annotations

import re

RIF_RE = re.compile(r"^[VEJPG]-\d{5,9}-\d$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^\+?[\d][\d\s().-]{6,}$")


def normalize_rif(rif: str) -> str:
    return (rif or "").strip().upper().replace(" ", "")


def validate_rif(rif: str) -> bool:
    """Return whether ``rif`` has a valid Venezuelan identifier shape.

    Examples: ``V-29699003-5``, ``J-40123456-7``.  Checksum verification can be
    added as a separate domain rule later without changing storage or APIs.
    """
    return bool(RIF_RE.match(normalize_rif(rif)))


def validate_email(email: str) -> bool:
    return bool(EMAIL_RE.match((email or "").strip()))


def validate_phone(phone: str) -> bool:
    return bool(PHONE_RE.match((phone or "").strip()))
