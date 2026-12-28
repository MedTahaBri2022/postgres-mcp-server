"""MCP server that lets an AI assistant read a PostgreSQL database, and only read it.

    DATABASE_URL=postgresql://... python server.py
"""
import os

import psycopg
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from psycopg.rows import dict_row

MAX_ROWS = 100
TIMEOUT_MS = int(os.environ.get("QUERY_TIMEOUT_MS", "5000"))

server = MCPServer("postgres-read-only")


def read(sql: str, params: tuple | None = None, limit: int = MAX_ROWS) -> list[dict]:
    """Runs one statement in a read-only transaction that is always rolled back."""
    try:
        with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as connection:
            connection.read_only = True
            connection.execute("SELECT set_config('statement_timeout', %s, true)", [str(TIMEOUT_MS)])
            # prepare=True: PostgreSQL then refuses several statements in one text,
            # so "COMMIT; DELETE ..." cannot leave the read-only transaction.
            cursor = connection.execute(sql, params, prepare=True)
            rows = cursor.fetchmany(limit) if cursor.description else []
            connection.rollback()
            return rows
    except psycopg.Error as error:
        # The assistant reads this message and can correct its query.
        raise ToolError(f"PostgreSQL refused the query: {error.diag.message_primary or error}") from error


@server.tool()
def list_tables() -> list[dict]:
    """Lists the tables and views that can be read."""
    return read(
        """SELECT table_schema, table_name, table_type FROM information_schema.tables
            WHERE table_schema NOT IN ('pg_catalog', 'information_schema') ORDER BY 1, 2""",
        limit=500,
    )


@server.tool()
def describe_table(table_name: str, table_schema: str = "public") -> list[dict]:
    """Gives the columns of a table, with their types."""
    columns = read(
        """SELECT column_name, data_type, is_nullable FROM information_schema.columns
            WHERE table_schema = %s AND table_name = %s ORDER BY ordinal_position""",
        (table_schema, table_name),
        limit=500,
    )
    if not columns:
        raise ToolError(f"No table {table_schema}.{table_name}. Call list_tables to see the names.")
    return columns


@server.tool()
def run_query(sql: str) -> dict:
    """Runs one SELECT query. At most 100 rows are returned."""
    rows = read(sql, limit=MAX_ROWS + 1)
    return {
        "rows": [{key: _simple(value) for key, value in row.items()} for row in rows[:MAX_ROWS]],
        "truncated": len(rows) > MAX_ROWS,
    }


def _simple(value):
    """Dates, decimals and other types without a JSON equivalent become text."""
    return value if isinstance(value, str | int | float | bool | None | list | dict) else str(value)


if __name__ == "__main__":
    server.run()
