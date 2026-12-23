"""Database connection, tables and the two demo customers."""
import os
from pathlib import Path

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://bank:bank@localhost:5433/bank"
)

# Each `with pool.connection()` block is one transaction: it is saved when the
# block ends, and undone completely if anything inside it fails.
pool = ConnectionPool(DATABASE_URL, kwargs={"row_factory": dict_row}, open=False)


def set_up() -> None:
    from app.bank import create_customer

    pool.open(wait=True)
    with pool.connection() as conn:
        conn.execute((Path(__file__).parent / "schema.sql").read_text())
        if conn.execute("select 1 from users limit 1").fetchone() is None:
            create_customer(conn, "Alice Martin", "alice@example.com", "alice-password",
                            {"Everyday": 100_000, "Savings": 500_000})
            create_customer(conn, "Ben Costa", "ben@example.com", "ben-password",
                            {"Everyday": 25_000, "Savings": 0})
