# PostgreSQL MCP Server

Lets an AI assistant answer questions from a PostgreSQL database, without any
way to change it. It uses the Model Context Protocol (MCP), the open standard
that connects AI applications to tools and data.

**Python · MCP SDK · PostgreSQL · pytest**

| Tool | What it does |
| --- | --- |
| `list_tables` | names of the tables and views |
| `describe_table` | columns and types of a table |
| `run_query` | one SELECT query, 100 rows at most |

## How writing is prevented

1. Every query runs in a **read-only transaction**, which is always rolled back.
2. The text must hold **one statement only**, so `COMMIT; DELETE ...` is refused
   by PostgreSQL itself. No list of forbidden words, which is easy to get around.
3. A query that lasts more than 5 seconds is stopped.

This protects the data, but the database account decides what can be *read*.
Give the server an account with access to the useful tables only:

```sql
CREATE ROLE assistant LOGIN PASSWORD 'choose-one';
GRANT USAGE ON SCHEMA public TO assistant;
GRANT SELECT ON orders, customers TO assistant;
```

## Use it

```bash
pip install -r requirements.txt
```

Then declare it in your MCP application, for example in Claude Desktop
(Settings > Developer > Edit Config):

```json
{
  "mcpServers": {
    "postgres": {
      "command": "python",
      "args": ["/full/path/to/server.py"],
      "env": { "DATABASE_URL": "postgresql://assistant:choose-one@localhost:5432/shop" }
    }
  }
}
```

Ask, for example: *"Which city ordered the most in December?"*

## Tests

```bash
pip install -r requirements-dev.txt
pytest   # needs a PostgreSQL, see DATABASE_URL in tests/test_server.py
```

11 tests call the server through the protocol, and it reads a real PostgreSQL.
The write attempts use an account that *is* allowed to write, to prove that the
server blocks them.

## Limits

- The rows that are read are sent to the AI model: do not expose personal data.
- A new database connection is opened for each call, which is enough for one user.

## License

MIT
