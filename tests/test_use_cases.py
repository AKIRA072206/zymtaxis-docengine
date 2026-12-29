from datetime import date

import pytest

from docengine.application.financials import business_summary
from docengine.application.schemas import LineItemInput, PaymentInput
from docengine.application.use_cases import (
    CreateDocumentDraftUseCase,
    IssueDocumentUseCase,
    RegisterPaymentUseCase,
    UseCaseError,
)
from docengine.domain.enums import Currency, DocType, PaymentDirection
from docengine.infrastructure.pdf_adapters import ReportLabPdfAdapter

from conftest import make_document_input


def test_correlative_sequences_and_automatic_totals(repo, session, issuer, business, deployment):
    use_case = CreateDocumentDraftUseCase(session, repo)
    first = use_case.execute(make_document_input(issuer, business, deployment))
    second = use_case.execute(make_document_input(issuer, business, deployment))
    assert first.correlative == "REC-2026-0001"
    assert second.correlative == "REC-2026-0002"
    assert float(first.amount_total) == 59.68
    assert first.payload_json["amount_usd"] == 59.68
    assert first.payload_json["amount_ves"] == 56145.15


def test_issue_and_inbound_payment_update_financial_summary(
    repo, session, issuer, business, deployment, tmp_path
):
    document = CreateDocumentDraftUseCase(session, repo).execute(
        make_document_input(issuer, business, deployment)
    )
    IssueDocumentUseCase(session, repo, ReportLabPdfAdapter(), str(tmp_path)).execute(document.id)
    payment = RegisterPaymentUseCase(session, repo).execute(PaymentInput(
        document_id=document.id, direction=PaymentDirection.INBOUND,
        counterparty_name="Omar Enrique Perez", method="Transferencia", reference="TEST-PAY",
        amount_usd=59.68, amount_ves=56145.15, paid_at=date(2026, 12, 28),
    ))
    assert payment.direction == "inbound"
    assert document.status == "paid"
    summary = business_summary(repo.get_business(business.id))
    assert summary["collected_usd"] == 59.68
    assert summary["payment_state"] == "al_dia"


def test_payout_is_outbound_and_not_attached_to_customer(
    repo, session, issuer, business, tmp_path
):
    payout_input = make_document_input(
        issuer, business, None, business_id=None, doc_type=DocType.PAYOUT,
        counterparty_name="Luis Márquez", counterparty_id="V-18223344-5",
        items=[LineItemInput(description="Servicios externos", amount=25)],
    )
    payout = CreateDocumentDraftUseCase(session, repo).execute(payout_input)
    assert payout.business_id is None
    IssueDocumentUseCase(session, repo, ReportLabPdfAdapter(), str(tmp_path)).execute(payout.id)
    payment = RegisterPaymentUseCase(session, repo).execute(PaymentInput(
        document_id=payout.id, direction=PaymentDirection.OUTBOUND,
        counterparty_name="Luis Márquez", method="Transferencia", reference="EGR-TEST",
        amount_usd=25, amount_ves=23519.25, paid_at=date(2026, 12, 28),
    ))
    assert payment.direction == "outbound"
    assert payment.business_id is None
    assert payout.status == "paid"


def test_deployment_must_belong_to_selected_business(repo, session, issuer, business, deployment):
    other = repo.create_business(
        issuer_id=issuer.id, legal_name="Otra Empresa", trade_name="Otra",
        tax_id="J-40123456-7", status="active",
    )
    session.commit()
    with pytest.raises(UseCaseError):
        CreateDocumentDraftUseCase(session, repo).execute(
            make_document_input(issuer, other, deployment)
        )


def test_valid_until_cannot_precede_issue_date(repo, session, issuer, business, deployment):
    with pytest.raises(UseCaseError, match="vigencia"):
        CreateDocumentDraftUseCase(session, repo).execute(
            make_document_input(
                issuer, business, deployment,
                valid_until=date(2026, 12, 27), issue_date=date(2026, 12, 28),
            )
        )


def test_invalid_counterparty_rif_is_rejected(repo, session, issuer, business, deployment):
    with pytest.raises(UseCaseError, match="C.I./RIF"):
        CreateDocumentDraftUseCase(session, repo).execute(
            make_document_input(issuer, business, deployment, counterparty_id="RIF-INVALIDO")
        )
