"""Application use cases.

Each class is a transaction boundary orchestrating domain rules, repositories,
and infrastructure ports.  The web layer only translates HTTP forms into these
use cases; it contains no business rules.
"""
from __future__ import annotations

from datetime import date, datetime, time, timezone
from pathlib import Path
from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from docengine.domain.correlative import build_correlative
from docengine.domain.enums import (
    DOC_TYPE_PREFIX,
    BusinessStatus,
    Currency,
    DeploymentStatus,
    DocType,
    DocumentStatus,
    PaymentDirection,
)
from docengine.domain.entities import Business as BusinessEntity
from docengine.domain.entities import Deployment as DeploymentEntity
from docengine.domain.money import (
    amount_to_words,
    convert,
    format_money,
    usd_to_ves,
    ves_to_usd,
)
from docengine.domain.validators import validate_rif

from .financials import number
from .ports import PdfAdapter
from .schemas import BusinessInput, DeploymentInput, DocumentInput, PaymentInput
from .snapshot import SnapshotService, verify_snapshot


class UseCaseError(Exception):
    """Expected business-rule failure that can be shown to the operator."""


class NotFoundError(UseCaseError):
    pass


def _datetime_from_date(value: Optional[date]) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    return datetime.combine(value, time.min, tzinfo=timezone.utc)


def _commit(session: Session) -> None:
    try:
        session.commit()
    except Exception:
        session.rollback()
        raise


class CreateBusinessDeploymentUseCase:
    def __init__(self, session: Session, repo):
        self.session = session
        self.repo = repo

    def execute(self, data: BusinessInput, deployment_data: Optional[DeploymentInput] = None):
        issuer = self.repo.get_issuer(data.issuer_id)
        if issuer is None or not issuer.is_active:
            raise NotFoundError("El perfil de emisor no existe o está inactivo.")

        entity = BusinessEntity(
            issuer_id=data.issuer_id,
            legal_name=data.legal_name,
            trade_name=data.trade_name,
            tax_id=data.tax_id,
            contact_name=data.contact_name,
            phone=data.phone,
            email=data.email,
            status=data.status,
            notes=data.notes,
        )
        try:
            entity.validate()
        except ValueError as exc:
            raise UseCaseError(str(exc)) from exc

        duplicate = next(
            (b for b in self.repo.list_businesses(search=data.tax_id)
             if b.issuer_id == data.issuer_id and b.tax_id == data.tax_id),
            None,
        )
        if duplicate:
            raise UseCaseError("Ya existe un negocio con ese RIF para este emisor.")

        business = self.repo.create_business(
            issuer_id=data.issuer_id,
            legal_name=data.legal_name.strip(),
            trade_name=data.trade_name.strip(),
            tax_id=data.tax_id,
            contact_name=data.contact_name.strip(),
            phone=data.phone.strip(),
            email=data.email.strip(),
            status=data.status.value,
            notes=data.notes,
        )
        deployment = None
        if deployment_data is not None:
            deployment = self._create_deployment(business.id, deployment_data)
        self.repo.add_audit(
            "business", business.id, "created",
            {"trade_name": business.trade_name, "tax_id": business.tax_id,
             "deployment_id": deployment.id if deployment else None},
        )
        _commit(self.session)
        return business, deployment

    def _create_deployment(self, business_id: int, data: DeploymentInput):
        entity = DeploymentEntity(
            business_id=business_id,
            product_name=data.product_name,
            mode=data.mode,
            setup_fee_usd=data.setup_fee_usd,
            monthly_fee_usd=data.monthly_fee_usd,
            billing_day=data.billing_day,
            installed_at=_datetime_from_date(data.installed_at),
        )
        try:
            entity.validate()
        except ValueError as exc:
            raise UseCaseError(str(exc)) from exc
        deployment = self.repo.create_deployment(
            business_id=business_id,
            product_name=data.product_name.strip(),
            mode=data.mode.value,
            setup_fee_usd=data.setup_fee_usd,
            monthly_fee_usd=data.monthly_fee_usd,
            billing_day=data.billing_day,
            installed_at=entity.installed_at,
            status=DeploymentStatus.ACTIVE.value,
        )
        business = self.repo.get_business(business_id)
        if business is not None and deployment not in business.deployments:
            business.deployments.append(deployment)
        return deployment


