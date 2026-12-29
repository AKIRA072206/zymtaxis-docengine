"""Pluggable A4 PDF adapters.

WeasyPrint is preferred when cairo/pango are available. ReportLab provides a
pure-Python fallback with the same obsidian/gold visual language as the HTML
templates. Both adapters consume the immutable document snapshot.
"""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Optional

from docengine.config import settings
from docengine.domain.enums import MODE_LABELS
from docengine.domain.money import format_money

from .branding import brand_parts


_NUMBER_LABELS = {
    "receipt": "RECIBO N.º",
    "certificate": "CONSTANCIA N.º",
    "quote": "COTIZACIÓN N.º",
    "methodology": "METODOLOGÍA N.º",
    "payout": "EGRESO N.º",
}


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


class _ReportLabBuilder:
    def __init__(self, snapshot: dict, output_path: str):
        from reportlab.lib.colors import HexColor
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.utils import simpleSplit
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.pdfgen import canvas

        self.snapshot = snapshot
        self.HexColor = HexColor
        self.simpleSplit = simpleSplit
        self.pdfmetrics = pdfmetrics
        self.width, self.height = A4
        self.margin = 42
        self.content_width = self.width - self.margin * 2
        self.c = canvas.Canvas(output_path, pagesize=A4)
        self.c.setTitle(f"{snapshot['document']['correlative']} - Zymtaxis")
        self.c.setAuthor(snapshot["issuer"]["name"])
        self.obsidian = HexColor("#0B0B0C")
        self.gold = HexColor("#D4AF37")
        self.cream = HexColor("#FDF6DC")
        self.grey = HexColor("#666666")
        self.light_line = HexColor("#D8D8D8")
        self.regular, self.bold = "Helvetica", "Helvetica-Bold"
        font_dir = Path("/usr/share/fonts/truetype/dejavu")
        regular_path = font_dir / "DejaVuSans.ttf"
        bold_path = font_dir / "DejaVuSans-Bold.ttf"
        if regular_path.exists() and bold_path.exists():
            try:
                pdfmetrics.registerFont(TTFont("DocEngineSans", str(regular_path)))
                pdfmetrics.registerFont(TTFont("DocEngineSans-Bold", str(bold_path)))
                self.regular, self.bold = "DocEngineSans", "DocEngineSans-Bold"
            except Exception:
                pass
        self.brand_name, self.brand_subtitle = brand_parts(snapshot["issuer"]["name"])
        self.y = self.height - 145

    def header(self) -> float:
        c, w, h, m = self.c, self.width, self.height, self.margin
        c.setFillColor(self.obsidian)
        c.rect(0, h - 120, w, 120, fill=1, stroke=0)
        c.setFillColor(self.gold)
        c.rect(0, h - 125, w, 5, fill=1, stroke=0)
        # Circular gold/black issuer mark.
        c.setFillColor(self.gold)
        c.circle(m + 22, h - 55, 22, fill=1, stroke=0)
        c.setFillColor(self.obsidian)
        c.circle(m + 22, h - 55, 18, fill=1, stroke=0)
        c.setFillColor(self.gold)
        c.setFont(self.bold, 20)
        c.drawCentredString(m + 22, h - 62, self.snapshot["issuer"]["name"][:1].upper() or "Z")
        c.setFillColor(self.HexColor("#FFFFFF"))
        c.setFont(self.bold, 18)
        c.drawString(m + 55, h - 49, self.brand_name)
        c.setFillColor(self.gold)
        c.setFont(self.regular, 8)
        c.drawString(m + 55, h - 67, self.brand_subtitle)
        title = {
            "receipt": "RECIBO DE PAGO", "certificate": "CONSTANCIA DE SERVICIOS",
            "quote": "COTIZACIÓN", "methodology": "METODOLOGÍA DE TRABAJO",
            "payout": "COMPROBANTE DE EGRESO",
        }.get(self.snapshot["document"]["doc_type"], "DOCUMENTO")
        c.setFillColor(self.HexColor("#FFFFFF"))
        c.setFont(self.bold, 13)
        c.drawRightString(w - m, h - 43, title)
        c.setFillColor(self.gold)
        c.setFont(self.regular, 8)
        c.drawRightString(w - m, h - 61, "DOCUMENTO NO FISCAL")
        c.setFillColor(self.HexColor("#EEEEEE"))
        c.setFont(self.regular, 7)
        issuer = self.snapshot["issuer"]
        c.drawRightString(w - m, h - 79, f"RIF: {issuer['tax_id']} | Representante: {issuer['legal_rep']}")
        return h - 145

    def footer(self) -> None:
        c, w, m = self.c, self.width, self.margin
        payload = self.snapshot["payload"]
        note = payload.get("notes") or "Control interno"
        c.setStrokeColor(self.light_line)
        c.line(m, 40, w - m, 40)
        c.setFillColor(self.grey)
        c.setFont(self.regular, 7)
        lines = self.simpleSplit(f"DOCUMENTO NO FISCAL - {note}", self.regular, 7, self.content_width)
        y = 28
        for line in lines[-2:]:
            c.drawCentredString(w / 2, y, line)
            y -= 9

    def new_page(self) -> None:
        self.footer()
        self.c.showPage()
        self.y = self.header()

    def ensure(self, space: float) -> None:
        if self.y - space < 55:
            self.new_page()

    def wrapped(self, text: str, x: float, y: float, width: float, size: int = 9,
                font: Optional[str] = None, color=None, leading: int = 12) -> float:
        font = font or self.regular
        color = color or self.obsidian
        self.c.setFont(font, size)
        self.c.setFillColor(color)
        for line in self.simpleSplit(str(text or ""), font, size, width):
            if y < 60:
                self.new_page()
                y = self.y
            self.c.drawString(x, y, line)
            y -= leading
        return y

    def heading(self, text: str, y: float) -> float:
        self.ensure(35)
        self.c.setFillColor(self.obsidian)
        self.c.setFont(self.bold, 10)
        self.c.drawString(self.margin, y, text.upper())
        self.c.setStrokeColor(self.gold)
        self.c.setLineWidth(1.2)
        self.c.line(self.margin, y - 5, self.width - self.margin, y - 5)
        return y - 20

    def meta(self, y: float) -> float:
        self.ensure(48)
        c = self.c
        c.setStrokeColor(self.light_line)
        c.rect(self.margin, y - 34, self.content_width, 34, fill=0, stroke=1)
        doc = self.snapshot["document"]
        payload = self.snapshot["payload"]
        columns = [
            (_NUMBER_LABELS.get(doc["doc_type"], "DOCUMENTO N.º"), doc["correlative"]),
            ("CIUDAD", payload.get("city", "")),
            ("FECHA", _date_es(payload.get("issue_date"))),
        ]
        widths = [0.40, 0.30, 0.30]
        x = self.margin
        for (label, value), fraction in zip(columns, widths):
            c.setFillColor(self.grey)
            c.setFont(self.regular, 7)
            c.drawString(x + 8, y - 11, label)
            c.setFillColor(self.obsidian)
            c.setFont(self.bold, 8)
            c.drawString(x + 8, y - 25, str(value))
            x += self.content_width * fraction
        return y - 48

    def details(self, y: float) -> float:
        doc = self.snapshot["document"]
        payload = self.snapshot["payload"]
        business = self.snapshot.get("business")
        deployment = self.snapshot.get("deployment")
        name = payload.get("counterparty_name") or (business or {}).get("trade_name", "—")
        if business and business.get("trade_name") and business["trade_name"] != name:
            name = f"{name} ({business['trade_name']})"
        label = "Recibí de:" if doc["doc_type"] in {"receipt", "payout"} else "Cliente:"
        lines = [(label, name), ("C.I./RIF:", payload.get("counterparty_id") or (business or {}).get("tax_id", "—"))]
        if payload.get("destination"):
            lines.append(("Destino:", payload["destination"]))
        if deployment:
            lines.append(("Sistema:", f"{deployment['product_name']} · {MODE_LABELS.get(deployment['mode'], deployment['mode'])}"))
        for label_text, value in lines:
            self.ensure(16)
            y = self.wrapped(f"{label_text} {value}", self.margin, y, self.content_width, 9, leading=13)
        return y - 8

    def amount(self, y: float) -> float:
        self.ensure(105)
        computed = self.snapshot["computed"]
        doc = self.snapshot["document"]
        if doc["currency"] == "USD":
            pair = f"{computed['formatted_usd']} / {computed['formatted_ves']}"
        else:
            pair = f"{computed['formatted_ves']} / {computed['formatted_usd']}"
        box_height = 88
        c = self.c
        c.setFillColor(self.cream)
        c.setStrokeColor(self.gold)
        c.setLineWidth(1)
        c.rect(self.margin, y - box_height, self.content_width, box_height, fill=1, stroke=1)
        c.setFillColor(self.HexColor("#8A6D12"))
        c.setFont(self.bold, 8)
        c.drawString(self.margin + 14, y - 16, "LA CANTIDAD DE")
        pair_size = 17 if self.pdfmetrics.stringWidth(pair, self.bold, 17) <= self.content_width - 28 else 13
        c.setFillColor(self.obsidian)
        c.setFont(self.bold, pair_size)
        c.drawString(self.margin + 14, y - 39, pair)
        words = f"{computed['amount_words']} ({computed['exchange_rate_label']})"
        c.setFillColor(self.HexColor("#373127"))
        c.setFont(self.regular, 8)
        line_y = y - 57
        for line in self.simpleSplit(words, self.regular, 8, self.content_width - 28)[:2]:
            c.drawString(self.margin + 14, line_y, line)
            line_y -= 10
        return y - box_height - 14

    def items(self, y: float) -> float:
        payload = self.snapshot["payload"]
        items = payload.get("items", [])
        if not items:
            return y
        y = self.heading("Detalle del servicio", y)
        doc = self.snapshot["document"]
        for item in items:
            lines = self.simpleSplit(item["description"], self.regular, 9, self.content_width - 125)
            row_height = max(22, len(lines) * 12 + 8)
            self.ensure(row_height)
            start = self.y
            c = self.c
            c.setStrokeColor(self.light_line)
            c.rect(self.margin, start - row_height, self.content_width, row_height, fill=0, stroke=1)
            c.setFillColor(self.obsidian)
            c.setFont(self.regular, 9)
            for index, line in enumerate(lines):
                c.drawString(self.margin + 8, start - 14 - index * 12, line)
            amount = format_money(item["amount"], doc["currency"])
            c.drawRightString(self.width - self.margin - 8, start - 14, amount)
            self.y = start - row_height
        return self.y - 10

    def payment(self, y: float) -> float:
        payload = self.snapshot["payload"]
        if not payload.get("form_of_payment") and not payload.get("reference"):
            return y
        self.ensure(55)
        c = self.c
        c.setStrokeColor(self.light_line)
        c.rect(self.margin, y - 43, self.content_width, 43, fill=0, stroke=1)
        midpoint = self.margin + self.content_width * 0.58
        c.setFillColor(self.grey)
        c.setFont(self.regular, 7)
        c.drawString(self.margin + 9, y - 13, "FORMA DE PAGO:")
        c.drawString(midpoint + 9, y - 13, "REFERENCIA:")
        c.setFillColor(self.obsidian)
        c.setFont(self.regular, 8)
        method_lines = self.simpleSplit(payload.get("form_of_payment") or "—", self.regular, 8, self.content_width * 0.52)
        reference_lines = self.simpleSplit(payload.get("reference") or "—", self.regular, 8, self.content_width * 0.38)
        for index, line in enumerate(method_lines[:2]):
            c.drawString(self.margin + 9, y - 27 - index * 9, line)
        for index, line in enumerate(reference_lines[:2]):
            c.drawString(midpoint + 9, y - 27 - index * 9, line)
        return y - 55

    def methodology(self, y: float) -> float:
        payload = self.snapshot["payload"]
        y = self.heading("Etapas de trabajo", y)
        for index, phase in enumerate(payload.get("phases", []), 1):
            y = self.wrapped(f"{index}. {phase}", self.margin, y, self.content_width, 9, leading=13)
            y -= 4
        y = self.heading("Términos y condiciones del servicio", y)
        for index, clause in enumerate(payload.get("clauses", []), 1):
            y = self.wrapped(f"{index}. {clause}", self.margin, y, self.content_width, 8, leading=11)
            y -= 4
        return y

    def render(self) -> None:
        self.y = self.header()
        self.y = self.meta(self.y)
        self.y = self.details(self.y)
        if self.snapshot["document"]["doc_type"] == "methodology":
            self.y = self.methodology(self.y)
        else:
            self.y = self.amount(self.y)
            self.y = self.items(self.y)
            self.y = self.payment(self.y)
            if self.snapshot["payload"].get("valid_until"):
                self.y = self.wrapped(
                    f"Válida hasta: {_date_es(self.snapshot['payload']['valid_until'])}",
                    self.margin, self.y - 4, self.content_width, 8, color=self.grey,
                )
        self.footer()
        self.c.save()


