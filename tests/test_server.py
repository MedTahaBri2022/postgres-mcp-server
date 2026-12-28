"""An MCP client calls the server, which reads a real PostgreSQL.

The tests connect with an account that is allowed to write: what stops the
writes here is the server itself.
"""
import json
import os

import psycopg
import pytest
from mcp import Client

os.environ.setdefault("DATABASE_URL", "postgresql://app:app@localhost:5432/shop")
os.environ["QUERY_TIMEOUT_MS"] = "300"

from server import server


@pytest.fixture(autouse=True)
def database():
    with psycopg.connect(os.environ["DATABASE_URL"]) as db:
        db.execute("DROP TABLE IF EXISTS orders")
        db.execute("CREATE TABLE orders (id int PRIMARY KEY, city text NOT NULL, total numeric(10,2), day date)")
        db.execute("INSERT INTO orders SELECT n, 'Rabat', n * 1.5, '2026-12-01' FROM generate_series(1, 150) n")


def count():
    with psycopg.connect(os.environ["DATABASE_URL"]) as db:
        return db.execute("SELECT count(*) FROM orders").fetchone()[0]


async def call(tool, **arguments):
    async with Client(server) as client:
        result = await client.call_tool(tool, arguments)
        return result.is_error, "\n".join(block.text for block in result.content)


async def test_the_three_tools_are_published():
    async with Client(server) as client:
        assert {t.name for t in (await client.list_tools()).tools} == {"list_tables", "describe_table", "run_query"}


async def test_tables_and_columns_are_described():
    assert "orders" in (await call("list_tables"))[1]
    error, text = await call("describe_table", table_name="orders")
    assert not error and "numeric" in text


async def test_a_query_returns_rows_with_dates_and_decimals_as_text():
    error, text = await call("run_query", sql="SELECT total, day FROM orders WHERE id = 1")
    assert not error
    assert json.loads(text) == {"rows": [{"total": "1.50", "day": "2026-12-01"}], "truncated": False}


async def test_long_results_are_cut_and_say_so():
    body = json.loads((await call("run_query", sql="SELECT * FROM orders"))[1])
    assert len(body["rows"]) == 100 and body["truncated"] is True


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM orders",
        "DROP TABLE orders",
        "COMMIT; DELETE FROM orders",
        "WITH gone AS (DELETE FROM orders RETURNING id) SELECT * FROM gone",
        "SET TRANSACTION READ WRITE; DELETE FROM orders",
    ],
)
async def test_writes_are_refused(sql):
    error, _ = await call("run_query", sql=sql)
    assert error and count() == 150


async def test_a_slow_query_is_stopped():
    error, text = await call("run_query", sql="SELECT pg_sleep(5)")
    assert error and "timeout" in text


async def test_a_wrong_name_gives_a_useful_message():
    error, text = await call("run_query", sql="SELECT price FROM orders")
    assert error and 'column "price" does not exist' in text
