import os

import psycopg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://app:app@localhost:5432/app_test",
)

_admin_url, _db_name = TEST_DATABASE_URL.rsplit("/", 1)
with psycopg.connect(
    _admin_url.replace("postgresql+psycopg://", "postgresql://") + "/postgres",
    autocommit=True,
) as _conn:
    if (
        _conn.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (_db_name,)
        ).fetchone()
        is None
    ):
        _conn.execute(f'CREATE DATABASE "{_db_name}"')

os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["BASE_URL"] = "http://localhost:8080"

from app.db import get_session  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402

engine = create_engine(TEST_DATABASE_URL)
Base.metadata.create_all(engine)


@pytest.fixture
def db_session():
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def client(db_session):
    def _override():
        yield db_session

    app.dependency_overrides[get_session] = _override
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
