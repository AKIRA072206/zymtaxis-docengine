"""Application ports (interfaces) kept independent of infrastructure."""
from __future__ import annotations

from typing import Protocol


class PdfAdapter(Protocol):
    """Renders an immutable document snapshot to an A4 PDF file."""

    def render(self, snapshot: dict, output_path: str) -> None:
        ...
