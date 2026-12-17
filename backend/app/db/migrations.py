"""Additive schema changes for tables that already exist.

`Base.metadata.create_all` creates missing tables but never alters existing
ones, so a column added to a model after its table was created (e.g. in Neon)
is added here. Only nullable columns with no default, which every supported
database can add in place without touching existing rows.
"""

import logging

from sqlalchemy import Engine, inspect, text

logger = logging.getLogger("app.db.migrations")

# (table, column, SQL type)
_ADDED_COLUMNS: list[tuple[str, str, str]] = [
    ("support_tickets", "message_id", "VARCHAR(36)"),
    ("support_tickets", "user_comment", "TEXT"),
    ("chat_messages", "cached", "BOOLEAN"),
]


def add_missing_columns(engine: Engine) -> None:
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    with engine.begin() as conn:
        for table, column, sql_type in _ADDED_COLUMNS:
            if table not in tables:
                continue  # create_all will have made it with every column
            existing = {c["name"] for c in inspector.get_columns(table)}
            if column in existing:
                continue
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {sql_type}"))
            logger.info("Added column %s.%s", table, column)
