"""Shared issuer branding helpers for HTML and PDF renderers."""
from __future__ import annotations

import re


_TECH_SOLUTIONS = re.compile(r"(?:^|\s+)tech\s+solutions\b.*$", re.IGNORECASE)


def brand_parts(issuer_name: str) -> tuple[str, str]:
    """Return a non-duplicated brand name and the standard subtitle.

    ``Zymtaxis Tech Solutions`` becomes ``ZYMTAXIS`` + ``TECH SOLUTIONS``;
    an issuer that does not include the suffix keeps its full name.
    """
    name = (issuer_name or "Zymtaxis").strip()
    match = _TECH_SOLUTIONS.search(name)
    if match:
        short = name[:match.start()].strip(" -|")
        if short:
            return short.upper(), "TECH SOLUTIONS"
        # If the issuer is literally named "Tech Solutions", repeating the
        # same phrase as the subtitle would duplicate the header.
        return name.upper(), ""
    return name.upper(), "TECH SOLUTIONS"
