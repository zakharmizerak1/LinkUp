"""Migrate the Compose database and grant access to the application tables."""

from alembic import command
from alembic.config import Config

from app import models
from app.database import engine


def main():
    config = Config("alembic.ini")
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
        quote = connection.dialect.identifier_preparer.quote
        tables = ", ".join(f"public.{quote(table.name)}" for table in models.Base.metadata.sorted_tables)
        connection.exec_driver_sql(f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE {tables} TO linkup_app")
        connection.exec_driver_sql(
            "GRANT SELECT ON public.v_activity_capacity, public.v_activity_statistics, public.v_user_ratings, public.v_admin_category_totals TO linkup_app"
        )
        connection.exec_driver_sql("GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO linkup_app")


if __name__ == "__main__":
    main()
