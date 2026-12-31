"""Upgrade fresh, Day 1, or Day 2 SQLite databases without deleting rows."""
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session
from app.config import ROOT
from migrations.legacy_schema import Base, Category, Product

MIGRATION_LOCK_KEY = 731204

def initialize_database(engine):
    if engine.dialect.name not in {"sqlite", "postgresql"}:
        raise RuntimeError(f"Unsupported database dialect: {engine.dialect.name}")
    cfg = Config(str(ROOT / "alembic.ini"))
    with engine.connect() as connection:
        cfg.attributes["connection"] = connection
        if engine.dialect.name == "sqlite":
            connection.execute(text("BEGIN IMMEDIATE"))
            tables = set(inspect(connection).get_table_names())
            if "alembic_version" not in tables and tables:
                if "products" not in tables or not tables.issubset(Base.metadata.tables):
                    raise RuntimeError("Unknown legacy schema; back up and inspect before migration")
                columns = {c["name"] for c in inspect(connection).get_columns("products")}
                expected = set(Product.__table__.columns.keys())
                if columns not in (expected, expected - {"supplier_id"}):
                    raise RuntimeError("Unexpected product schema; migration stopped")
                for name in tables - {"products"}:
                    if set(Base.metadata.tables[name].columns.keys()) != {c["name"] for c in inspect(connection).get_columns(name)}:
                        raise RuntimeError(f"Unexpected legacy schema: {name}")
                Base.metadata.create_all(connection)
                if "supplier_id" not in columns:
                    connection.execute(text("ALTER TABLE products ADD COLUMN supplier_id INTEGER REFERENCES suppliers(id)"))
                with Session(connection) as db:
                    from sqlalchemy import select
                    known = set(db.scalars(select(Category.name_key)))
                    for name in db.scalars(select(Product.category).distinct()):
                        if name.casefold() not in known:
                            db.add(Category(name_en=name, name_hi="", name_key=name.casefold()))
                            known.add(name.casefold())
                    db.commit()
                command.stamp(cfg, "0002_catalogue")
            command.upgrade(cfg, "head")
            connection.commit()
        else:
            connection.execute(text(f"SELECT pg_advisory_lock({MIGRATION_LOCK_KEY})"))
            connection.commit()
            try:
                with connection.begin():
                    command.upgrade(cfg, "head")
            except BaseException:
                connection.rollback()
                raise
            finally:
                connection.execute(text(f"SELECT pg_advisory_unlock({MIGRATION_LOCK_KEY})"))
                connection.commit()

if __name__ == "__main__":
    from app.database import engine
    initialize_database(engine)
    print("Database upgraded to Day 3")
