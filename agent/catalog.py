"""The catalog text given to the agent (research R4): table and column names with types, nothing else.

Read as the agent role from information_schema, so it lists only what the role is granted. No comment,
no description, no row.
"""

CATALOG_SCHEMAS = ("marts", "semantic")

_QUERY = """
select table_schema, table_name, column_name, data_type
from information_schema.columns
where table_schema = any(%s)
order by table_schema, table_name, ordinal_position
"""


def read_catalog(conn):
    try:
        rows = conn.execute(_QUERY, [list(CATALOG_SCHEMAS)]).fetchall()
    finally:
        conn.rollback()
    tables = {}
    for schema, table, column, data_type in rows:
        tables.setdefault(f"{schema}.{table}", []).append(f"{column} {data_type}")
    return "\n".join(f"{name}({', '.join(cols)})" for name, cols in sorted(tables.items()))
