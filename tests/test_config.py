import pytest
from pydantic import ValidationError

from docengine.config import Settings


def production_settings(**overrides):
    values = {
        "app_env": "production",
        "secret_key": "s" * 40,
        "database_url": "postgresql+psycopg://docengine:SuperSecretPass123@db:5432/docengine",
        "seed_on_start": False,
        "create_tables": False,
        "run_migrations": False,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def test_production_settings_accept_safe_values():
    config = production_settings()
    assert config.is_production is True


def test_production_rejects_default_or_short_secret_key():
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        production_settings(secret_key="change-me-in-production")
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        production_settings(secret_key="short-secret")


def test_production_rejects_seed_and_create_tables():
    with pytest.raises(ValidationError, match="SEED_ON_START"):
        production_settings(seed_on_start=True)
    with pytest.raises(ValidationError, match="CREATE_TABLES"):
        production_settings(create_tables=True)


def test_production_rejects_weak_database_password():
    with pytest.raises(ValidationError, match="DATABASE_URL"):
        production_settings(database_url="postgresql+psycopg://docengine:docengine@db:5432/docengine")
    with pytest.raises(ValidationError, match="DATABASE_URL"):
        production_settings(database_url="postgresql+psycopg://docengine:short@db:5432/docengine")


def test_development_placeholder_values_remain_usable():
    config = Settings(_env_file=None, app_env="development", secret_key="change-me-in-production")
    assert config.is_production is False
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(_env_file=None, secret_key="")
