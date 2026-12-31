from alembic import context
from sqlalchemy import inspect, text
from app.database import engine, Base
from app import models
from app.migrations import MIGRATION_LOCK_KEY

def migrate(connection):
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()

if context.is_offline_mode():
    raise RuntimeError("Use online migration with a backed-up SQLite database")
supplied = context.config.attributes.get("connection")
if supplied is not None:
    migrate(supplied)
else:
    if engine.dialect.name == "sqlite":
        with engine.connect() as connection:
            connection.execute(text("BEGIN IMMEDIATE"))
            tables = set(inspect(connection).get_table_names())
            if tables and "alembic_version" not in tables:
                raise RuntimeError("Legacy database: run python -m app.migrations first")
            migrate(connection)
            connection.commit()
    elif engine.dialect.name == "postgresql":
        with engine.connect() as connection:
            connection.execute(text(f"SELECT pg_advisory_lock({MIGRATION_LOCK_KEY})"))
            connection.commit()
            try:
                with connection.begin():
                    migrate(connection)
            finally:
                connection.rollback()
                connection.execute(text(f"SELECT pg_advisory_unlock({MIGRATION_LOCK_KEY})"))
                connection.commit()
    else:
        raise RuntimeError(f"Unsupported database dialect: {engine.dialect.name}")
