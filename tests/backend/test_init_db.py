"""manage.py init-db: перша ініціалізація і повторний запуск, коли пароль ролі linkup_app інший.

Тест працює з окремою базою linkup_init_test. Роль linkup_app спільна для сервера, тому її
пароль і атрибут LOGIN зберігаються перед тестом і відновлюються після нього.
"""

import psycopg
import pytest

import manage
from tests.backend.conftest import SERVER

DB = "linkup_init_test"
OWNER_URL = f"{SERVER}/{DB}"
APP_PASSWORD = "init-test-app-password-1"


@pytest.fixture
def init_database(monkeypatch):
    with psycopg.connect(f"{SERVER}/postgres", autocommit=True) as conn:
        saved = conn.execute("SELECT rolpassword, rolcanlogin FROM pg_authid WHERE rolname = 'linkup_app'").fetchone()
        conn.execute(f"DROP DATABASE IF EXISTS {DB} WITH (FORCE)")
        conn.execute(f"CREATE DATABASE {DB}")
    monkeypatch.setenv("LINKUP_OWNER_DATABASE_URL", OWNER_URL)
    monkeypatch.setenv("LINKUP_DB_APP_PASSWORD", APP_PASSWORD)
    monkeypatch.setenv("DATABASE_URL", f"postgresql://linkup_app:{APP_PASSWORD}@127.0.0.1/{DB}")
    try:
        yield
    finally:
        with psycopg.connect(f"{SERVER}/postgres", autocommit=True) as conn:
            conn.execute(f"DROP DATABASE IF EXISTS {DB} WITH (FORCE)")
            if saved is not None:
                password, can_login = saved
                login = "LOGIN" if can_login else "NOLOGIN"
                conn.execute(psycopg.sql.SQL("ALTER ROLE linkup_app {} PASSWORD {}").format(
                    psycopg.sql.SQL(login), psycopg.sql.Literal(password)))


def snapshot(conn):
    return conn.execute(
        "SELECT (SELECT count(*) FROM users), (SELECT count(*) FROM activities),"
        " (SELECT string_agg(password_hash, ',' ORDER BY id) FROM users)"
    ).fetchone()


def test_rerun_restores_app_role_password_without_touching_data(init_database, monkeypatch):
    monkeypatch.setenv("LINKUP_DEMO_PASSWORD", "init-test-demo-1")
    monkeypatch.setenv("LINKUP_ADMIN_EMAIL", "admin@init-test.linkup")
    monkeypatch.setenv("LINKUP_ADMIN_PASSWORD", "init-test-admin-1")
    manage.init_db()

    # Пароль ролі розійшовся з LINKUP_DB_APP_PASSWORD (як після повторного створення змінних на хостингу).
    with psycopg.connect(OWNER_URL, autocommit=True) as conn:
        conn.execute("ALTER ROLE linkup_app PASSWORD 'some-other-password-1'")
        conn.execute("REVOKE SELECT ON users FROM linkup_app")
        before = snapshot(conn)
    with pytest.raises(psycopg.OperationalError):
        psycopg.connect(OWNER_URL, user="linkup_app", password=APP_PASSWORD).close()

    # Повторний запуск без паролів демо й адміністратора: лише синхронізація ролі.
    for name in ("LINKUP_DEMO_PASSWORD", "LINKUP_ADMIN_EMAIL", "LINKUP_ADMIN_PASSWORD"):
        monkeypatch.delenv(name)
    manage.init_db()

    with psycopg.connect(OWNER_URL, user="linkup_app", password=APP_PASSWORD) as app:
        assert app.execute("SELECT count(*) FROM users").fetchone()[0] == before[0]
        role = app.execute("SELECT rolsuper, rolcreaterole, rolcreatedb FROM pg_roles WHERE rolname = current_user").fetchone()
        assert role == (False, False, False)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            app.execute("DELETE FROM users")
    with psycopg.connect(OWNER_URL) as conn:
        assert snapshot(conn) == before


def test_rerun_rejects_database_url_with_other_password(init_database, monkeypatch):
    monkeypatch.setenv("LINKUP_DEMO_PASSWORD", "init-test-demo-1")
    monkeypatch.setenv("LINKUP_ADMIN_EMAIL", "admin@init-test.linkup")
    monkeypatch.setenv("LINKUP_ADMIN_PASSWORD", "init-test-admin-1")
    manage.init_db()
    monkeypatch.setenv("DATABASE_URL", f"postgresql://linkup_app:wrong-password@127.0.0.1/{DB}")
    with pytest.raises(SystemExit, match="DATABASE_URL"):
        manage.init_db()


def test_without_app_password_existing_schema_is_skipped(init_database, monkeypatch, capsys):
    monkeypatch.setenv("LINKUP_DEMO_PASSWORD", "init-test-demo-1")
    monkeypatch.setenv("LINKUP_ADMIN_EMAIL", "admin@init-test.linkup")
    monkeypatch.setenv("LINKUP_ADMIN_PASSWORD", "init-test-admin-1")
    manage.init_db()
    monkeypatch.delenv("LINKUP_DB_APP_PASSWORD")
    manage.init_db()
    assert "схема вже існує — дані не змінюю" in capsys.readouterr().out
