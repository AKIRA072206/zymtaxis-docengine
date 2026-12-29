"""Operational financial rules for the CRM portfolio.

Payment state is derived, never stored separately, so it cannot drift from the
underlying documents and payments:
  al_dia  -> no open inbound documents
  pendiente -> open documents, none older than 30 days
  vencido -> at least one open inbound document older than 30 days
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any

from docengine.domain.clock import local_today
from docengine.domain.money import ves_to_usd


def number(value: Any) -> float:
    return float(value or 0)


def _date(value: Any) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return None


def document_amount_usd(document) -> float:
    if document.currency == "USD":
        return number(document.amount_total)
    return ves_to_usd(number(document.amount_total), number(document.exchange_rate))


def business_summary(
    business, today: date | None = None, timezone_name: str = "America/Caracas"
) -> dict:
    today = today or local_today(timezone_name)
    documents = list(business.documents or [])
    payments = list(business.payments or [])
    collected = sum(number(p.amount_usd) for p in payments if p.direction == "inbound")

    open_documents = [
        d for d in documents
        if d.doc_type != "payout" and d.status in {"issued", "pending"}
    ]
    pending = sum(document_amount_usd(d) for d in open_documents)
    overdue = sum(
        document_amount_usd(d) for d in open_documents
        if (_date(d.issued_at) or _date(d.created_at) or today) < today - timedelta(days=30)
    )
    if pending <= 0:
        payment_state = "al_dia"
    elif overdue > 0:
        payment_state = "vencido"
    else:
        payment_state = "pendiente"

    last_document = None
    emitted_documents = [d for d in documents if d.status != "draft"]
    if emitted_documents:
        last_document = max(
            emitted_documents,
            key=lambda d: (_date(d.issued_at) or _date(d.created_at) or date.min, d.id or 0),
        )
    monthly_fees = sum(
        number(d.monthly_fee_usd) for d in (business.deployments or [])
        if d.status == "active"
    )
    return {
        "collected_usd": round(collected, 2),
        "pending_usd": round(pending, 2),
        "overdue_usd": round(overdue, 2),
        "monthly_fees_usd": round(monthly_fees, 2),
        "payment_state": payment_state,
        "last_document": last_document,
        "open_document_count": len(open_documents),
    }


PAYMENT_STATE_LABELS = {
    "al_dia": "Al día",
    "pendiente": "Pendiente",
    "vencido": "Vencido",
}