class AddDeploymentUseCase(CreateBusinessDeploymentUseCase):
    def execute_for_business(self, business_id: int, data: DeploymentInput):
        business = self.repo.get_business(business_id)
        if business is None:
            raise NotFoundError("Negocio no encontrado.")
        deployment = self._create_deployment(business_id, data)
        self.repo.add_audit("deployment", deployment.id, "created", {
            "business_id": business_id, "product_name": deployment.product_name,
            "mode": deployment.mode,
        })
        _commit(self.session)
        return deployment


class CreateDocumentDraftUseCase:
    def __init__(self, session: Session, repo):
        self.session = session
        self.repo = repo

    def execute(self, data: DocumentInput):
        code = data.doc_type.value
        if data.valid_until and data.valid_until < data.issue_date:
            raise UseCaseError("La fecha de vigencia no puede ser anterior a la fecha de emisión.")
        issuer = self.repo.get_issuer(data.issuer_id)
        if issuer is None or not issuer.is_active:
            raise NotFoundError("El perfil de emisor no existe o está inactivo.")

        business = self.repo.get_business(data.business_id) if data.business_id else None
        if code == DocType.PAYOUT.value:
            if business is not None:
                raise UseCaseError("Los egresos a terceros no se asocian a la cartera de clientes.")
        elif business is None:
            raise UseCaseError("Seleccione el negocio cliente para este documento.")
        if business is not None and business.issuer_id != data.issuer_id:
            raise UseCaseError("El negocio no pertenece al emisor seleccionado.")

        deployment = self.repo.get_deployment(data.deployment_id) if data.deployment_id else None
        if deployment is not None:
            if business is None or deployment.business_id != business.id:
                raise UseCaseError("El despliegue no pertenece al negocio seleccionado.")

        template = (
            self.repo.get_template(data.template_id) if data.template_id
            else self.repo.get_active_template(code)
        )
        if template is None or template.code != code or not template.is_active:
            raise NotFoundError(f"No hay una plantilla activa para {code}.")

        items = [item.model_dump() for item in data.items]
        if any(not item["description"].strip() for item in items):
            raise UseCaseError("La descripción de cada línea es obligatoria.")
        if code in {DocType.RECEIPT.value, DocType.QUOTE.value, DocType.PAYOUT.value} and not items:
            raise UseCaseError("Agregue al menos una línea de detalle con su monto.")
        if code == DocType.METHODOLOGY.value:
            items = []
        amount_total = round(sum(float(item["amount"]) for item in items), 2)
        rate = float(data.exchange_rate)
        if rate <= 0:
            raise UseCaseError("La tasa de cambio debe ser mayor que cero.")
        currency = data.currency.value
        amount_usd = convert(amount_total, currency, "USD", rate)
        amount_ves = convert(amount_total, currency, "VES", rate)

        phases = [line.strip() for line in data.phases_text.splitlines() if line.strip()]
        clauses = [line.strip() for line in data.clauses_text.splitlines() if line.strip()]
        if code == DocType.METHODOLOGY.value:
            phases = phases or list(template.schema_json.get("default_phases", []))
            clauses = clauses or list(template.schema_json.get("default_clauses", []))

        counterparty = data.counterparty_name.strip()
        counterparty_id = data.counterparty_id.strip()
        if counterparty_id and not validate_rif(counterparty_id):
            raise UseCaseError("El C.I./RIF de la contraparte no tiene un formato válido.")
        if business is not None:
            counterparty = counterparty or business.trade_name
            counterparty_id = counterparty_id or business.tax_id
        if code in {DocType.RECEIPT.value, DocType.PAYOUT.value} and not counterparty:
            raise UseCaseError("Indique el nombre de la persona o contraparte.")
        if code in {DocType.RECEIPT.value, DocType.PAYOUT.value} and not counterparty_id:
            raise UseCaseError("Indique el C.I./RIF de la persona o contraparte.")

        payload = {
            "city": data.city.strip() or "San Felipe, Yaracuy",
            "issue_date": data.issue_date.isoformat(),
            "counterparty_name": counterparty,
            "counterparty_id": counterparty_id,
            "destination": data.destination.strip(),
            "form_of_payment": data.form_of_payment.strip(),
            "reference": data.reference.strip(),
            "notes": data.notes.strip(),
            "items": [
                {"description": item["description"].strip(), "amount": round(float(item["amount"]), 2)}
                for item in items
            ],
            "phases": phases,
            "clauses": clauses,
            "valid_until": data.valid_until.isoformat() if data.valid_until else None,
            "amount_usd": amount_usd,
            "amount_ves": amount_ves,
            "formatted_total": format_money(amount_total, currency),
            "formatted_usd": format_money(amount_usd, "USD"),
            "formatted_ves": format_money(amount_ves, "VES"),
            "amount_words": amount_to_words(amount_total, currency),
        }

        year = data.issue_date.year
        # A nested transaction acts as a SAVEPOINT: if two operators request
        # the same next sequence concurrently, only the losing insert is
        # rolled back and the allocator retries with a fresh sequence.
        for attempt in range(3):
            sequence = self.repo.next_correlative(code, year)
            correlative = build_correlative(DOC_TYPE_PREFIX[code], year, sequence)
            try:
                with self.session.begin_nested():
                    document = self.repo.create_document(
                        issuer_id=data.issuer_id,
                        business_id=business.id if business else None,
                        deployment_id=deployment.id if deployment else None,
                        template_id=template.id,
                        correlative=correlative,
                        doc_year=year,
                        correlative_sequence=sequence,
                        doc_type=code,
                        is_fiscal=False,
                        currency=currency,
                        exchange_rate=rate,
                        amount_total=amount_total,
                        status=DocumentStatus.DRAFT.value,
                        payload_json=payload,
                    )
                    self.repo.add_audit("document", document.id, "draft_created", {
                        "correlative": correlative,
                        "template_id": template.id,
                        "template_version": template.version,
                        "amount_total": amount_total,
                        "currency": currency,
                    })
            except IntegrityError:
                if attempt == 2:
                    raise
                continue
            if business is not None and document not in business.documents:
                business.documents.append(document)
            _commit(self.session)
            return document
        raise UseCaseError("No se pudo asignar un correlativo único.")


