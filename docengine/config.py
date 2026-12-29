"""Application configuration (12-factor, env-driven).

All knobs live here and are overridable via environment variables or a local
``.env`` file. ``DATABASE_URL`` controls the backend: SQLite for instant local
start, PostgreSQL for production. The PDF backend is pluggable (WeasyPrint in
environments that ship cairo/pango; ReportLab fallback elsewhere) so the engine
runs unchanged across dev, CI and prod.
"""
from __future__ import annotations

from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

# Project root = parent directory of this file's package (docengine/).
ROOT = Path(__file__).resolve().parent.parent

_WEAK_SECRET_KEYS = {
    "change-me-in-production",
    "change-this-secret",
    "dev-only-change-me",
}
_WEAK_DB_PASSWORDS = {
    "docengine",
    "postgres",
    "postgresql",
    "password",
    "changeme",
    "change-this-db-password",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Zymtaxis DocEngine"
    app_env: str = "development"
    app_timezone: str = "America/Caracas"

    # --- Database ---------------------------------------------------------
    # SQLite by default so the MVP boots with zero external services.
    database_url: str = f"sqlite:///{ROOT / 'data' / 'docengine.db'}"

    # --- PDF generation ---------------------------------------------------
    # auto | weasyprint | reportlab
    pdf_backend: str = "auto"

    # --- Storage ----------------------------------------------------------
    data_dir: str = str(ROOT / "data")
    pdf_dir: str = str(ROOT / "data" / "pdfs")

    # --- Domain defaults --------------------------------------------------
    default_exchange_rate_ves: float = 940.77  # VES per 1 USD (REF. BCV style)
    bcv_reference_label: str = "REF. BCV"

    # --- Runtime behaviour ------------------------------------------------
    create_tables: bool = True   # auto-create schema on first boot (dev convenience)
    run_migrations: bool = False  # if True, run `alembic upgrade head` on boot
    seed_on_start: bool = True    # seed demo data when the DB is empty

    secret_key: str = "change-me-in-production"

    # --- Authentication ---------------------------------------------------
    # Bootstrap admin created on first boot only when the users table is empty.
    admin_username: str = ""
    admin_password: str = ""
    session_max_age_seconds: int = 8 * 60 * 60
    session_cookie_secure: bool = False

    @property
    def is_production(self) -> bool:
        return self.app_env.strip().lower() in {"production", "prod"}

    @model_validator(mode="after")
    def _validate_safety(self) -> "Settings":
        secret = (self.secret_key or "").strip()
        if not secret:
            raise ValueError("SECRET_KEY no puede estar vacía.")
        if not self.is_production:
            return self

        if len(secret) < 32 or secret in _WEAK_SECRET_KEYS:
            raise ValueError(
                "SECRET_KEY insegura para producción: use al menos 32 caracteres "
                "(python -c \"import secrets; print(secrets.token_urlsafe(32))\")."
            )
        if self.seed_on_start:
            raise ValueError(
                "SEED_ON_START debe ser false en producción: el seed crea datos demo, "
                "PII de ejemplo y una clave de despliegue conocida."
            )
        if self.create_tables:
            raise ValueError(
                "CREATE_TABLES debe ser false en producción; aplique migraciones con "
                "`alembic upgrade head`."
            )
        try:
            url = make_url(self.database_url)
        except ArgumentError as exc:
            raise ValueError("DATABASE_URL no es una URL válida.") from exc
        if url.get_backend_name() != "sqlite":
            password = url.password or ""
            if not password or password.lower() in _WEAK_DB_PASSWORDS or len(password) < 12:
                raise ValueError(
                    "La contraseña de DATABASE_URL es débil para producción: "
                    "use al menos 12 caracteres y cambie el valor por defecto."
                )
        return self


settings = Settings()

# Ensure storage directories exist.
Path(settings.data_dir).mkdir(parents=True, exist_ok=True)
Path(settings.pdf_dir).mkdir(parents=True, exist_ok=True)
