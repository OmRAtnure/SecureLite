from functools import lru_cache

from fastapi import HTTPException
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session

from .config import database_url


@lru_cache
def engine():
    return create_engine(database_url(), pool_pre_ping=True, hide_parameters=True,
                         connect_args={"connect_timeout": 8})


def require_lite_schema(connection):
    revision = connection.scalar(text("SELECT version_num FROM public.alembic_version"))
    if revision != "0001_lite" or connection.scalar(text("SELECT current_schema()")) != "public":
        raise HTTPException(503, "The Lite database schema is unavailable")


def verify_migration_target(connection, expected):
    """Read the actual target and schema before Alembic can issue any DDL."""
    database = connection.scalar(text("SELECT current_database()"))
    actual = f"{connection.engine.url.host}/{database}"
    if actual != expected or connection.scalar(text("SELECT current_schema()")) != "public":
        raise ValueError("Select the dedicated Lite endpoint/database with -x target=HOST/DATABASE")
    inspector = inspect(connection)
    tables = set(inspector.get_table_names(schema="public"))
    if inspector.get_view_names(schema="public") or inspector.get_materialized_view_names(schema="public"):
        raise ValueError("Unexpected views in the Lite target")
    if tables:
        if tables != {"alembic_version", "users", "files", "file_chunks"}:
            raise ValueError("The Lite initial migration needs an empty public schema")
        require_lite_schema(connection)


def session():
    with Session(engine(), expire_on_commit=False) as db:
        require_lite_schema(db)
        yield db


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Verify the Lite target in a read-only transaction.")
    parser.add_argument("target", help="endpoint-host/database from the dedicated Lite database in Neon")
    try:
        target = parser.parse_args().target
        with engine().begin() as connection:
            connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            verify_migration_target(connection, target)
    except Exception:
        raise SystemExit("Verification failed. Check the dedicated Lite target, credentials and public schema.") from None
    print("Verified the selected Lite target and schema.")
