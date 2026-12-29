"""Local calendar clock used by operational rules.

The deployment timezone is explicit so UTC rollover does not change a document
year or a payment due date in the user's local business day.
"""
from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo


def local_today(timezone_name: str = "America/Caracas") -> date:
    return datetime.now(ZoneInfo(timezone_name)).date()