class ReportLabPdfAdapter:
    name = "reportlab"

    def render(self, snapshot: dict, output_path: str) -> None:
        _ReportLabBuilder(snapshot, output_path).render()


class WeasyPrintPdfAdapter:
    name = "weasyprint"

    def render(self, snapshot: dict, output_path: str) -> None:
        from weasyprint import HTML
        from .html_renderer import render_document_html

        HTML(string=render_document_html(snapshot), base_url=str(Path(__file__).parent)).write_pdf(output_path)


class AutoPdfAdapter:
    def __init__(self, backend: Optional[str] = None):
        self.backend = backend or settings.pdf_backend
        self._weasy: Optional[WeasyPrintPdfAdapter] = None
        self._report: Optional[ReportLabPdfAdapter] = None

    @property
    def report(self) -> ReportLabPdfAdapter:
        if self._report is None:
            self._report = ReportLabPdfAdapter()
        return self._report

    @property
    def weasy(self) -> WeasyPrintPdfAdapter:
        if self._weasy is None:
            self._weasy = WeasyPrintPdfAdapter()
        return self._weasy

    def render(self, snapshot: dict, output_path: str) -> None:
        if self.backend == "reportlab":
            self.report.render(snapshot, output_path)
            return
        if self.backend == "weasyprint":
            self.weasy.render(snapshot, output_path)
            return
        try:
            self.weasy.render(snapshot, output_path)
        except Exception:
            self.report.render(snapshot, output_path)


def get_pdf_adapter(backend: Optional[str] = None) -> AutoPdfAdapter:
    return AutoPdfAdapter(backend)
