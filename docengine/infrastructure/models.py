"""SQLAlchemy 2.0 persistence model.

The table names and columns mirror the requested ORM schema.  JSON columns hold
versioned template schemas, document payloads and immutable rendered snapshots.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class IssuerProfile(Base):
    __tablename__ = "issuer_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    legal_rep: Mapped[str] = mapped_column(String(160), nullable=False)
    tax_id: Mapped[str] = mapped_column(String(32), nullable=False)
    logo_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    brand_palette_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    businesses: Mapped[list["Business"]] = relationship(back_populates="issuer")
    documents: Mapped[list["Document"]] = relationship(back_populates="issuer")


class Business(Base):
    __tablename__ = "businesses"
    __table_args__ = (
        UniqueConstraint("issuer_id", "tax_id", name="uq_business_issuer_tax"),
        Index("ix_businesses_status", "status"),
        Index("ix_businesses_trade_name", "trade_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    issuer_id: Mapped[int] = mapped_column(ForeignKey("issuer_profiles.id"), nullable=False)
    legal_name: Mapped[str] = mapped_column(String(200), nullable=False)
    trade_name: Mapped[str] = mapped_column(String(200), nullable=False)
    tax_id: Mapped[str] = mapped_column(String(32), nullable=False)
    contact_name: Mapped[str] = mapped_column(String(200), default="")
    phone: Mapped[str] = mapped_column(String(80), default="")
    email: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    issuer: Mapped[IssuerProfile] = relationship(back_populates="businesses")
    deployments: Mapped[list["Deployment"]] = relationship(
        back_populates="business", cascade="all, delete-orphan"
    )
    documents: Mapped[list["Document"]] = relationship(back_populates="business")
    payments: Mapped[list["Payment"]] = relationship(back_populates="business")


class Deployment(Base):
    __tablename__ = "deployments"
    __table_args__ = (Index("ix_deployments_business", "business_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"), nullable=False)
    product_name: Mapped[str] = mapped_column(String(200), nullable=False)
    mode: Mapped[str] = mapped_column(String(20), nullable=False)
    setup_fee_usd: Mapped[float] = mapped_column(Numeric(14, 2), default=0, nullable=False)
    monthly_fee_usd: Mapped[float] = mapped_column(Numeric(14, 2), default=0, nullable=False)
    billing_day: Mapped[int] = mapped_column(Integer, nullable=False)
    installed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    api_key_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    last_heartbeat_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    app_version: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    health_status: Mapped[str] = mapped_column(String(20), default="unknown", server_default="unknown", nullable=False)

    business: Mapped[Business] = relationship(back_populates="deployments")
    documents: Mapped[list["Document"]] = relationship(back_populates="deployment")
    events: Mapped[list["DeploymentEvent"]] = relationship(
        back_populates="deployment", cascade="all, delete-orphan"
    )


class DeploymentEvent(Base):
    __tablename__ = "deployment_events"
    __table_args__ = (
        Index("ix_deployment_events_deployment", "deployment_id"),
        Index("ix_deployment_events_created_at", "created_at"),
        Index("ix_deployment_events_level", "level"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    deployment_id: Mapped[int] = mapped_column(ForeignKey("deployments.id"), nullable=False)
    level: Mapped[str] = mapped_column(String(20), nullable=False)
    event_type: Mapped[str] = mapped_column(String(120), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    deployment: Mapped[Deployment] = relationship(back_populates="events")


class DocumentTemplate(Base):
    __tablename__ = "document_templates"
    __table_args__ = (
        UniqueConstraint("code", "version", name="uq_template_code_version"),
        Index("ix_templates_code_active", "code", "is_active"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    schema_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    documents: Mapped[list["Document"]] = relationship(back_populates="template")


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint(
            "doc_type", "doc_year", "correlative_sequence",
            name="uq_document_type_year_sequence",
        ),
        Index("ix_documents_doc_type", "doc_type"),
        Index("ix_documents_status", "status"),
        Index("ix_documents_business", "business_id"),
        Index("ix_documents_issued_at", "issued_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    issuer_id: Mapped[int] = mapped_column(ForeignKey("issuer_profiles.id"), nullable=False)
    business_id: Mapped[Optional[int]] = mapped_column(ForeignKey("businesses.id"), nullable=True)
    deployment_id: Mapped[Optional[int]] = mapped_column(ForeignKey("deployments.id"), nullable=True)
    template_id: Mapped[int] = mapped_column(ForeignKey("document_templates.id"), nullable=False)
    correlative: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    doc_year: Mapped[int] = mapped_column(Integer, nullable=False)
    correlative_sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    doc_type: Mapped[str] = mapped_column(String(40), nullable=False)
    is_fiscal: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    exchange_rate: Mapped[float] = mapped_column(Numeric(18, 6), nullable=False)
    amount_total: Mapped[float] = mapped_column(Numeric(14, 2), default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="draft", nullable=False)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    rendered_snapshot_json: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    pdf_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    issued_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    issuer: Mapped[IssuerProfile] = relationship(back_populates="documents")
    business: Mapped[Optional[Business]] = relationship(back_populates="documents")
    deployment: Mapped[Optional[Deployment]] = relationship(back_populates="documents")
    template: Mapped[DocumentTemplate] = relationship(back_populates="documents")
    payments: Mapped[list["Payment"]] = relationship(back_populates="document")


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        Index("ix_payments_direction", "direction"),
        Index("ix_payments_business", "business_id"),
        Index("ix_payments_paid_at", "paid_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[Optional[int]] = mapped_column(ForeignKey("documents.id"), nullable=True)
    business_id: Mapped[Optional[int]] = mapped_column(ForeignKey("businesses.id"), nullable=True)
    direction: Mapped[str] = mapped_column(String(20), nullable=False)
    counterparty_name: Mapped[str] = mapped_column(String(200), nullable=False)
    method: Mapped[str] = mapped_column(String(120), nullable=False)
    reference: Mapped[str] = mapped_column(String(120), default="")
    amount_usd: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    amount_ves: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    paid_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    document: Mapped[Optional[Document]] = relationship(back_populates="payments")
    business: Mapped[Optional[Business]] = relationship(back_populates="payments")


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_entity", "entity_type", "entity_id"),
        Index("ix_audit_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    entity_type: Mapped[str] = mapped_column(String(60), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    diff_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
