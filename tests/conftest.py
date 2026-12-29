from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from docengine.application.schemas import DocumentInput, LineItemInput
from docengine.domain.enums import Currency, DocType
from docengine.infrastructure.models import Base
from docengine.infrastructure.repositories import Repository
from docengine.infrastructure.templates import template_definitions


@pytest.fixture()
def session():
    engine = create_engine(
        "sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as db:
        yield db
    engine.dispose()


@pytest.fixture()
def repo(session):
    return Repository(session)


@pytest.fixture()
def issuer(repo, session):
    obj = repo.create_issuer(
        name="Zymtaxis Tech Solutions", legal_rep="Jesús Perdomo", tax_id="V-29699003-5",
        brand_palette_json={"gold": "#D4AF37"}, is_active=True,
    )
    for definition in template_definitions():
        repo.create_template(**definition)
    session.commit()
    return obj


@pytest.fixture()
def business(repo, session, issuer):
    obj = repo.create_business(
        issuer_id=issuer.id, legal_name="Omar Enrique Perez", trade_name="Ferretodo Perez",
        tax_id="V-15964646-3", contact_name="Omar", phone="+58 414-0000000",
        email="omar@example.com", status="active", notes="",
    )
    session.commit()
    return obj


@pytest.fixture()
def deployment(repo, session, business):
    obj = repo.create_deployment(
        business_id=business.id, product_name="Viveres App", mode="hybrid",
        setup_fee_usd=50, monthly_fee_usd=20, billing_day=18,
        installed_at=date(2026, 11, 18), status="active",
    )
    session.commit()
    return obj


def make_document_input(issuer, business, deployment=None, **overrides) -> DocumentInput:
    values = {
        "issuer_id": issuer.id,
        "business_id": business.id,
        "deployment_id": deployment.id if deployment else None,
        "doc_type": DocType.RECEIPT,
        "currency": Currency.USD,
        "exchange_rate": 940.77,
        "city": "San Felipe, Yaracuy",
        "issue_date": date(2026, 12, 28),
        "counterparty_name": "Omar Enrique Perez",
        "counterparty_id": "V-15964646-3",
        "form_of_payment": "Transferencia",
        "reference": "TEST-001",
        "items": [LineItemInput(description="Instalación Viveres App", amount=50),
                  LineItemInput(description="Prorrateo", amount=9.68)],
    }
    values.update(overrides)
    return DocumentInput(**values)
