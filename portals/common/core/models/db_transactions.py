"""Nested repository operations share the outer commit on SQLite and PostgreSQL."""
from contextlib import contextmanager


@contextmanager
def transaction_cursor(conn, local):
    depth = getattr(local, "transaction_depth", 0)
    marker = f"portal_nested_{depth}"
    cursor = conn.cursor()
    if depth:
        # SQLite RELEASE would commit an outermost savepoint if the parent has
        # only read so far. psycopg2 opens its transaction on the first command.
        if getattr(conn, "in_transaction", None) is False:
            cursor.execute("BEGIN")
        cursor.execute(f"SAVEPOINT {marker}")
    local.transaction_depth = depth + 1
    try:
        yield cursor
        if depth:
            cursor.execute(f"RELEASE SAVEPOINT {marker}")
        else:
            conn.commit()
    except BaseException:
        if depth:
            cursor.execute(f"ROLLBACK TO SAVEPOINT {marker}")
            cursor.execute(f"RELEASE SAVEPOINT {marker}")
        else:
            conn.rollback()
        raise
    finally:
        local.transaction_depth = depth
