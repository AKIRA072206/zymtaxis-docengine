from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from docengine.application.schemas import TelemetryHeartbeatInput, TelemetryLogInput
from docengine.application.telemetry import (
    RotateDeploymentKeyUseCase,
    TelemetryAuthError,
    authenticate_deployment,
    hash_deployment_key,
    heartbeat,
    record_log,
    telemetry_state,
)
from docengine.infrastructure.database import get_db
from docengine.presentation.app import app


def _key(deployment, session, raw="test-deployment-key"):
    deployment.api_key_hash = hash_deployment_key(raw)
    session.commit()
    return raw


def test_api_key_validation(repo, session, deployment):
    raw = _key(deployment, session)
    assert authenticate_deployment(repo, raw).id == deployment.id
    with pytest.raises(TelemetryAuthError):
        authenticate_deployment(repo, "wrong-key")
    with pytest.raises(TelemetryAuthError):
        authenticate_deployment(repo, None)


def test_rotation_stores_only_hash_and_supports_new_key(repo, session, deployment):
    old_raw = _key(deployment, session, "old-key")
    _, new_raw = RotateDeploymentKeyUseCase(session, repo).execute(deployment.id)
    assert new_raw != old_raw
    assert deployment.api_key_hash == hash_deployment_key(new_raw)
    assert deployment.api_key_hash != new_raw
    assert authenticate_deployment(repo, new_raw).id == deployment.id
    with pytest.raises(TelemetryAuthError):
        authenticate_deployment(repo, old_raw)


def test_heartbeat_and_log_are_persisted(repo, session, deployment):
    raw = _key(deployment, session)
    deployment = authenticate_deployment(repo, raw)
    heartbeat(repo, session, deployment, TelemetryHeartbeatInput(
        app_version="2.0.0", status="online", metadata={"source": "test"},
    ))
    event = record_log(repo, session, deployment, TelemetryLogInput(
        level="security", event_type="login_attempt", message="Acceso válido desde prueba",
        metadata={"ip": "127.0.0.1"},
    ))
    assert deployment.app_version == "2.0.0"
    assert deployment.last_heartbeat_at is not None
    assert event.level == "security"
    state = telemetry_state(repo)
    assert state["events"][0]["event_type"] == "login_attempt"
    row = next(row for row in state["deployments"] if row["id"] == deployment.id)
    assert row["online"] is True
    assert row["health_status"] == "online"


def test_state_marks_stale_heartbeat_offline(repo, session, deployment):
    deployment.last_heartbeat_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    deployment.health_status = "online"
    session.commit()
    state = telemetry_state(repo, now=datetime.now(timezone.utc))
    row = next(row for row in state["deployments"] if row["id"] == deployment.id)
    assert row["health_status"] == "offline"
    assert row["online"] is False


def test_state_api_requires_and_accepts_deployment_key(session, deployment):
    raw = _key(deployment, session)
    app.dependency_overrides[get_db] = lambda: session
    try:
        client = TestClient(app)
        assert client.get("/api/telemetry/state").status_code == 401
        assert client.get(
            "/api/telemetry/state", headers={"X-Deployment-Key": "incorrect"}
        ).status_code == 401
        response = client.get(
            "/api/telemetry/state", headers={"X-Deployment-Key": raw}
        )
        assert response.status_code == 200
        assert response.json()["deployments"][0]["id"] == deployment.id
    finally:
        app.dependency_overrides.clear()
