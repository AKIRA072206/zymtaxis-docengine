"""Repository layer: all SQLAlchemy query construction lives here."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from .models import (
    AuditLog,
    Business,
    Deployment,
    DeploymentEvent,
    Document,
    DocumentTemplate,
    IssuerProfile,
    Payment,
    User,
)


class Repository:
    def __init__(self, session: Session):
        self.session = session

    # ---- issuers ---------------------------------------------------------
    def list_issuers(self, active_only: bool = False) -> list[IssuerProfile]:
        stmt = select(IssuerProfile).order_by(IssuerProfile.name)
        if active_only:
            stmt = stmt.where(IssuerProfile.is_active.is_(True))
        return list(self.session.scalars(stmt).all())

    def get_issuer(self, issuer_id: int) -> Optional[IssuerProfile]:
        return self.session.get(IssuerProfile, issuer_id)

    def count_issuers(self) -> int:
        return int(self.session.scalar(select(func.count(IssuerProfile.id))) or 0)

    def create_issuer(self, **data: Any) -> IssuerProfile:
        obj = IssuerProfile(**data)
        self.session.add(obj)
        self.session.flush()
        return obj

    # ---- businesses ------------------------------------------------------
    def _business_options(self):
        return (
            selectinload(Business.deployments),
            selectinload(Business.documents),
            selectinload(Business.payments),
        )

    def list_businesses(
        self, search: Optional[str] = None, status: Optional[str] = None
    ) -> list[Business]:
        stmt = select(Business).options(*self._business_options()).order_by(Business.trade_name)
        if search:
            term = f"%{search.strip()}%"
            stmt = stmt.where(
                Business.trade_name.ilike(term)
                | Business.legal_name.ilike(term)
                | Business.tax_id.ilike(term)
                | Business.contact_name.ilike(term)
            )
        if status:
            stmt = stmt.where(Business.status == status)
        return list(self.session.scalars(stmt).all())

    def get_business(self, business_id: int) -> Optional[Business]:
        stmt = (
            select(Business)
            .options(*self._business_options())
            .where(Business.id == business_id)
        )
        return self.session.scalar(stmt)

    def create_business(self, **data: Any) -> Business:
        obj = Business(**data)
        self.session.add(obj)
        self.session.flush()
        return obj

    # ---- deployments -----------------------------------------------------
    def list_deployments(self, business_id: Optional[int] = None) -> list[Deployment]:
        stmt = select(Deployment).order_by(Deployment.id.desc())
        if business_id is not None:
            stmt = stmt.where(Deployment.business_id == business_id)
        return list(self.session.scalars(stmt).all())

    def get_deployment(self, deployment_id: int) -> Optional[Deployment]:
        return self.session.get(Deployment, deployment_id)

    def create_deployment(self, **data: Any) -> Deployment:
        obj = Deployment(**data)
        self.session.add(obj)
        self.session.flush()
        return obj

    def get_deployment_by_api_key_hash(self, key_hash: str) -> Optional[Deployment]:
        stmt = select(Deployment).where(Deployment.api_key_hash == key_hash)
        return self.session.scalar(stmt)

    def list_deployments_with_business(self) -> list[Deployment]:
        stmt = select(Deployment).options(joinedload(Deployment.business)).order_by(Deployment.id)
        return list(self.session.scalars(stmt).all())

    def create_deployment_event(self, **data: Any) -> DeploymentEvent:
        obj = DeploymentEvent(**data)
        self.session.add(obj)
        self.session.flush()
        return obj

    def list_deployment_events(
        self, deployment_id: Optional[int] = None, level: Optional[str] = None,
        limit: int = 100,
    ) -> list[DeploymentEvent]:
        stmt = select(DeploymentEvent).options(joinedload(DeploymentEvent.deployment)).order_by(
            DeploymentEvent.created_at.desc(), DeploymentEvent.id.desc()
        )
        if deployment_id is not None:
            stmt = stmt.where(DeploymentEvent.deployment_id == deployment_id)
        if level:
            stmt = stmt.where(DeploymentEvent.level == level)
        return list(self.session.scalars(stmt.limit(limit)).all())

    # ---- templates -------------------------------------------------------
    def list_templates(self, code: Optional[str] = None, active_only: bool = False) -> list[DocumentTemplate]:
        stmt = select(DocumentTemplate).order_by(DocumentTemplate.code, DocumentTemplate.version.desc())
        if code:
            stmt = stmt.where(DocumentTemplate.code == code)
        if active_only:
            stmt = stmt.where(DocumentTemplate.is_active.is_(True))
        return list(self.session.scalars(stmt).all())

    def get_template(self, template_id: int) -> Optional[DocumentTemplate]:
        return self.session.get(DocumentTemplate, template_id)

    def get_active_template(self, code: str) -> Optional[DocumentTemplate]:
        stmt = (
            select(DocumentTemplate)
            .where(DocumentTemplate.code == code, DocumentTemplate.is_active.is_(True))
            .order_by(DocumentTemplate.version.desc())
            .limit(1)
        )
        return self.session.scalar(stmt)

    def create_template(self, **data: Any) -> DocumentTemplate:
        obj = DocumentTemplate(**data)
        self.session.add(obj)
        self.session.flush()
        return obj

    # ---- documents -------------------------------------------------------
    def _document_options(self):
        return (
            joinedload(Document.issuer),
            joinedload(Document.business),
            joinedload(Document.deployment),
            joinedload(Document.template),
        )

    def get_document(self, document_id: int) -> Optional[Document]:
        stmt = select(Document).options(*self._document_options()).where(Document.id == document_id)
        return self.session.scalar(stmt)

    def list_documents(
        self, business_id: Optional[int] = None, doc_type: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> list[Document]:
        stmt = select(Document).options(*self._document_options()).order_by(Document.id.desc())
        if business_id is not None:
            stmt = stmt.where(Document.business_id == business_id)
        if doc_type:
            stmt = stmt.where(Document.doc_type == doc_type)
        if limit:
            stmt = stmt.limit(limit)
        return list(self.session.scalars(stmt).all())

    def next_correlative(self, doc_type: str, year: int) -> int:
        stmt = select(func.max(Document.correlative_sequence)).where(
            Document.doc_type == doc_type, Document.doc_year == year
        )
        return int(self.session.scalar(stmt) or 0) + 1

    def create_document(self, **data: Any) -> Document:
        obj = Document(**data)
        self.session.add(obj)
        self.session.flush()
        return obj

    # ---- payments --------------------------------------------------------
    def _payment_options(self):
        return (joinedload(Payment.document), joinedload(Payment.business))

    def get_payment(self, payment_id: int) -> Optional[Payment]:
        stmt = select(Payment).options(*self._payment_options()).where(Payment.id == payment_id)
        return self.session.scalar(stmt)

    def list_payments(
        self, business_id: Optional[int] = None, direction: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> list[Payment]:
        stmt = select(Payment).options(*self._payment_options()).order_by(Payment.id.desc())
        if business_id is not None:
            stmt = stmt.where(Payment.business_id == business_id)
        if direction:
            stmt = stmt.where(Payment.direction == direction)
        if limit:
            stmt = stmt.limit(limit)
        return list(self.session.scalars(stmt).all())

    def create_payment(self, **data: Any) -> Payment:
        obj = Payment(**data)
        self.session.add(obj)
        self.session.flush()
        return obj

    # ---- users -----------------------------------------------------------
    def get_user(self, user_id: int) -> Optional[User]:
        return self.session.get(User, user_id)

    def get_user_by_username(self, username: str) -> Optional[User]:
        stmt = select(User).where(User.username == username)
        return self.session.scalar(stmt)

    def count_users(self) -> int:
        return int(self.session.scalar(select(func.count(User.id))) or 0)

    def create_user(self, **data: Any) -> User:
        obj = User(**data)
        self.session.add(obj)
        self.session.flush()
        return obj

    # ---- audit -----------------------------------------------------------
    def add_audit(self, entity_type: str, entity_id: Any, action: str, diff: Optional[dict] = None) -> AuditLog:
        obj = AuditLog(
            entity_type=entity_type,
            entity_id=str(entity_id),
            action=action,
            diff_json=diff or {},
        )
        self.session.add(obj)
        self.session.flush()
        return obj

    def list_audit(self, limit: int = 100) -> list[AuditLog]:
        stmt = select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)
        return list(self.session.scalars(stmt).all())
