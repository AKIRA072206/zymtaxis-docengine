"""Realistic demo data for the Zymtaxis internal MVP.

Run with ``python -m docengine.infrastructure.seed``.  The seed is a no-op when
an issuer already exists; ``--reset`` is available for a disposable demo database.
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from sqlalchemy import delete
from sqlalchemy.orm import Session

from docengine.application.schemas import (
    BusinessInput,
    DeploymentInput,
    DocumentInput,
    LineItemInput,
    PaymentInput,
)
from docengine.application.snapshot import SnapshotService
from docengine.application.telemetry import hash_deployment_key
from docengine.application.use_cases import (
    CreateBusinessDeploymentUseCase,
    CreateDocumentDraftUseCase,
    RegisterPaymentUseCase,
)
from docengine.config import settings
from docengine.domain.enums import (
    BusinessStatus,
    Currency,
    DeploymentMode,
    DocType,
    PaymentDirection,
)
from .database import SessionLocal, init_db
from .models import (
    AuditLog,
    Business,
    Deployment,
    DeploymentEvent,
    Document,
    DocumentTemplate,
    IssuerProfile,
    Payment,
)
from .pdf_adapters import get_pdf_adapter
from .repositories import Repository
from .templates import CLAUSES, PHASES, template_definitions


RATE = 940.77
# Known key only for the disposable demo database. Rotate it before real use.
DEMO_DEPLOYMENT_KEY = "demo-zymtaxis-key"


def _dt(value: date) -> datetime:
    return datetime.combine(value, time(12, 0), tzinfo=timezone.utc)


def _freeze(repo: Repository, session: Session, document, status: str, issued_on: date, adapter) -> None:
    """Finalize a seeded draft with a historical issue date and real snapshot."""
    document.status = status
    document.issued_at = _dt(issued_on)
    snapshot = SnapshotService.build(
        document, document.issuer, document.business, document.deployment, document.template
    )
    path = Path(settings.pdf_dir) / f"{document.correlative}.pdf"
    path.parent.mkdir(parents=True, exist_ok=True)
    adapter.render(snapshot, str(path))
    document.rendered_snapshot_json = snapshot
    document.pdf_path = str(path)
    repo.add_audit("document", document.id, "seed_issued", {
        "correlative": document.correlative,
        "template_version": document.template.version,
        "snapshot_hash": snapshot["hash"],
    })
    session.commit()


def seed_database(session: Session, reset: bool = False) -> bool:
    repo = Repository(session)
    if reset:
        for model in (Payment, AuditLog, Document, DeploymentEvent, Deployment, Business, DocumentTemplate, IssuerProfile):
            session.execute(delete(model))
        session.commit()
        pdf_dir = Path(settings.pdf_dir)
        if pdf_dir.exists():
            for pdf in pdf_dir.glob("*.pdf"):
                pdf.unlink()

    if repo.count_issuers() > 0:
        return False

    issuer = repo.create_issuer(
        name="Zymtaxis Tech Solutions",
        legal_rep="Jesús Perdomo",
        tax_id="V-29699003-5",
        logo_url="/static/logo.svg",
        brand_palette_json={
            "obsidian": "#0B0B0C", "gold": "#D4AF37",
            "emerald": "#10B981", "surface": "#181818", "white": "#FFFFFF",
        },
        is_active=True,
    )
    for definition in template_definitions():
        repo.create_template(**definition)

    business_use_case = CreateBusinessDeploymentUseCase(session, repo)
    ferretodo, ferretodo_dep = business_use_case.execute(
        BusinessInput(
            issuer_id=issuer.id,
            legal_name="Omar Enrique Perez",
            trade_name="Ferretodo Perez",
            tax_id="V-15964646-3",
            contact_name="Omar Enrique Perez",
            phone="+58 414-5550184",
            email="omar@ferretodo.example",
            status=BusinessStatus.ACTIVE,
            notes="Cliente de San Felipe, Yaracuy. facturación quincenal y mensual.",
        ),
        DeploymentInput(
            product_name="Viveres App",
            mode=DeploymentMode.HYBRID,
            setup_fee_usd=50,
            monthly_fee_usd=20,
            billing_day=18,
            installed_at=date(2026, 11, 18),
        ),
    )
    la_esquina, la_esquina_dep = business_use_case.execute(
        BusinessInput(
            issuer_id=issuer.id,
            legal_name="Comercializadora La Esquina C.A.",
            trade_name="La Esquina",
            tax_id="J-40123456-7",
            contact_name="María Fernández",
            phone="+58 414-5550182",
            email="admin@laesquina.example",
            status=BusinessStatus.ACTIVE,
            notes="Tienda con inventario en red local y respaldo en la nube.",
        ),
        DeploymentInput(
            product_name="Viveres App",
            mode=DeploymentMode.LOCAL_LAN,
            setup_fee_usd=120,
            monthly_fee_usd=35,
            billing_day=5,
            installed_at=date(2026, 10, 5),
        ),
    )
    nova, nova_dep = business_use_case.execute(
        BusinessInput(
            issuer_id=issuer.id,
            legal_name="Nova Market C.A.",
            trade_name="Nova Market",
            tax_id="V-20111222-3",
            contact_name="Carlos Ruiz",
            phone="+58 414-5550183",
            email="carlos@novamarket.example",
            status=BusinessStatus.PROSPECT,
            notes="Negocio en onboarding; documentación pendiente de cobro.",
        ),
        DeploymentInput(
            product_name="Viveres App",
            mode=DeploymentMode.CLOUD,
            setup_fee_usd=0,
            monthly_fee_usd=20,
            billing_day=26,
            installed_at=date(2026, 12, 20),
        ),
    )

    # Demo telemetry: one fresh heartbeat and one stale deployment so the
    # monitoring screen demonstrates both Online and Offline states.
    now = datetime.now(timezone.utc)
    ferretodo_dep.api_key_hash = hash_deployment_key(DEMO_DEPLOYMENT_KEY)
    ferretodo_dep.last_heartbeat_at = now
    ferretodo_dep.app_version = "1.4.2"
    ferretodo_dep.health_status = "online"
    la_esquina_dep.last_heartbeat_at = now - timedelta(minutes=10)
    la_esquina_dep.app_version = "1.3.8"
    la_esquina_dep.health_status = "offline"
    repo.create_deployment_event(
        deployment_id=ferretodo_dep.id, level="info", event_type="heartbeat",
        message="Heartbeat recibido correctamente", metadata_json={"app_version": "1.4.2"},
        created_at=now,
    )
    repo.create_deployment_event(
        deployment_id=ferretodo_dep.id, level="security", event_type="key_rotation",
        message="Clave de despliegue rotada desde el panel interno", metadata_json={"source": "demo"},
        created_at=now - timedelta(minutes=2),
    )
    repo.create_deployment_event(
        deployment_id=la_esquina_dep.id, level="error", event_type="heartbeat_timeout",
        message="No se recibieron heartbeats durante los últimos 10 minutos", metadata_json={"timeout_minutes": 10},
        created_at=now - timedelta(minutes=8),
    )
    session.commit()

    draft_use_case = CreateDocumentDraftUseCase(session, repo)
    adapter = get_pdf_adapter()

    def draft(data: DocumentInput):
        return draft_use_case.execute(data)

    # Paid receipt matching the supplied Recibo 2 reference.
    paid_receipt = draft(DocumentInput(
        issuer_id=issuer.id, business_id=ferretodo.id, deployment_id=ferretodo_dep.id,
        doc_type=DocType.RECEIPT, currency=Currency.USD, exchange_rate=RATE,
        city="San Felipe, Yaracuy", issue_date=date(2026, 12, 18),
        counterparty_name="Omar Enrique Perez", counterparty_id="V-15964646-3",
        destination="Jesús Perdomo - Banco Mercantil",
        form_of_payment="Transferencia BBVA Provincial a Banco Mercantil",
        reference="0074769467",
        items=[
            LineItemInput(description="Instalación y puesta en marcha (Viveres App - Modalidad Híbrida)", amount=50),
            LineItemInput(description="Prorrateo mensualidad (días del mes en curso, base $20,00/mes)", amount=9.68),
        ],
        notes="Próxima mensualidad completa: $20,00 USD",
    ))
    _freeze(repo, session, paid_receipt, "issued", date(2026, 12, 18), adapter)
    RegisterPaymentUseCase(session, repo).execute(PaymentInput(
        document_id=paid_receipt.id, direction=PaymentDirection.INBOUND,
        counterparty_name="Omar Enrique Perez",
        method="Transferencia BBVA Provincial a Banco Mercantil",
        reference="0074769467", amount_usd=59.68, amount_ves=56145.15,
        paid_at=date(2026, 12, 18),
    ))

    # Old open receipt -> vencido in the portfolio.
    overdue = draft(DocumentInput(
        issuer_id=issuer.id, business_id=la_esquina.id, deployment_id=la_esquina_dep.id,
        doc_type=DocType.RECEIPT, currency=Currency.USD, exchange_rate=RATE,
        city="San Felipe, Yaracuy", issue_date=date(2026, 10, 10),
        counterparty_name="María Fernández", counterparty_id="J-40123456-7",
        form_of_payment="Transferencia bancaria", reference="PENDIENTE",
        items=[LineItemInput(description="Mensualidad Viveres App - octubre", amount=35)],
    ))
    _freeze(repo, session, overdue, "issued", date(2026, 10, 10), adapter)

    # Recent quote -> pending, in addition to the old overdue receipt.
    quote = draft(DocumentInput(
        issuer_id=issuer.id, business_id=la_esquina.id, deployment_id=la_esquina_dep.id,
        doc_type=DocType.QUOTE, currency=Currency.USD, exchange_rate=RATE,
        city="San Felipe, Yaracuy", issue_date=date(2026, 12, 20), valid_until=date(2027, 1, 20),
        items=[
            LineItemInput(description="Ampliación de inventario y reportes", amount=120),
            LineItemInput(description="Primera mensualidad", amount=35),
        ],
        notes="Cotización sujeta a aprobación del anticipo.",
    ))
    _freeze(repo, session, quote, "pending", date(2026, 12, 20), adapter)

    # Recent pending receipt -> pendiente state.
    pending = draft(DocumentInput(
        issuer_id=issuer.id, business_id=nova.id, deployment_id=nova_dep.id,
        doc_type=DocType.RECEIPT, currency=Currency.USD, exchange_rate=RATE,
        city="San Felipe, Yaracuy", issue_date=date(2026, 12, 26),
        counterparty_name="Carlos Ruiz", counterparty_id="V-20111222-3",
        form_of_payment="Transferencia bancaria", reference="PENDIENTE",
        items=[LineItemInput(description="Mensualidad Viveres App - diciembre", amount=20)],
    ))
    _freeze(repo, session, pending, "pending", date(2026, 12, 26), adapter)

    # Methodology and certificate demonstrate the other versioned templates.
    methodology = draft(DocumentInput(
        issuer_id=issuer.id, business_id=ferretodo.id, deployment_id=ferretodo_dep.id,
        doc_type=DocType.METHODOLOGY, currency=Currency.USD, exchange_rate=RATE,
        city="San Felipe, Yaracuy", issue_date=date(2026, 12, 18),
        phases_text="\n".join(PHASES), clauses_text="\n".join(CLAUSES),
        notes="Metodología de trabajo y términos del servicio.",
    ))
    _freeze(repo, session, methodology, "issued", date(2026, 12, 18), adapter)

    certificate = draft(DocumentInput(
        issuer_id=issuer.id, business_id=ferretodo.id, deployment_id=ferretodo_dep.id,
        doc_type=DocType.CERTIFICATE, currency=Currency.USD, exchange_rate=RATE,
        city="San Felipe, Yaracuy", issue_date=date(2026, 12, 18),
        notes="Se deja constancia de la puesta en marcha de Viveres App en modalidad híbrida.",
    ))
    _freeze(repo, session, certificate, "issued", date(2026, 12, 18), adapter)

    # Outbound payout is intentionally not attached to any customer business.
    payout = draft(DocumentInput(
        issuer_id=issuer.id, business_id=None, deployment_id=None,
        doc_type=DocType.PAYOUT, currency=Currency.USD, exchange_rate=RATE,
        city="San Felipe, Yaracuy", issue_date=date(2026, 12, 22),
        counterparty_name="Luis Márquez", counterparty_id="V-18223344-5",
        destination="Luis Márquez - Banco Venezolano de Crédito",
        form_of_payment="Transferencia bancaria", reference="EGR-2026-0001",
        items=[LineItemInput(description="Desarrollo de módulo de reportes para Viveres App", amount=25)],
        notes="Egreso a colaborador. No forma parte de la cartera de clientes.",
    ))
    _freeze(repo, session, payout, "issued", date(2026, 12, 22), adapter)
    RegisterPaymentUseCase(session, repo).execute(PaymentInput(
        document_id=payout.id, direction=PaymentDirection.OUTBOUND,
        counterparty_name="Luis Márquez", method="Transferencia bancaria",
        reference="EGR-2026-0001", amount_usd=25, amount_ves=23519.25,
        paid_at=date(2026, 12, 22),
    ))

    session.commit()
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed Zymtaxis DocEngine demo data")
    parser.add_argument("--reset", action="store_true", help="Delete demo rows before seeding")
    args = parser.parse_args()
    init_db()
    with SessionLocal() as session:
        created = seed_database(session, reset=args.reset)
        print("Seed creado." if created else "La base ya contiene datos; no se modificó.")


if __name__ == "__main__":
    main()