class RenderPdfUseCase:
    def __init__(self, adapter: PdfAdapter):
        self.adapter = adapter

    def execute(self, snapshot: dict, output_path: str | Path) -> Path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.adapter.render(snapshot, str(path))
        return path


class IssueDocumentUseCase:
    def __init__(self, session: Session, repo, pdf_adapter: PdfAdapter, pdf_dir: str):
        self.session = session
        self.repo = repo
        self.pdf = RenderPdfUseCase(pdf_adapter)
        self.pdf_dir = Path(pdf_dir)

    def execute(self, document_id: int):
        document = self.repo.get_document(document_id)
        if document is None:
            raise NotFoundError("Documento no encontrado.")
        if document.status == DocumentStatus.VOID.value:
            raise UseCaseError("Un documento anulado no puede emitirse.")

        # Issued snapshots are immutable.  Re-issuing is an idempotent no-op;
        # only a missing PDF is regenerated from the stored snapshot.
        if document.rendered_snapshot_json:
            if not verify_snapshot(document.rendered_snapshot_json):
                raise UseCaseError("El snapshot histórico no pasó la verificación de integridad.")
            if not document.pdf_path or not Path(document.pdf_path).exists():
                path = self.pdf_dir / f"{document.correlative}.pdf"
                self.pdf.execute(document.rendered_snapshot_json, path)
                document.pdf_path = str(path)
                self.repo.add_audit("document", document.id, "pdf_regenerated", {
                    "snapshot_hash": document.rendered_snapshot_json["hash"],
                })
                _commit(self.session)
            return document

        if document.status not in {DocumentStatus.DRAFT.value, DocumentStatus.PENDING.value}:
            raise UseCaseError("El documento no está en un estado emitible.")

        # Set the final state before freezing so the snapshot describes exactly
        # what was issued, including its issue timestamp.
        document.status = DocumentStatus.ISSUED.value
        document.issued_at = datetime.now(timezone.utc)
        snapshot = SnapshotService.build(
            document, document.issuer, document.business, document.deployment, document.template
        )
        path = self.pdf_dir / f"{document.correlative}.pdf"
        try:
            self.pdf.execute(snapshot, path)
        except Exception as exc:
            self.session.rollback()
            raise UseCaseError(f"No se pudo generar el PDF: {exc}") from exc
        document.rendered_snapshot_json = snapshot
        document.pdf_path = str(path)
        self.repo.add_audit("document", document.id, "issued", {
            "correlative": document.correlative,
            "template_version": document.template.version,
            "snapshot_hash": snapshot["hash"],
            "pdf_path": str(path),
        })
        _commit(self.session)
        return document


