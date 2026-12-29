"""Domain enumerations.

Stored as their string ``value`` (VARCHAR) in the ORM layer rather than native
DB enums — this keeps migrations trivially portable across SQLite and
PostgreSQL and avoids the classic "enum change requires migration" breakage.
"""
from __future__ import annotations

from enum import Enum


class DocType(str, Enum):
    RECEIPT = "receipt"          # Recibo de pago (no fiscal)
    CERTIFICATE = "certificate"  # Constancia de servicios
    QUOTE = "quote"              # Cotización
    METHODOLOGY = "methodology"  # Metodología / términos
    PAYOUT = "payout"            # Egreso a colaborador / contratista


class Currency(str, Enum):
    USD = "USD"
    VES = "VES"


class BusinessStatus(str, Enum):
    PROSPECT = "prospect"
    ACTIVE = "active"
    SUSPENDED = "suspended"


class DeploymentMode(str, Enum):
    HYBRID = "hybrid"        # Instancia híbrida (nube + local)
    LOCAL_LAN = "local_lan"  # Red local / LAN
    CLOUD = "cloud"          # 100% nube
    PWA = "pwa"              # Progressive Web App
    APK = "apk"              # Android (APK)


class DeploymentStatus(str, Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    CANCELLED = "cancelled"


class DocumentStatus(str, Enum):
    DRAFT = "draft"
    ISSUED = "issued"
    PAID = "paid"
    PENDING = "pending"
    VOID = "void"


class PaymentDirection(str, Enum):
    INBOUND = "inbound"    # Cobro a cliente
    OUTBOUND = "outbound"  # Pago a colaborador / contratista


# Human-readable labels for the UI.
DOC_TYPE_LABELS: dict[str, str] = {
    DocType.RECEIPT.value: "Recibo de pago",
    DocType.CERTIFICATE.value: "Constancia",
    DocType.QUOTE.value: "Cotización",
    DocType.METHODOLOGY.value: "Metodología",
    DocType.PAYOUT.value: "Egreso / Pago",
}

# Correlative prefix per document type.
DOC_TYPE_PREFIX: dict[str, str] = {
    DocType.RECEIPT.value: "REC",
    DocType.CERTIFICATE.value: "CERT",
    DocType.QUOTE.value: "QUO",
    DocType.METHODOLOGY.value: "MET",
    DocType.PAYOUT.value: "PAY",
}
