"""FastAPI presentation application for Zymtaxis DocEngine."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from docengine.application.auth import AuthError, authenticate_user, bootstrap_admin
from docengine.application.financials import PAYMENT_STATE_LABELS, business_summary
from docengine.application.schemas import TelemetryHeartbeatInput, TelemetryLogInput
from docengine.application.snapshot import SnapshotService
from docengine.application.telemetry import (
    RotateDeploymentKeyUseCase,
    TelemetryAuthError,
    TelemetryError,
    authenticate_deployment,
    heartbeat as record_heartbeat,
    record_log,
    telemetry_state as build_telemetry_state,
)
from docengine.application.use_cases import (
    AddDeploymentUseCase,
    CreateBusinessDeploymentUseCase,
    CreateDocumentDraftUseCase,
    IssueDocumentUseCase,
    RegisterPaymentUseCase,
    UseCaseError,
    VoidDocumentUseCase,
)
from docengine.config import ROOT, settings
from docengine.domain.clock import local_today
from docengine.domain.correlative import build_correlative
from docengine.domain.enums import (
    DIRECTION_LABELS,
    DOC_TYPE_LABELS,
    DOC_TYPE_PREFIX,
    HEALTH_LABELS,
    LEVEL_LABELS,
    MODE_LABELS,
    STATUS_LABELS,
    PaymentDirection,
)
from docengine.domain.money import format_money
from docengine.infrastructure.database import SessionLocal, get_db, init_db
from docengine.infrastructure.html_renderer import render_document_html
from docengine.infrastructure.pdf_adapters import get_pdf_adapter
from docengine.infrastructure.repositories import Repository
from docengine.infrastructure.seed import seed_database
from docengine.infrastructure.templates import CLAUSES, PHASES
from docengine.presentation.forms import (
    business_from_form,
    deployment_from_form,
    document_from_form,
    payment_from_form,
)
from docengine.presentation.security import (
    SESSION_COOKIE,
    AuthMiddleware,
    create_session_token,
    current_csrf_token,
    read_session_token,
    safe_next,
)

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
templates.env.globals["csrf_token"] = current_csrf_token
pdf_adapter = get_pdf_adapter()


# ---- presentation filters -------------------------------------------------
def _money(value, currency: str = "USD") -> str:
    try:
        return format_money(float(value or 0), currency)
    except (TypeError, ValueError):
        return "—"


def _date_es(value) -> str:
    if value is None:
        return "—"
    if isinstance(value, (datetime, date)):
        return value.strftime("%d/%m/%Y")
    text = str(value)
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).strftime("%d/%m/%Y")
    except ValueError:
        return text


def _doc_label(code: str) -> str:
    return DOC_TYPE_LABELS.get(code, code)


def _payment_state_label(state: str) -> str:
    return PAYMENT_STATE_LABELS.get(state, state)


def _label(mapping: dict, value) -> str:
    if value is None or value == "":
        return "—"
    return mapping.get(str(value), str(value))


def _datetime_es(value) -> str:
    if value is None:
        return "—"
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return value
    if isinstance(value, datetime):
        return value.strftime("%d/%m/%Y %H:%M")
    return _date_es(value)


templates.env.filters["money"] = _money
templates.env.filters["date_es"] = _date_es
templates.env.filters["doc_label"] = _doc_label
templates.env.filters["payment_state_label"] = _payment_state_label
templates.env.filters["status_label"] = lambda value: _label(STATUS_LABELS, value)
templates.env.filters["mode_label"] = lambda value: _label(MODE_LABELS, value)
templates.env.filters["direction_label"] = lambda value: _label(DIRECTION_LABELS, value)
templates.env.filters["health_label"] = lambda value: _label(HEALTH_LABELS, value)
templates.env.filters["level_label"] = lambda value: _label(LEVEL_LABELS, value)
templates.env.filters["datetime_es"] = _datetime_es


# ---- application lifecycle ------------------------------------------------
def _run_migrations() -> None:
    from alembic import command
    from alembic.config import Config

    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", settings.database_url)
    command.upgrade(config, "head")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.run_migrations:
        _run_migrations()
    if settings.create_tables:
        init_db()
    if settings.seed_on_start:
        with SessionLocal() as db:
            if Repository(db).count_issuers() == 0:
                seed_database(db)
    with SessionLocal() as db:
        repo = Repository(db)
        try:
            created = bootstrap_admin(
                db,
                repo,
                settings.admin_username,
                settings.admin_password,
                production=settings.is_production,
            )
        except AuthError as exc:
            raise RuntimeError(f"No se pudo inicializar la autenticación: {exc}") from exc
    if created is not None:
        logger.info("Usuario administrador inicial creado: %s", created.username)
    yield


app = FastAPI(title="Zymtaxis DocEngine", version="1.0.0", lifespan=lifespan)
app.add_middleware(AuthMiddleware)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


# ---- helpers --------------------------------------------------------------
def _template(request: Request, name: str, context: Optional[dict] = None, status_code: int = 200):
    ctx = {
        "request": request,
        "current_user": getattr(request.state, "username", None),
    }
    if context:
        ctx.update(context)
    return templates.TemplateResponse(
        request=request, name=name, context=ctx, status_code=status_code
    )


def _error(request: Request, exc: Exception, back_url: Optional[str] = None, db: Optional[Session] = None):
    if db is not None:
        # A form request is a single unit of work; never leave a failed
        # transaction pending in the session.
        db.rollback()
    if isinstance(exc, ValidationError):
        message = "; ".join(str(error.get("msg", "Dato inválido")) for error in exc.errors())
    elif isinstance(exc, IntegrityError):
        message = "Ya existe un registro con esa clave única. Revise el correlativo o el RIF."
    else:
        message = str(exc) or "Error inesperado."
    return _template(
        request, "error.html", {"message": message, "back_url": back_url}, status_code=400
    )


def _redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url=url, status_code=303)


def _repo(db: Session) -> Repository:
    return Repository(db)


# ---- authentication -------------------------------------------------------
@app.get("/login")
def login_page(request: Request, next: str = "/businesses"):
    return _template(request, "login.html", {
        "next": safe_next(next),
        "error": None,
        "username": "",
    })


@app.post("/login")
async def login_submit(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    username = str(form.get("username", "") or "").strip()
    password = str(form.get("password", "") or "")
    next_url = safe_next(str(form.get("next", "/businesses") or "/businesses"))
    user = authenticate_user(_repo(db), username, password)
    if user is None:
        return _template(request, "login.html", {
            "next": next_url,
            "error": "Usuario o contraseña incorrectos.",
            "username": username,
        }, status_code=400)
    token = create_session_token(user.id, user.username)
    response = _redirect(next_url)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_max_age_seconds,
        httponly=True,
        samesite="lax",
        secure=settings.session_cookie_secure,
        path="/",
    )
    return response


@app.post("/logout")
def logout():
    response = _redirect("/login")
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response


# ---- portfolio / CRM ------------------------------------------------------
@app.get("/")
def index():
    return RedirectResponse("/businesses")


@app.get("/businesses")
def list_businesses(
    request: Request,
    q: str = "",
    status: str = "",
    payment_state: str = "",
    db: Session = Depends(get_db),
):
    repo = _repo(db)
    rows = []
    for business in repo.list_businesses(search=q or None, status=status or None):
        summary = business_summary(business, timezone_name=settings.app_timezone)
        if payment_state and summary["payment_state"] != payment_state:
            continue
        rows.append({"business": business, "summary": summary})
    totals = {
        key: round(sum(row["summary"][key] for row in rows), 2)
        for key in ("collected_usd", "pending_usd", "monthly_fees_usd")
    }
    return _template(request, "businesses.html", {
        "rows": rows, "totals": totals, "q": q, "status": status,
        "payment_state": payment_state, "today": local_today(settings.app_timezone),
    })


@app.get("/businesses/new")
def new_business(request: Request, db: Session = Depends(get_db)):
    return _template(request, "business_form.html", {
        "issuers": _repo(db).list_issuers(active_only=True),
    })


@app.post("/businesses")
async def create_business(request: Request, db: Session = Depends(get_db)):
    try:
        business_data, deployment_data = business_from_form(await request.form())
        business, _deployment = CreateBusinessDeploymentUseCase(db, _repo(db)).execute(
            business_data, deployment_data
        )
    except (UseCaseError, ValidationError, ValueError, IntegrityError) as exc:
        return _error(request, exc, "/businesses/new", db)
    return _redirect(f"/businesses/{business.id}")


@app.get("/businesses/{business_id}")
def business_detail(request: Request, business_id: int, db: Session = Depends(get_db)):
    repo = _repo(db)
    business = repo.get_business(business_id)
    if business is None:
        raise HTTPException(status_code=404, detail="Negocio no encontrado")
    return _template(request, "business_detail.html", {
        "b": business,
        "summary": business_summary(business, timezone_name=settings.app_timezone),
        "documents": repo.list_documents(business_id=business.id),
        "payments": repo.list_payments(business_id=business.id, direction="inbound"),
    })


@app.get("/businesses/{business_id}/deployments/new")
def new_deployment(request: Request, business_id: int, db: Session = Depends(get_db)):
    business = _repo(db).get_business(business_id)
    if business is None:
        raise HTTPException(status_code=404, detail="Negocio no encontrado")
    return _template(request, "deployment_form.html", {"b": business})


@app.post("/businesses/{business_id}/deployments")
async def add_deployment(request: Request, business_id: int, db: Session = Depends(get_db)):
    try:
        data = deployment_from_form(await request.form())
        AddDeploymentUseCase(db, _repo(db)).execute_for_business(business_id, data)
    except (UseCaseError, ValidationError, ValueError, IntegrityError) as exc:
        return _error(request, exc, f"/businesses/{business_id}/deployments/new", db)
    return _redirect(f"/businesses/{business_id}")


# ---- document generator ---------------------------------------------------
@app.get("/documents/new")
def new_document(
    request: Request,
    doc_type: str = "receipt",
    business_id: Optional[int] = None,
    deployment_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    if doc_type not in DOC_TYPE_LABELS:
        doc_type = "receipt"
    repo = _repo(db)
    issuers = repo.list_issuers(active_only=True)
    active_templates = repo.list_templates(active_only=True)
    default_template = next((t for t in active_templates if t.code == doc_type), None)
    year = local_today(settings.app_timezone).year
    sequence = repo.next_correlative(doc_type, year)
    suggested = build_correlative(DOC_TYPE_PREFIX[doc_type], year, sequence)
    return _template(request, "document_form.html", {
        "issuers": issuers,
        "businesses": repo.list_businesses(),
        "deployments": repo.list_deployments(),
        "templates": active_templates,
        "default_issuer_id": issuers[0].id if issuers else None,
        "default_template_id": default_template.id if default_template else None,
        "selected_type": doc_type,
        "selected_business_id": business_id,
        "selected_deployment_id": deployment_id,
        "suggested": suggested,
        "default_rate": settings.default_exchange_rate_ves,
        "today": local_today(settings.app_timezone).isoformat(),
        "doc_types": DOC_TYPE_LABELS,
        "default_phases_text": "\n".join(PHASES),
        "default_clauses_text": "\n".join(CLAUSES),
    })


@app.post("/documents/preview")
async def preview_document(request: Request, db: Session = Depends(get_db)):
    try:
        data = document_from_form(await request.form())
        document = CreateDocumentDraftUseCase(db, _repo(db)).execute(data)
    except (UseCaseError, ValidationError, ValueError, IntegrityError) as exc:
        return _error(request, exc, "/documents/new", db)
    return _redirect(f"/documents/{document.id}")


@app.get("/documents/{document_id}")
def document_detail(request: Request, document_id: int, db: Session = Depends(get_db)):
    repo = _repo(db)
    document = repo.get_document(document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Documento no encontrado")
    snapshot = document.rendered_snapshot_json
    if snapshot is None:
        snapshot = SnapshotService.build(
            document, document.issuer, document.business, document.deployment, document.template
        )
    return _template(request, "document_detail.html", {
        "document": document,
        "snapshot": snapshot,
        "document_html": render_document_html(snapshot),
        "payments": list(document.payments),
    })


@app.post("/documents/{document_id}/issue")
def issue_document(request: Request, document_id: int, db: Session = Depends(get_db)):
    try:
        IssueDocumentUseCase(db, _repo(db), pdf_adapter, settings.pdf_dir).execute(document_id)
    except (UseCaseError, IntegrityError) as exc:
        return _error(request, exc, f"/documents/{document_id}", db)
    return _redirect(f"/documents/{document_id}")


@app.get("/documents/{document_id}/pdf")
def document_pdf(request: Request, document_id: int, db: Session = Depends(get_db)):
    repo = _repo(db)
    document = repo.get_document(document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Documento no encontrado")
    path = Path(document.pdf_path) if document.pdf_path else None
    if path is None or not path.exists():
        if not document.rendered_snapshot_json:
            return _error(request, UseCaseError("Emitir el documento antes de exportar el PDF."), f"/documents/{document_id}", db)
        try:
            IssueDocumentUseCase(db, repo, pdf_adapter, settings.pdf_dir).execute(document_id)
        except UseCaseError as exc:
            return _error(request, exc, f"/documents/{document_id}", db)
        document = repo.get_document(document_id)
        path = Path(document.pdf_path)
    return FileResponse(path, media_type="application/pdf", filename=f"{document.correlative}.pdf")


@app.post("/documents/{document_id}/void")
def void_document(request: Request, document_id: int, db: Session = Depends(get_db)):
    try:
        VoidDocumentUseCase(db, _repo(db)).execute(document_id)
    except (UseCaseError, IntegrityError) as exc:
        return _error(request, exc, f"/documents/{document_id}", db)
    return _redirect(f"/documents/{document_id}")


# ---- payments -------------------------------------------------------------
def _payment_context(
    repo: Repository,
    document_id: Optional[int] = None,
    business_id: Optional[int] = None,
    direction: Optional[str] = None,
) -> dict:
    document = repo.get_document(document_id) if document_id else None
    if document_id and document is None:
        raise HTTPException(status_code=404, detail="Documento no encontrado")
    business = repo.get_business(business_id) if business_id else None
    if document is not None:
        direction = "outbound" if document.doc_type == "payout" else "inbound"
        payload = document.payload_json or {}
        defaults = {
            "counterparty_name": payload.get("counterparty_name", ""),
            "method": payload.get("form_of_payment") or "Transferencia bancaria",
            "reference": payload.get("reference", ""),
            "amount_usd": float(payload.get("amount_usd", 0) or 0),
            "amount_ves": float(payload.get("amount_ves", 0) or 0),
            "exchange_rate": float(document.exchange_rate),
        }
    else:
        direction = direction or "inbound"
        if direction not in {PaymentDirection.INBOUND.value, PaymentDirection.OUTBOUND.value}:
            direction = "inbound"
        if direction == "outbound":
            business = None
            business_id = None
        defaults = {
            "counterparty_name": (business.contact_name or business.trade_name) if business else "",
            "method": "Transferencia bancaria",
            "reference": "",
            "amount_usd": 0,
            "amount_ves": 0,
            "exchange_rate": settings.default_exchange_rate_ves,
        }
    return {
        "document": document,
        "business": business,
        "businesses": repo.list_businesses() if document is None and direction == "inbound" else [],
        "direction": direction,
        "defaults": defaults,
        "today": local_today(settings.app_timezone).isoformat(),
    }


@app.get("/payments/new")
def new_payment(
    request: Request,
    document_id: Optional[int] = None,
    business_id: Optional[int] = None,
    direction: Optional[str] = None,
    db: Session = Depends(get_db),
):
    context = _payment_context(_repo(db), document_id, business_id, direction)
    return _template(request, "payment_form.html", context)


@app.get("/documents/{document_id}/payments/new")
def document_payment_new(document_id: int):
    return RedirectResponse(f"/payments/new?document_id={document_id}")


@app.post("/payments")
async def register_payment(request: Request, db: Session = Depends(get_db)):
    try:
        data = payment_from_form(await request.form())
        payment = RegisterPaymentUseCase(db, _repo(db)).execute(data)
    except (UseCaseError, ValidationError, ValueError, IntegrityError) as exc:
        return _error(request, exc, "/payments/new", db)
    if payment.document_id:
        return _redirect(f"/documents/{payment.document_id}")
    if payment.direction == PaymentDirection.OUTBOUND.value:
        return _redirect("/egresos")
    return _redirect(f"/businesses/{payment.business_id}")


# ---- history and payouts --------------------------------------------------
@app.get("/history")
def history(
    request: Request,
    doc_type: str = "",
    db: Session = Depends(get_db),
):
    repo = _repo(db)
    return _template(request, "history.html", {
        "documents": repo.list_documents(doc_type=doc_type or None, limit=100),
        "payments": repo.list_payments(limit=100),
        "audit": repo.list_audit(limit=60),
        "doc_types": DOC_TYPE_LABELS,
        "doc_type": doc_type,
    })


@app.get("/egresos")
def payouts(request: Request, db: Session = Depends(get_db)):
    repo = _repo(db)
    return _template(request, "payouts.html", {
        "documents": repo.list_documents(doc_type="payout"),
        "payments": repo.list_payments(direction="outbound"),
    })


# ---- deployment keys and telemetry ---------------------------------------
@app.post("/deployments/{deployment_id}/rotate-key")
def rotate_deployment_key(request: Request, deployment_id: int, db: Session = Depends(get_db)):
    try:
        deployment, raw_key = RotateDeploymentKeyUseCase(db, _repo(db)).execute(deployment_id)
    except (TelemetryError, IntegrityError) as exc:
        return _error(request, exc, "/businesses", db)
    return _template(request, "key_reveal.html", {
        "deployment": deployment,
        "raw_key": raw_key,
        "docengine_url": str(request.base_url).rstrip("/"),
    })


def _deployment_from_header(db: Session, raw_key: Optional[str]):
    try:
        return authenticate_deployment(_repo(db), raw_key)
    except TelemetryAuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


@app.post("/api/telemetry/heartbeat")
def telemetry_heartbeat(
    payload: TelemetryHeartbeatInput,
    x_deployment_key: Optional[str] = Header(default=None, alias="X-Deployment-Key"),
    db: Session = Depends(get_db),
):
    deployment = _deployment_from_header(db, x_deployment_key)
    try:
        record_heartbeat(_repo(db), db, deployment, payload)
    except TelemetryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "ok": True,
        "deployment_id": deployment.id,
        "app_version": deployment.app_version,
        "health_status": deployment.health_status,
    }


@app.post("/api/telemetry/logs", status_code=201)
def telemetry_log(
    payload: TelemetryLogInput,
    x_deployment_key: Optional[str] = Header(default=None, alias="X-Deployment-Key"),
    db: Session = Depends(get_db),
):
    deployment = _deployment_from_header(db, x_deployment_key)
    try:
        event = record_log(_repo(db), db, deployment, payload)
    except TelemetryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "event_id": event.id, "deployment_id": deployment.id}


@app.get("/api/telemetry/state")
def telemetry_state_api(
    x_deployment_key: Optional[str] = Header(default=None, alias="X-Deployment-Key"),
    db: Session = Depends(get_db),
):
    # Every telemetry read/write requires a deployment key. Aggregate state is
    # available to an authenticated internal operator; raw keys are never returned.
    _deployment_from_header(db, x_deployment_key)
    return build_telemetry_state(_repo(db))


@app.get("/monitoreo")
def monitoring(request: Request):
    # Telemetry is intentionally not rendered into this public HTML response.
    # The browser asks for a deployment key and sends it only in the API header.
    return _template(request, "monitoring.html", {"levels": LEVEL_LABELS})


# ---- small JSON API -------------------------------------------------------
@app.get("/api/businesses")
def api_businesses(db: Session = Depends(get_db)):
    result = []
    for business in _repo(db).list_businesses():
        summary = business_summary(business, timezone_name=settings.app_timezone)
        result.append({
            "id": business.id,
            "trade_name": business.trade_name,
            "tax_id": business.tax_id,
            "status": business.status,
            "payment_state": summary["payment_state"],
            "collected_usd": summary["collected_usd"],
            "pending_usd": summary["pending_usd"],
            "last_document": summary["last_document"].correlative if summary["last_document"] else None,
        })
    return {"businesses": result}


@app.get("/api/documents/{document_id}")
def api_document(document_id: int, db: Session = Depends(get_db)):
    document = _repo(db).get_document(document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Documento no encontrado")
    return {
        "id": document.id,
        "correlative": document.correlative,
        "doc_type": document.doc_type,
        "status": document.status,
        "currency": document.currency,
        "amount_total": float(document.amount_total),
        "payload": document.payload_json,
        "snapshot": document.rendered_snapshot_json,
        "pdf_path": document.pdf_path,
    }


@app.get("/health")
def health():
    return {"status": "ok", "engine": "Zymtaxis DocEngine", "version": "1.0.0"}