class RegisterPaymentUseCase:
    def __init__(self, session: Session, repo):
        self.session = session
        self.repo = repo

    def execute(self, data: PaymentInput):
        document = self.repo.get_document(data.document_id) if data.document_id else None
        if data.document_id and document is None:
            raise NotFoundError("Documento no encontrado.")
        if document is not None and document.status == DocumentStatus.VOID.value:
            raise UseCaseError("No se puede registrar un pago sobre un documento anulado.")
        if document is not None and document.status == DocumentStatus.PAID.value:
            raise UseCaseError("El documento ya está pagado; no se admiten pagos duplicados.")
        if document is not None and document.status == DocumentStatus.DRAFT.value:
            raise UseCaseError("Emita el documento antes de registrar un pago.")

        business = self.repo.get_business(data.business_id) if data.business_id else None
        business_id = data.business_id
        if document is not None:
            if data.direction == PaymentDirection.INBOUND:
                if not document.business_id:
                    raise UseCaseError("El documento no tiene un negocio cliente asociado.")
                business_id = document.business_id
                business = document.business
            else:
                if document.doc_type != DocType.PAYOUT.value or document.business_id is not None:
                    raise UseCaseError("Solo un comprobante de egreso puede registrar un pago outbound.")
                business_id = None
                business = None
        if data.direction == PaymentDirection.INBOUND and business_id is None:
            raise UseCaseError("Un ingreso requiere un negocio cliente.")
        if data.direction == PaymentDirection.OUTBOUND and business_id is not None:
            raise UseCaseError("Un egreso no debe asociarse a un cliente.")

        amount_usd = float(data.amount_usd)
        amount_ves = float(data.amount_ves)
        if document is not None and amount_usd == 0 and amount_ves == 0:
            rate = float(document.exchange_rate)
            if document.currency == Currency.USD.value:
                amount_usd = number(document.amount_total)
                amount_ves = usd_to_ves(amount_usd, rate)
            else:
                amount_ves = number(document.amount_total)
                amount_usd = ves_to_usd(amount_ves, rate)
        elif amount_usd == 0 and amount_ves > 0:
            rate = float(document.exchange_rate) if document is not None else float(data.exchange_rate)
            amount_usd = ves_to_usd(amount_ves, rate)
        elif amount_ves == 0 and amount_usd > 0:
            rate = float(document.exchange_rate) if document is not None else float(data.exchange_rate)
            amount_ves = usd_to_ves(amount_usd, rate)
        if amount_usd <= 0 and amount_ves <= 0:
            raise UseCaseError("El monto del pago debe ser mayor que cero.")

        if not data.method.strip():
            raise UseCaseError("Indique el método de pago.")
        counterparty = data.counterparty_name.strip()
        if not counterparty and document is not None:
            counterparty = document.payload_json.get("counterparty_name", "")
        if not counterparty:
            raise UseCaseError("Indique el nombre del contraparte.")

        payment = self.repo.create_payment(
            document_id=document.id if document else None,
            business_id=business_id,
            direction=data.direction.value,
            counterparty_name=counterparty,
            method=data.method.strip(),
            reference=data.reference.strip(),
            amount_usd=round(amount_usd, 2),
            amount_ves=round(amount_ves, 2),
            paid_at=_datetime_from_date(data.paid_at) or datetime.now(timezone.utc),
        )
        if business is not None and payment not in business.payments:
            business.payments.append(payment)
        if document is not None:
            document.status = DocumentStatus.PAID.value
        self.repo.add_audit("payment", payment.id, "registered", {
            "document_id": document.id if document else None,
            "business_id": business_id,
            "direction": data.direction.value,
            "amount_usd": round(amount_usd, 2),
            "amount_ves": round(amount_ves, 2),
        })
        _commit(self.session)
        return payment


class VoidDocumentUseCase:
    def __init__(self, session: Session, repo):
        self.session = session
        self.repo = repo

    def execute(self, document_id: int):
        document = self.repo.get_document(document_id)
        if document is None:
            raise NotFoundError("Documento no encontrado.")
        if document.status == DocumentStatus.PAID.value:
            raise UseCaseError("Un documento pagado no puede anularse; registre una nota de crédito.")
        document.status = DocumentStatus.VOID.value
        self.repo.add_audit("document", document.id, "voided", {
            "previous_snapshot_hash": (
                document.rendered_snapshot_json.get("hash")
                if document.rendered_snapshot_json else None
            )
        })
        _commit(self.session)
        return document
