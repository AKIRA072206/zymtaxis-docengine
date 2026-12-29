"""Translate HTML forms into validated Pydantic input schemas."""
from __future__ import annotations

import re
from datetime import date
from typing import Any, Mapping, Optional

from docengine.config import settings
from docengine.domain.clock import local_today
from docengine.application.schemas import (
    BusinessInput,
    DeploymentInput,
    DocumentInput,
    LineItemInput,
    PaymentInput,
)
from docengine.domain.enums import (
    BusinessStatus,
    Currency,
    DeploymentMode,
    DocType,
    PaymentDirection,
)


def parse_float(value: Any, default: float = 0.0) -> float:
    if value is None or str(value).strip() == "":
        return default
    text = str(value).strip().replace("$", "").replace("Bs.", "").strip()
    # Accept both 1,234.56 and Venezuelan 1.234,56 notation.
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")
    return float(text)


def optional_int(value: Any) -> Optional[int]:
    if value is None or str(value).strip() == "":
        return None
    return int(value)


def optional_date(value: Any) -> Optional[date]:
    if value is None or str(value).strip() == "":
        return None
    return date.fromisoformat(str(value))


def _text(form: Mapping, key: str, default: str = "") -> str:
    return str(form.get(key, default) or "").strip()


def document_from_form(form: Mapping) -> DocumentInput:
    items: list[LineItemInput] = []
    indexes = sorted({
        int(match.group(1))
        for key in form.keys()
        if (match := re.match(r"^item_description_(\d+)$", str(key)))
    })
    for index in indexes:
        description = _text(form, f"item_description_{index}")
        raw_amount = form.get(f"item_amount_{index}", form.get(f"item_amount_usd_{index}", ""))
        if description or str(raw_amount or "").strip():
            items.append(LineItemInput(description=description or "Detalle", amount=parse_float(raw_amount)))

    return DocumentInput(
        issuer_id=int(_text(form, "issuer_id") or 0),
        business_id=optional_int(form.get("business_id")),
        deployment_id=optional_int(form.get("deployment_id")),
        template_id=optional_int(form.get("template_id")),
        doc_type=DocType(_text(form, "doc_type", DocType.RECEIPT.value)),
        currency=Currency(_text(form, "currency", Currency.USD.value)),
        exchange_rate=parse_float(form.get("exchange_rate"), 940.77),
        city=_text(form, "city", "San Felipe, Yaracuy"),
        issue_date=optional_date(form.get("issue_date")) or local_today(settings.app_timezone),
        counterparty_name=_text(form, "counterparty_name"),
        counterparty_id=_text(form, "counterparty_id"),
        destination=_text(form, "destination"),
        form_of_payment=_text(form, "form_of_payment"),
        reference=_text(form, "reference"),
        notes=_text(form, "notes"),
        items=items,
        phases_text=_text(form, "phases_text"),
        clauses_text=_text(form, "clauses_text"),
        valid_until=optional_date(form.get("valid_until")),
    )


def business_from_form(form: Mapping) -> tuple[BusinessInput, Optional[DeploymentInput]]:
    business = BusinessInput(
        issuer_id=int(_text(form, "issuer_id") or 0),
        legal_name=_text(form, "legal_name"),
        trade_name=_text(form, "trade_name"),
        tax_id=_text(form, "tax_id"),
        contact_name=_text(form, "contact_name"),
        phone=_text(form, "phone"),
        email=_text(form, "email"),
        status=BusinessStatus(_text(form, "status", BusinessStatus.ACTIVE.value)),
        notes=_text(form, "notes"),
    )
    product = _text(form, "product_name")
    deployment = None
    if product:
        deployment = DeploymentInput(
            product_name=product,
            mode=DeploymentMode(_text(form, "mode", DeploymentMode.HYBRID.value)),
            setup_fee_usd=parse_float(form.get("setup_fee_usd")),
            monthly_fee_usd=parse_float(form.get("monthly_fee_usd")),
            billing_day=int(_text(form, "billing_day") or 1),
            installed_at=optional_date(form.get("installed_at")),
        )
    return business, deployment


def deployment_from_form(form: Mapping) -> DeploymentInput:
    return DeploymentInput(
        product_name=_text(form, "product_name"),
        mode=DeploymentMode(_text(form, "mode", DeploymentMode.HYBRID.value)),
        setup_fee_usd=parse_float(form.get("setup_fee_usd")),
        monthly_fee_usd=parse_float(form.get("monthly_fee_usd")),
        billing_day=int(_text(form, "billing_day") or 1),
        installed_at=optional_date(form.get("installed_at")),
    )


def payment_from_form(form: Mapping) -> PaymentInput:
    return PaymentInput(
        document_id=optional_int(form.get("document_id")),
        business_id=optional_int(form.get("business_id")),
        direction=PaymentDirection(_text(form, "direction", PaymentDirection.INBOUND.value)),
        counterparty_name=_text(form, "counterparty_name"),
        method=_text(form, "method"),
        reference=_text(form, "reference"),
        amount_usd=parse_float(form.get("amount_usd")),
        amount_ves=parse_float(form.get("amount_ves")),
        exchange_rate=parse_float(form.get("exchange_rate"), 940.77),
        paid_at=optional_date(form.get("paid_at")) or local_today(settings.app_timezone),
    )
