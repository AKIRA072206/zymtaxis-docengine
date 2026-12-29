"""Pluggable A4 PDF adapters.

WeasyPrint is the preferred HTML/CSS adapter when the host has cairo/pango.
ReportLab is a pure-Python fallback so the same engine remains functional in
minimal containers and CI sandboxes.  ``auto`` tries WeasyPrint and falls back
without changing domain or persistence code.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from docengine.config import settings
from docengine.domain.money import format_money


class ReportLabPdfAdapter:
    name = "reportlab"

    def render(self, snapshot: dict, output_path: str) -> None:
        from reportlab.lib.colors import HexColor
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.utils import simpleSplit
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.pdfgen import canvas

        regular, bold = "Helvetica", "Helvetica-Bold"
        font_dir = Path("/usr/share/fonts/truetype/dejavu")
        regular_path = font_dir / "DejaVuSans.ttf"
        bold_path = font_dir / "DejaVuSans-Bold.ttf"
        if regular_path.exists() and bold_path.exists():
            try:
                pdfmetrics.registerFont(TTFont("DocEngineSans", str(regular_path)))
                pdfmetrics.registerFont(TTFont("DocEngineSans-Bold", str(bold_path)))
                regular, bold = "DocEngineSans", "DocEngineSans-Bold"
            except Exception:
                pass

        width, height = A4
        c = canvas.Canvas(output_path, pagesize=A4)
        c.setTitle(f"{snapshot['document']['correlative']} - Zymtaxis")
        obsidian = HexColor("#0B0B0C")
        gold = HexColor("#D4AF37")
        emerald = HexColor("#10B981")
        grey = HexColor("#5f6368")
        light = HexColor("#f4f4f4")
        margin = 42
        text_width = width - margin * 2
        y = height - 42

        def footer():
            c.setStrokeColor(HexColor("#d5d5d5"))
            c.line(margin, 40, width - margin, 40)
            c.setFont(regular, 7)
            c.setFillColor(grey)
            c.drawString(margin, 28, "DOCUMENTO NO FISCAL · CONTROL INTERNO")
            c.drawRightString(width - margin, 28, f"Plantilla {snapshot['template']['code']} v{snapshot['template']['version']} · {snapshot.get('hash', '')[:12]}")

        def new_page(continuation: bool = False):
            nonlocal y
            footer()
            c.showPage()
            y = height - 48
            c.setFillColor(obsidian)
            c.rect(0, height - 58, width, 58, fill=1, stroke=0)
            c.setFillColor(HexColor("#ffffff"))
            c.setFont(bold, 13)
            c.drawString(margin, height - 35, "ZYMTAXIS TECH SOLUTIONS")
            c.setFillColor(gold)
            c.setFont(regular, 8)
            c.drawRightString(width - margin, height - 35, f"{snapshot['document']['correlative']} (continuación)")
            y = height - 82

        def wrapped(text: str, x: float, y_pos: float, max_width: float, size: int = 9,
                    font: str = regular, color=obsidian, leading: int = 12) -> float:
            c.setFont(font, size)
            c.setFillColor(color)
            lines = simpleSplit(str(text or ""), font, size, max_width)
            for line in lines:
                if y_pos < 65:
                    new_page(True)
                    y_pos = y
                c.drawString(x, y_pos, line)
                y_pos -= leading
            return y_pos

        def heading(text: str):
            nonlocal y
            if y < 105:
                new_page(True)
            c.setFillColor(obsidian)
            c.setFont(bold, 10)
            c.drawString(margin, y, text.upper())
            c.setStrokeColor(gold)
            c.setLineWidth(1.5)
            c.line(margin, y - 5, width - margin, y - 5)
            y -= 20

        # Header band.
        c.setFillColor(obsidian)
        c.rect(0, height - 112, width, 112, fill=1, stroke=0)
        c.setFillColor(gold)
        c.rect(0, height - 117, width, 5, fill=1, stroke=0)
        c.setFillColor(HexColor("#ffffff"))
        c.setFont(bold, 22)
        c.drawString(margin, height - 55, "ZYMTAXIS")
        c.setFillColor(gold)
        c.setFont(regular, 9)
        c.drawString(margin, height - 72, "T E C H   S O L U T I O N S")
        c.setFillColor(HexColor("#ffffff"))
        c.setFont(bold, 14)
        title = {
            "receipt": "RECIBO DE PAGO", "certificate": "CONSTANCIA DE SERVICIOS",
            "quote": "COTIZACIÓN", "methodology": "METODOLOGÍA DE TRABAJO",
            "payout": "COMPROBANTE DE EGRESO",
        }.get(snapshot["document"]["doc_type"], "DOCUMENTO")
        c.drawRightString(width - margin, height - 50, title)
        c.setFont(regular, 8)
        c.drawRightString(width - margin, height - 68, "DOCUMENTO NO FISCAL")
        y = height - 145

        doc = snapshot["document"]
        payload = snapshot["payload"]
        computed = snapshot["computed"]
        issuer = snapshot["issuer"]
        c.setFont(regular, 9)
        c.setFillColor(obsidian)
        c.drawString(margin, y, f"Correlativo: {doc['correlative']}")
        c.drawCentredString(width / 2, y, f"Ciudad: {payload.get('city', '')}")
        c.drawRightString(width - margin, y, f"Fecha: {payload.get('issue_date', '')}")
        y -= 22
        c.setFont(regular, 8)
        c.setFillColor(grey)
        c.drawString(margin, y, f"Emisor: {issuer['name']} · RIF: {issuer['tax_id']} · Rep. {issuer['legal_rep']}")
        y -= 25

        heading("Emisor y destinatario")
        c.setFont(regular, 9)
        c.setFillColor(obsidian)
        counterparty = payload.get("counterparty_name") or (snapshot.get("business") or {}).get("trade_name", "—")
        counterparty_id = payload.get("counterparty_id") or (snapshot.get("business") or {}).get("tax_id", "—")
        y = wrapped(f"Recibí de /Contraparte: {counterparty}", margin, y, text_width, 9, regular, obsidian, 13)
        y = wrapped(f"C.I./RIF: {counterparty_id}", margin, y, text_width, 9, regular, obsidian, 13)
        if payload.get("destination"):
            y = wrapped(f"Destino: {payload['destination']}", margin, y, text_width, 9, regular, obsidian, 13)
        if snapshot.get("business"):
            y = wrapped(f"Negocio: {snapshot['business']['legal_name']} ({snapshot['business']['trade_name']})", margin, y, text_width, 9, regular, obsidian, 13)
        if snapshot.get("deployment"):
            dep = snapshot["deployment"]
            y = wrapped(f"Sistema: {dep['product_name']} · {dep['mode']} · Mensualidad ${dep['monthly_fee_usd']:.2f}", margin, y, text_width, 9, regular, obsidian, 13)
        y -= 8

        # Amount highlight box.
        if y < 190:
            new_page(True)
        box_height = 70
        c.setFillColor(obsidian)
        c.rect(margin, y - box_height + 12, text_width, box_height, fill=1, stroke=0)
        c.setFillColor(gold)
        c.rect(margin, y - box_height + 12, 5, box_height, fill=1, stroke=0)
        c.setFont(regular, 8)
        c.drawString(margin + 15, y - 2, "LA CANTIDAD DE")
        c.setFont(bold, 19)
        c.drawString(margin + 15, y - 24, computed["formatted_total"])
        c.setFont(regular, 8)
        c.setFillColor(HexColor("#eeeeee"))
        words = simpleSplit(computed["amount_words"], regular, 8, text_width - 30)
        wy = y - 40
        for line in words[:2]:
            c.drawString(margin + 15, wy, line)
            wy -= 10
        c.setFillColor(gold)
        c.drawString(margin + 15, y - box_height + 20, f"{computed['formatted_usd']}  ·  {computed['formatted_ves']}  ·  {computed['exchange_rate_label']}")
        y -= box_height + 10

        if doc["doc_type"] == "methodology":
            heading("Etapas de trabajo")
            for index, phase in enumerate(payload.get("phases", []), 1):
                if y < 90:
                    new_page(True)
                y = wrapped(f"{index}. {phase}", margin, y, text_width, 9, regular, obsidian, 13)
                y -= 3
            heading("Términos y condiciones del servicio")
            for index, clause in enumerate(payload.get("clauses", []), 1):
                if y < 90:
                    new_page(True)
                y = wrapped(f"{index}. {clause}", margin, y, text_width, 8, regular, obsidian, 11)
                y -= 3
        else:
            heading("Detalle del servicio")
            items = payload.get("items", [])
            if items:
                c.setFillColor(obsidian)
                c.rect(margin, y - 15, text_width, 18, fill=1, stroke=0)
                c.setFillColor(HexColor("#ffffff"))
                c.setFont(bold, 8)
                c.drawString(margin + 7, y - 9, "DESCRIPCION")
                c.drawRightString(width - margin - 7, y - 9, "MONTO")
                y -= 25
                for item in items:
                    description_lines = simpleSplit(item["description"], regular, 9, text_width - 125)
                    row_height = max(20, len(description_lines) * 12 + 8)
                    if y - row_height < 65:
                        new_page(True)
                    start_y = y
                    c.setFont(regular, 9)
                    c.setFillColor(obsidian)
                    for index, line in enumerate(description_lines):
                        c.drawString(margin + 7, start_y - index * 12, line)
                    amount = computed["formatted_total"] if len(items) == 1 else (
                        format_money(item["amount"], doc["currency"])
                    )
                    c.drawRightString(width - margin - 7, start_y, amount)
                    c.setStrokeColor(HexColor("#e2e2e2"))
                    c.line(margin, start_y - row_height + 4, width - margin, start_y - row_height + 4)
                    y = start_y - row_height
                c.setFillColor(light)
                c.rect(margin, y - 17, text_width, 20, fill=1, stroke=0)
                c.setFillColor(obsidian)
                c.setFont(bold, 9)
                c.drawString(margin + 7, y - 10, "TOTAL")
                c.drawRightString(width - margin - 7, y - 10, computed["formatted_total"])
                y -= 30
            else:
                y = wrapped(payload.get("notes") or "Sin líneas de detalle.", margin, y, text_width, 9)

        if payload.get("form_of_payment") or payload.get("reference"):
            heading("Forma de pago")
            y = wrapped(f"Método: {payload.get('form_of_payment') or '—'}    Referencia: {payload.get('reference') or '—'}", margin, y, text_width, 9)
        if payload.get("valid_until"):
            y = wrapped(f"Válida hasta: {payload['valid_until']}", margin, y - 5, text_width, 9, regular, grey)
        if payload.get("notes"):
            heading("Notas")
            y = wrapped(payload["notes"], margin, y, text_width, 8, regular, grey, 11)

        footer()
        c.save()


class WeasyPrintPdfAdapter:
    name = "weasyprint"

    def render(self, snapshot: dict, output_path: str) -> None:
        from weasyprint import HTML
        from .html_renderer import render_document_html

        HTML(string=render_document_html(snapshot), base_url=str(Path(__file__).parent)).write_pdf(output_path)


class AutoPdfAdapter:
    """Try the configured backend, with a safe fallback for minimal hosts."""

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
            # Missing system libraries are expected in some development
            # sandboxes; ReportLab keeps the MVP fully functional there.
            self.report.render(snapshot, output_path)


def get_pdf_adapter(backend: Optional[str] = None) -> AutoPdfAdapter:
    return AutoPdfAdapter(backend)
