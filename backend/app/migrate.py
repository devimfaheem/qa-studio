"""Tiny additive column migrations for existing databases (until Alembic, milestone 7)."""
from sqlalchemy import Engine, inspect, text

ADDED = [("test_cases", "description", "TEXT")]


def run(engine: Engine) -> None:
    for table, column, ddl in ADDED:
        insp = inspect(engine)
        if insp.has_table(table) and column not in [c["name"] for c in insp.get_columns(table)]:
            with engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl} NULL"))
