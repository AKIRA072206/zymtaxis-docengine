"""Application configuration (12-factor, env-driven).

All knobs live here and are overridable via environment variables or a local
``.env`` file. ``DATABASE_URL`` controls the backend: SQLite for instant local
start, PostgreSQL for production. The PDF backend is pluggable (WeasyPrint in
environments that ship cairo/pango; ReportLab fallback elsewhere) so the engine
runs unchanged across dev, CI and prod.
"""
from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Project root = parent directory of this file's package (docengine/).
ROOT = Path(__file__).resolve().parent.parent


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


settings = Settings()

# Ensure storage directories exist.
Path(settings.data_dir).mkdir(parents=True, exist_ok=True)
Path(settings.pdf_dir).mkdir(parents=True, exist_ok=True)
