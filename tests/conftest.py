import os
import secrets
from uuid import uuid4

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, make_url
from sqlalchemy.schema import CreateSchema, DropSchema

os.environ.setdefault("LINKUP_SECRET", secrets.token_urlsafe(48))
# The TestClient talks plain HTTP to http://testserver, so the suite runs in explicit development mode.
os.environ.setdefault("LINKUP_ENV", "development")
# Листи лишаються в пам'яті процесу (app.mailer.OUTBOX): тести читають з них посилання підтвердження.
os.environ.setdefault("LINKUP_MAIL_BACKEND", "memory")


@pytest.fixture(autouse=True)
def _empty_outbox():
    from app import mailer
    mailer.OUTBOX.clear()
    yield
    mailer.OUTBOX.clear()


@pytest.fixture
def postgres_engine():
    value = os.getenv("LINKUP_TEST_POSTGRES_URL")
    if not value:
        pytest.skip("Set LINKUP_TEST_POSTGRES_URL to exercise PostgreSQL.")
    url = make_url(value)
    if url.drivername != "postgresql+psycopg":
        pytest.fail("LINKUP_TEST_POSTGRES_URL must use postgresql+psycopg.")

    schema = f"linkup_test_{uuid4().hex}"
    admin = create_engine(url)
    try:
        with admin.begin() as connection:
            connection.execute(CreateSchema(schema))
        engine = create_engine(url, connect_args={"options": f"-csearch_path={schema}"})
        try:
            yield engine
        finally:
            engine.dispose()
            with admin.begin() as connection:
                connection.execute(DropSchema(schema, cascade=True))
    finally:
        admin.dispose()


@pytest.fixture
def alembic_config(postgres_engine):
    config = Config("alembic.ini")
    with postgres_engine.connect() as connection:
        config.attributes["connection"] = connection
        yield config
