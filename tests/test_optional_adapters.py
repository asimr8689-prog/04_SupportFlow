"""Run only where the optional packages exist; skipped (NOT RUN) otherwise."""

import pytest


def test_fastapi_adapter():
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from supportflow.api.fastapi_app import create_app
    from supportflow.config import Settings
    from supportflow.core.service import SupportService
    from supportflow.persistence.sqlite_repo import SQLiteRepository

    client = TestClient(
        create_app(Settings(secret_key="k" * 40), SupportService(SQLiteRepository()))
    )
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/api/tickets").status_code == 401
    assert "/api/tickets" in client.get("/openapi.json").json()["paths"]


def test_sqlalchemy_repository(tmp_path):
    pytest.importorskip("sqlalchemy")
    from supportflow.cli import seed
    from supportflow.core.service import SupportService
    from supportflow.persistence.sqlalchemy_repo import SQLAlchemyRepository

    service = SupportService(SQLAlchemyRepository(f"sqlite:///{tmp_path}/a.db", create=True))
    assert seed(service, "offline-demo-password")["tickets"] == 10
    assert service.analytics()["volume"]["total"] == 10


def test_alembic_upgrade_and_downgrade(tmp_path, monkeypatch):
    pytest.importorskip("alembic")
    pytest.importorskip("sqlalchemy")
    from alembic import command
    from alembic.config import Config

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/m.db")
    config = Config("alembic.ini")
    command.upgrade(config, "head")
    command.downgrade(config, "base")
