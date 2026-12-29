"""Immutable rendered snapshots and their cryptographic integrity hash.

A snapshot is the complete frozen input needed to reproduce a document: issuer
brand, client, deployment, template schema/version, payload and computed money.
Once stored on an issued document it is never rewritten by template edits.
"""
from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from xml.sax.saxutils import escape
from datetime import date, datetime
from typing import Any, Optional

from docengine.domain.money import amount_to_words, convert, format_money


def _iso(value: Optional[datetime | date]) -> Optional[str]:
    if value is None:
        return None
    return value.isoformat()


def _number(value: Any) -> float:
    return float(value or 0)


def default_logo_svg(issuer_name: str = "Zymtaxis") -> str:
    """Inline SVG keeps historical documents independent of external assets."""
    initial = escape((issuer_name.strip()[:1] or "Z").upper())
    safe_name = escape(issuer_name, {'"': "&quot;"})
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" role="img" '
        f'aria-label="{safe_name}"><rect width="64" height="64" rx="12" fill="#0B0B0C"/>'
        '<path d="M14 15h36v8H31l19 18v8H14v-8h19L14 23z" fill="#D4AF37"/>'
        f'<text x="32" y="52" text-anchor="middle" font-family="Arial" font-size="12" '
        f'fill="#FFFFFF">{initial}</text></svg>'
    )


def hash_snapshot(snapshot: dict) -> str:
    """Canonical SHA-256 of a snapshot, excluding the hash field itself."""
    body = {k: v for k, v in snapshot.items() if k != "hash"}
    canonical = json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def verify_snapshot(snapshot: dict) -> bool:
    if not isinstance(snapshot, dict) or not snapshot.get("hash"):
        return False
    return snapshot["hash"] == hash_snapshot(snapshot)


class SnapshotService:
    @staticmethod
    def build(document, issuer, business, deployment, template) -> dict:
        currency = document.currency
        rate = _number(document.exchange_rate)
        amount_total = _number(document.amount_total)
        amount_usd = convert(amount_total, currency, "USD", rate)
        amount_ves = convert(amount_total, currency, "VES", rate)
        payload = deepcopy(document.payload_json or {})

        snapshot = {
            "schema_version": 1,
            "document": {
                "id": document.id,
                "correlative": document.correlative,
                "doc_type": document.doc_type,
                "status": document.status,
                "is_fiscal": bool(document.is_fiscal),
                "currency": currency,
                "exchange_rate": rate,
                "amount_total": amount_total,
                "issued_at": _iso(document.issued_at),
                "created_at": _iso(document.created_at),
            },
            "issuer": {
                "id": issuer.id,
                "name": issuer.name,
                "legal_rep": issuer.legal_rep,
                "tax_id": issuer.tax_id,
                "logo_url": issuer.logo_url,
                "logo_svg": default_logo_svg(issuer.name),
                "brand_palette": deepcopy(issuer.brand_palette_json or {}),
            },
            "business": None if business is None else {
                "id": business.id,
                "legal_name": business.legal_name,
                "trade_name": business.trade_name,
                "tax_id": business.tax_id,
                "contact_name": business.contact_name,
                "phone": business.phone,
                "email": business.email,
                "status": business.status,
            },
            "deployment": None if deployment is None else {
                "id": deployment.id,
                "product_name": deployment.product_name,
                "mode": deployment.mode,
                "setup_fee_usd": _number(deployment.setup_fee_usd),
                "monthly_fee_usd": _number(deployment.monthly_fee_usd),
                "billing_day": deployment.billing_day,
                "installed_at": _iso(deployment.installed_at),
                "status": deployment.status,
            },
            "template": {
                "id": template.id,
                "code": template.code,
                "version": template.version,
                "schema_json": deepcopy(template.schema_json or {}),
            },
            "payload": payload,
            "computed": {
                "amount_usd": amount_usd,
                "amount_ves": amount_ves,
                "formatted_total": format_money(amount_total, currency),
                "formatted_usd": format_money(amount_usd, "USD"),
                "formatted_ves": format_money(amount_ves, "VES"),
                "amount_words": amount_to_words(amount_total, currency),
                "exchange_rate_label": "REF. BCV: " + f"{rate:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") + " BS./USD",
            },
        }
        snapshot["hash"] = hash_snapshot(snapshot)
        return snapshot
