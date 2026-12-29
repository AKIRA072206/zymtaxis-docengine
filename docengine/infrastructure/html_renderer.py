"""Jinja2 HTML renderer shared by browser previews and WeasyPrint."""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from docengine.domain.enums import DOC_TYPE_LABELS, MODE_LABELS
from docengine.domain.money import format_money

from .branding import brand_parts


environment = Environment(
    loader=FileSystemLoader(str(Path(__file__).parent / "html_templates")),
    autoescape=select_autoescape(["html", "xml"]),
)
environment.globals["labels"] = DOC_TYPE_LABELS


def _date_es(value) -> str:
    if value is None:
        return "—"
    if isinstance(value, (datetime, date)):
        return value.strftime("%d/%m/%Y")
    text = str(value)
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).strftime("%d/%m/%Y")
    except ValueError:
        return text


def _money_ve(value, currency: str = "USD") -> str:
    return format_money(float(value or 0), currency)


environment.filters["date_es"] = _date_es
environment.filters["money_ve"] = _money_ve
environment.filters["mode_label"] = lambda value: MODE_LABELS.get(value, value or "—")


_NUMBER_LABELS = {
    "receipt": "RECIBO N.º",
    "certificate": "CONSTANCIA N.º",
    "quote": "COTIZACIÓN N.º",
    "methodology": "METODOLOGÍA N.º",
    "payout": "EGRESO N.º",
}


def render_document_html(snapshot: dict) -> str:
    # Add presentation-only values without mutating the immutable snapshot.
    view = dict(snapshot)
    view["document"] = dict(snapshot["document"])
    view["document"]["hash"] = snapshot.get("hash", "")
    brand_name, brand_subtitle = brand_parts(snapshot["issuer"]["name"])
    view["brand_name"] = brand_name
    view["brand_subtitle"] = brand_subtitle
    view["number_label"] = _NUMBER_LABELS.get(snapshot["document"]["doc_type"], "DOCUMENTO N.º")
    if snapshot["document"]["currency"] == "USD":
        view["amount_primary"] = snapshot["computed"]["formatted_usd"]
        view["amount_secondary"] = snapshot["computed"]["formatted_ves"]
    else:
        view["amount_primary"] = snapshot["computed"]["formatted_ves"]
        view["amount_secondary"] = snapshot["computed"]["formatted_usd"]
    view["footer_note"] = snapshot["payload"].get("notes") or "Control interno"
    template_name = (
        "methodology.html"
        if snapshot["document"]["doc_type"] == "methodology"
        else "document.html"
    )
    return environment.get_template(template_name).render(s=view)
