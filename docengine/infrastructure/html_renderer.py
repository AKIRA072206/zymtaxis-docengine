"""Jinja2 HTML renderer shared by browser previews and WeasyPrint."""
from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from docengine.domain.enums import DOC_TYPE_LABELS


environment = Environment(
    loader=FileSystemLoader(str(Path(__file__).parent / "html_templates")),
    autoescape=select_autoescape(["html", "xml"]),
)
environment.globals["labels"] = DOC_TYPE_LABELS


def render_document_html(snapshot: dict) -> str:
    # The footer wants the snapshot hash at the top level for convenience while
    # keeping the canonical hash calculation unchanged.
    view = dict(snapshot)
    view["document"] = dict(snapshot["document"])
    view["document"]["hash"] = snapshot.get("hash", "")
    return environment.get_template("document.html").render(s=view)
