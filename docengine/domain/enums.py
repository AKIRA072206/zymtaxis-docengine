"""Domain enumerations and Spanish labels used by the presentation layer.

Stored as their string ``value`` (VARCHAR) in the ORM layer rather than native
DB enums — this keeps migrations portable across SQLite and PostgreSQL.
"""
from __future__ import annotations

from enum import Enum


class DocType(str, Enum):
    RECEIPT = "receipt"
    CERTIFICATE = "certificate"
    QUOTE = "quote"
    METHODOLOGY = "methodology"
    PAYOUT = "payout"


class Currency(str, Enum):
    USD = "USD"
    VES = "VES"


class BusinessStatus(str, Enum):
    PROSPECT = "prospect"
    ACTIVE = "active"
    SUSPENDED = "suspended"


class DeploymentMode(str, Enum):
    HYBRID = "hybrid"
    LOCAL_LAN = "local_lan"
    CLOUD = "cloud"
    PWA = "pwa"
    APK = "apk"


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
    INBOUND = "inbound"
    OUTBOUND = "outbound"


DOC_TYPE_LABELS: dict[str, str] = {
    DocType.RECEIPT.value: "Recibo de pago",
    DocType.CERTIFICATE.value: "Constancia",
    DocType.QUOTE.value: "Cotización",
    DocType.METHODOLOGY.value: "Metodología",
    DocType.PAYOUT.value: "Egreso / Pago",
}

DOC_TYPE_PREFIX: dict[str, str] = {
    DocType.RECEIPT.value: "REC",
    DocType.CERTIFICATE.value: "CERT",
    DocType.QUOTE.value: "QUO",
    DocType.METHODOLOGY.value: "MET",
    DocType.PAYOUT.value: "PAY",
}

STATUS_LABELS: dict[str, str] = {
    "active": "Activo",
    "prospect": "Prospecto",
    "suspended": "Suspendido",
    "inactive": "Inactivo",
    "cancelled": "Cancelado",
    "draft": "Borrador",
    "issued": "Emitido",
    "paid": "Pagado",
    "pending": "Pendiente",
    "void": "Anulado",
    "unknown": "Desconocido",
    "online": "En línea",
    "offline": "Offline",
    "degraded": "Degradado",
}

MODE_LABELS: dict[str, str] = {
    "hybrid": "Híbrido",
    "local_lan": "Local LAN",
    "cloud": "Cloud",
    "pwa": "PWA",
    "apk": "APK",
}

DIRECTION_LABELS: dict[str, str] = {
    "inbound": "Ingreso",
    "outbound": "Egreso",
}

HEALTH_LABELS: dict[str, str] = {
    "online": "En línea",
    "offline": "Offline",
    "degraded": "Degradado",
    "unknown": "Desconocido",
}

LEVEL_LABELS: dict[str, str] = {
    "info": "Info",
    "warn": "Advertencia",
    "security": "Seguridad",
    "error": "Error",
}
