"""Deployment key management and telemetry application services.

Raw deployment keys are never stored.  Only their SHA-256 hash is persisted;
authentication uses ``hmac.compare_digest`` and heartbeat freshness is evaluated
against a three-minute window.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from .schemas import TelemetryHeartbeatInput, TelemetryLogInput


HEARTBEAT_TIMEOUT_SECONDS = 180
ALLOWED_LEVELS = {"info", "warn", "security", "error"}


class TelemetryError(Exception):
    pass


class TelemetryAuthError(TelemetryError):
    pass


def hash_deployment_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def authenticate_deployment(repo, raw_key: Optional[str]):
    if not raw_key:
        raise TelemetryAuthError("Falta el header X-Deployment-Key.")
    candidate = hash_deployment_key(raw_key)
    deployment = repo.get_deployment_by_api_key_hash(candidate)
    if deployment is None or not deployment.api_key_hash or not hmac.compare_digest(
        deployment.api_key_hash, candidate
    ):
        raise TelemetryAuthError("La clave de despliegue no es válida.")
    return deployment


class RotateDeploymentKeyUseCase:
    def __init__(self, session: Session, repo):
        self.session = session
        self.repo = repo

    def execute(self, deployment_id: int):
        deployment = self.repo.get_deployment(deployment_id)
        if deployment is None:
            raise TelemetryError("Despliegue no encontrado.")
        raw_key = secrets.token_urlsafe(32)
        key_hash = hash_deployment_key(raw_key)
        deployment.api_key_hash = key_hash
        self.repo.add_audit("deployment", deployment.id, "key_rotated", {
            "api_key_hash_prefix": key_hash[:12],
        })
        try:
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise
        # The raw key is returned only to this one-time response. It is not
        # persisted in the database, audit log or telemetry payloads.
        return deployment, raw_key


def heartbeat(repo, session: Session, deployment, data: TelemetryHeartbeatInput):
    deployment.app_version = data.app_version
    deployment.health_status = data.status or "online"
    deployment.last_heartbeat_at = datetime.now(timezone.utc)
    try:
        session.commit()
    except Exception:
        session.rollback()
        raise
    return deployment


def record_log(repo, session: Session, deployment, data: TelemetryLogInput):
    if data.level not in ALLOWED_LEVELS:
        raise TelemetryError("Nivel de log no válido.")
    event = repo.create_deployment_event(
        deployment_id=deployment.id,
        level=data.level,
        event_type=data.event_type.strip(),
        message=data.message.strip(),
        metadata_json=data.metadata or {},
    )
    try:
        session.commit()
    except Exception:
        session.rollback()
        raise
    return event


def _utc(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _event_dict(event) -> dict:
    deployment = event.deployment
    business = deployment.business if deployment is not None else None
    return {
        "id": event.id,
        "deployment_id": event.deployment_id,
        "business_name": business.trade_name if business else "",
        "product_name": deployment.product_name if deployment else "",
        "level": event.level,
        "event_type": event.event_type,
        "message": event.message,
        "metadata": event.metadata_json or {},
        "created_at": _utc(event.created_at).isoformat() if _utc(event.created_at) else None,
    }


def telemetry_state(repo, now: Optional[datetime] = None) -> dict:
    """Build the aggregate consumed by `/monitoreo` and the JSON endpoint."""
    now = _utc(now) or datetime.now(timezone.utc)
    deployments = repo.list_deployments_with_business()
    events = repo.list_deployment_events(limit=100)
    event_dicts = [_event_dict(event) for event in events]
    latest_by_deployment: dict[int, dict] = {}
    for event in event_dicts:
        latest_by_deployment.setdefault(event["deployment_id"], event)

    rows = []
    for deployment in deployments:
        last = _utc(deployment.last_heartbeat_at)
        stale = last is None or (now - last).total_seconds() > HEARTBEAT_TIMEOUT_SECONDS
        stored_status = deployment.health_status or "unknown"
        if stale or stored_status == "offline":
            status = "offline"
        else:
            status = stored_status
        business = deployment.business
        rows.append({
            "id": deployment.id,
            "business_id": deployment.business_id,
            "business_name": business.trade_name if business else "",
            "product_name": deployment.product_name,
            "mode": deployment.mode,
            "app_version": deployment.app_version or "—",
            "health_status": status,
            "online": status in {"online", "degraded"},
            "last_heartbeat_at": last.isoformat() if last else None,
            "last_event": latest_by_deployment.get(deployment.id),
        })
    return {
        "server_time": now.isoformat(),
        "heartbeat_timeout_seconds": HEARTBEAT_TIMEOUT_SECONDS,
        "deployments": rows,
        "events": event_dicts,
    }
