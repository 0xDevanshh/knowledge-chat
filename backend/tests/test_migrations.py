from sqlalchemy import create_engine, inspect, text

from app.db.migrations import add_missing_columns


def test_adds_missing_ticket_columns_once(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.begin() as conn:
        # support_tickets as it was first created, before message_id/user_comment.
        conn.execute(text("CREATE TABLE support_tickets (id CHAR(32) PRIMARY KEY, user_id VARCHAR, query TEXT)"))
        conn.execute(text("INSERT INTO support_tickets VALUES ('abc', 'u', 'q')"))

    add_missing_columns(engine)
    add_missing_columns(engine)  # idempotent

    columns = {c["name"] for c in inspect(engine).get_columns("support_tickets")}
    assert {"message_id", "user_comment"} <= columns
    with engine.connect() as conn:
        assert conn.execute(text("SELECT user_id, message_id, user_comment FROM support_tickets")).all() == [("u", None, None)]


def test_skips_tables_that_do_not_exist(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'empty.db'}")
    add_missing_columns(engine)
    assert inspect(engine).get_table_names() == []
