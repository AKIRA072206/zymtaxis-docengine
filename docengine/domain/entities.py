"""Framework-independent domain entities.

These dataclasses describe the invariants of the model.  SQLAlchemy models in
``infrastructure.models`` are persistence representations; application services
validate incoming data with the Pydantic schemas in ``application.schemas`` and
then persist through repositories.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

from .enums import (
    BusinessStatus,
    Currency,
    DeploymentMode,
    DeploymentStatus,
    DocType,
    DocumentStatus,
    PaymentDirection,
)
from .validators import validate_email, validate_rif


@dataclass
class IssuerProfile:
    name: str
    legal_rep: str
    tax_id: str
    logo_url: Optional[str] = None
    brand_palette_json: dict[str, Any] = field(default_factory=dict)
    is_active: bool = True
    id: Optional[int] = None

    def validate(self) -> None:
        if not self.name.strip():
            raise ValueError("El emisor requiere un nombre.")
        if not validate_rif(self.tax_id):
            raise ValueError(f"RIF del emisor inválido: {self.tax_id}")


@dataclass
class Business:
    issuer_id: int
    legal_name: str
    trade_name: str
    tax_id: str
    contact_name: str = ""
    phone: str = ""
    email: str = ""
    status: BusinessStatus = BusinessStatus.ACTIVE
    notes: str = ""
    id: Optional[int] = None
    created_at: Optional[datetime] = None

    def validate(self) -> None:
        if not self.legal_name.strip() or not self.trade_name.strip():
            raise ValueError("El negocio requiere razón social y nombre comercial.")
        if not validate_rif(self.tax_id):
            raise ValueError(f"RIF del negocio inválido: {self.tax_id}")
        if self.email and not validate_email(self.email):
            raise ValueError("El correo electrónico no es válido.")


@dataclass
class Deployment:
    business_id: int
    product_name: str
    mode: DeploymentMode
    setup_fee_usd: float = 0.0
    monthly_fee_usd: float = 0.0
    billing_day: int = 1
    installed_at: Optional[datetime] = None
    status: DeploymentStatus = DeploymentStatus.ACTIVE
    id: Optional[int] = None

    def validate(self) -> None:
        if not self.product_name.strip():
            raise ValueError("El despliegue requiere un producto.")
        if self.setup_fee_usd < 0 or self.monthly_fee_usd < 0:
            raise ValueError("Las cuotas no pueden ser negativas.")
        if not 1 <= self.billing_day <= 31:
            raise ValueError("El día de facturación debe estar entre 1 y 31.")


@dataclass
class DocumentTemplate:
    code: DocType
    version: int
    schema_json: dict[str, Any]
    is_active: bool = True
    id: Optional[int] = None

    def validate(self) -> None:
        if self.version < 1:
            raise ValueError("La versión de plantilla debe ser positiva.")
        required = {"fields", "sections"}
        if not required.issubset(self.schema_json):
            raise ValueError("schema_json debe incluir fields y sections.")


@dataclass
class Document:
    issuer_id: int
    template_id: int
    doc_type: DocType
    currency: Currency
    exchange_rate: float
    amount_total: float
    payload_json: dict[str, Any]
    business_id: Optional[int] = None
    deployment_id: Optional[int] = None
    correlative: Optional[str] = None
    is_fiscal: bool = False
    status: DocumentStatus = DocumentStatus.DRAFT
    rendered_snapshot_json: Optional[dict[str, Any]] = None
    pdf_path: Optional[str] = None
    issued_at: Optional[datetime] = None
    id: Optional[int] = None

    def validate(self) -> None:
        if self.exchange_rate <= 0:
            raise ValueError("La tasa de cambio debe ser mayor que cero.")
        if self.amount_total < 0:
            raise ValueError("El monto no puede ser negativo.")
        if self.doc_type == DocType.PAYOUT and self.business_id is not None:
            raise ValueError("Los egresos no se asocian a la cartera de clientes.")
        if self.doc_type != DocType.PAYOUT and self.business_id is None:
            raise ValueError("Este documento requiere un negocio cliente.")


@dataclass
class Payment:
    direction: PaymentDirection
    counterparty_name: str
    method: str
    reference: str
    amount_usd: float
    amount_ves: float
    document_id: Optional[int] = None
    business_id: Optional[int] = None
    paid_at: Optional[datetime] = None
    id: Optional[int] = None

    def validate(self) -> None:
        if not self.counterparty_name.strip():
            raise ValueError("El contraparte es obligatorio.")
        if self.amount_usd < 0 or self.amount_ves < 0:
            raise ValueError("Los montos del pago no pueden ser negativos.")
        if self.direction == PaymentDirection.INBOUND and self.business_id is None:
            raise ValueError("Un ingreso debe estar asociado a un negocio.")
        if self.direction == PaymentDirection.OUTBOUND and self.business_id is not None:
            raise ValueError("Un egreso no debe asociarse a un cliente.")
