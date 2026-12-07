import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient

from event_schema import EVENT_SCHEMA_VERSION
from no_ir import SCHEMA_VERSION
from observatory_api.db import Base, alembic_config, create_db_engine
from observatory_api.settings import DEFAULT_PORT, ENV_PORT, Settings


def test_health_reports_schema_versions(client):
    body = client.get("/api/v1/health").json()
    assert body == {
        "status": "ok",
        "no_ir_schema_version": SCHEMA_VERSION,
        "event_schema_version": EVENT_SCHEMA_VERSION,
    }


def test_untrusted_host_header_rejected(client):
    response = client.get("/api/v1/health", headers={"host": "evil.example"})
    assert response.status_code == 400


def test_unhandled_errors_do_not_leak_details(app):
    @app.get("/api/v1/boom")
    def boom():
        raise RuntimeError("secret internal detail")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/api/v1/boom")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "secret" not in response.text


def test_migrations_match_orm_metadata(database_url):
    engine = create_db_engine(database_url)
    with engine.connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    engine.dispose()
    assert diff == []


def test_migrations_downgrade_cleanly(database_url):
    command.downgrade(alembic_config(database_url), "base")
    engine = create_db_engine(database_url)
    with engine.connect() as connection:
        tables = set(engine.dialect.get_table_names(connection))
    engine.dispose()
    assert tables <= {"alembic_version"}


def test_sqlite_foreign_keys_enforced(database_url):
    engine = create_db_engine(database_url)
    with engine.connect() as connection:
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
    engine.dispose()


def test_settings_from_env(monkeypatch):
    monkeypatch.delenv(ENV_PORT, raising=False)
    assert Settings.from_env().port == DEFAULT_PORT
    monkeypatch.setenv(ENV_PORT, "70000")
    with pytest.raises(ValueError):
        Settings.from_env()
