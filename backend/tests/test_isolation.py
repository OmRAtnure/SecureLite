from types import SimpleNamespace
from unittest.mock import Mock

from fastapi import HTTPException
import pytest

from backend import database
from backend.config import ConfigurationError, database_url


@pytest.mark.parametrize("url", ["", "sqlite:///local.db",
    "postgresql://user:pass@localhost/lite?sslmode=require",
    "postgresql://user:pass@demo.neon.tech/lite?sslmode=disable"])
def test_only_tls_neon_connections(monkeypatch, url):
    monkeypatch.setenv("DATABASE_URL", url)
    with pytest.raises(ConfigurationError):
        database_url()


@pytest.mark.parametrize("target,tables,revision,accepted", [
    ("another.neon.tech/lite", [], "", False),
    ("demo.neon.tech/other", [], "", False),
    ("demo.neon.tech/lite", ["users", "other_table"], "", False),
    ("demo.neon.tech/lite", ["alembic_version", "users", "files", "file_chunks"], "unknown_revision", False),
    ("demo.neon.tech/lite", [], "", True),
    ("demo.neon.tech/lite", ["alembic_version", "users", "files", "file_chunks"], "0001_lite", True),
])
def test_migration_preflight(monkeypatch, target, tables, revision, accepted):
    reads = {"SELECT current_database()": "lite", "SELECT current_schema()": "public",
             "SELECT version_num FROM public.alembic_version": revision}
    connection = Mock()
    connection.engine.url = SimpleNamespace(host="demo.neon.tech")
    connection.scalar.side_effect = lambda query: reads[str(query)]
    inspector = Mock()
    inspector.get_table_names.return_value = tables
    inspector.get_view_names.return_value = []
    inspector.get_materialized_view_names.return_value = []
    monkeypatch.setattr(database, "inspect", lambda conn: inspector)
    if accepted:
        database.verify_migration_target(connection, target)
    else:
        with pytest.raises((ValueError, HTTPException)):
            database.verify_migration_target(connection, target)
    connection.execute.assert_not_called()
