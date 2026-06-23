"""ClickHouse table schema introspection."""

from __future__ import annotations

_schema_cache: dict[str, set[str]] = {}


def _parse_table_name(table: str) -> tuple[str, str]:
    if "." in table:
        database, name = table.split(".", 1)
        return database, name
    return "default", table


def fetch_table_columns(ch_client, table: str, *, use_cache: bool = True) -> set[str]:
    """Return lowercase column names for a ClickHouse table."""
    if not table:
        return set()
    if use_cache and table in _schema_cache:
        return _schema_cache[table]

    database, name = _parse_table_name(table)
    sql = (
        f"SELECT name FROM system.columns "
        f"WHERE database = '{database}' AND table = '{name}'"
    )
    rows = ch_client.query(sql)
    columns = {str(row.get("name", "")).lower() for row in rows if row.get("name")}
    if use_cache:
        _schema_cache[table] = columns
    return columns


def column_for_field(field: str, columns: set[str]) -> str | None:
    """Return matching column name (lowercase) if field exists as a table column."""
    field_lower = field.lower()
    if field_lower in columns:
        return field_lower
    return None


def clear_schema_cache() -> None:
    _schema_cache.clear()
