"""Pydantic boundary schemas used by the web presentation layer."""
from __future__ import annotations

from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

from docengine.domain.enums import (
    BusinessStatus,
    Currency,
    DeploymentMode,
    DocType,
    PaymentDirection,
)


class LineItemInput(BaseModel):
    description: str = Field(min_length=1, max_length=300)
    amount: float = Field(ge=0)


class BusinessInput(BaseModel):
    issuer_id: int = Field(gt=0)
    legal_name: str = Field(min_length=2, max_length=200)
    trade_name: str = Field(min_length=2, max_length=200)
    tax_id: str = Field(min_length=5, max_length=32)
    contact_name: str = ""
    phone: str = ""
    email: str = ""
    status: BusinessStatus = BusinessStatus.ACTIVE
    notes: str = ""

    @field_validator("tax_id")
    @classmethod
    def normalize_tax_id(cls, value: str) -> str:
        return value.strip().upper().replace(" ", "")


class DeploymentInput(BaseModel):
    product_name: str = Field(min_length=2, max_length=200)
    mode: DeploymentMode = DeploymentMode.HYBRID
    setup_fee_usd: float = Field(default=0, ge=0)
    monthly_fee_usd: float = Field(default=0, ge=0)
    billing_day: int = Field(default=1, ge=1, le=31)
    installed_at: Optional[date] = None


class DocumentInput(BaseModel):
    issuer_id: int = Field(gt=0)
    business_id: Optional[int] = Field(default=None, gt=0)
    deployment_id: Optional[int] = Field(default=None, gt=0)
    template_id: Optional[int] = Field(default=None, gt=0)
    doc_type: DocType
    currency: Currency = Currency.USD
    exchange_rate: float = Field(gt=0)
    city: str = "San Felipe, Yaracuy"
    issue_date: date
    counterparty_name: str = ""
    counterparty_id: str = ""
    destination: str = ""
    form_of_payment: str = ""
    reference: str = ""
    notes: str = ""
    items: list[LineItemInput] = Field(default_factory=list)
    phases_text: str = ""
    clauses_text: str = ""
    valid_until: Optional[date] = None

    @field_validator("counterparty_id")
    @classmethod
    def normalize_counterparty_id(cls, value: str) -> str:
        return value.strip().upper().replace(" ", "")


class PaymentInput(BaseModel):
    document_id: Optional[int] = Field(default=None, gt=0)
    business_id: Optional[int] = Field(default=None, gt=0)
    direction: PaymentDirection
    counterparty_name: str = Field(default="", max_length=200)
    method: str = Field(min_length=2, max_length=120)
    reference: str = ""
    amount_usd: float = Field(ge=0)
    amount_ves: float = Field(ge=0)
    # Used only when registering a standalone payment without a document.
    exchange_rate: float = Field(default=940.77, gt=0)
    paid_at: Optional[date] = None


class TelemetryHeartbeatInput(BaseModel):
    app_version: str = Field(min_length=1, max_length=80)
    status: Optional[Literal["online", "offline", "degraded", "unknown"]] = None
    metadata: dict = Field(default_factory=dict)


class TelemetryLogInput(BaseModel):
    level: Literal["info", "warn", "security", "error"]
    event_type: str = Field(min_length=1, max_length=120)
    message: str = Field(min_length=1, max_length=2000)
    metadata: dict = Field(default_factory=dict)
