"""Diagnose missing_in_ch field gaps against ClickHouse schema and row probes."""

from __future__ import annotations

import json
import re
from collections import defaultdict

from lib.constants import SERVER_ONLY_FIELDS

SUGGESTED_ACTION_LABELS: dict[str, str] = {
    "check_etl_column_mapping": "检查 ETL 是否写入对应独立列",
    "fix_nested_path_or_flatten": "检查 extra 嵌套路径与抓包展平规则是否一致",
    "check_field_alias": "检查字段别名映射（驼峰/下划线）",
    "check_etl_extra_drop": "检查 ETL 是否丢弃 extra 中的该字段",
    "check_etl_filter_rules": "检查 ETL 条件过滤规则",
    "add_to_ignore_fields": "预期差异，可加入 --ignore-fields",
    "check_etl_mapping": "检查 ETL 入库映射",
}


def action_label(action: str) -> str:
    return SUGGESTED_ACTION_LABELS.get(action, action)


def collect_leaf_paths(obj, parent: str = "") -> list[str]:
    """Collect dot-separated leaf paths from a nested dict."""
    paths: list[str] = []
    if not isinstance(obj, dict):
        return paths
    for key, value in obj.items():
        path = f"{parent}.{key}" if parent else str(key)
        if isinstance(value, dict):
            paths.extend(collect_leaf_paths(value, path))
        else:
            paths.append(path)
    return paths


def _snake_to_camel(name: str) -> str:
    parts = name.split("_")
    if len(parts) <= 1:
        return name
    return parts[0] + "".join(p.capitalize() for p in parts[1:])


def _camel_to_snake(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


def find_similar_keys(field: str, keys: set[str]) -> list[str]:
    """Find keys that may be aliases of field (camelCase / snake_case)."""
    field_lower = field.lower()
    candidates = {
        field_lower,
        _snake_to_camel(field_lower),
        _camel_to_snake(field),
    }
    candidates = {c.lower() for c in candidates if c}
    return sorted(k for k in keys if k.lower() in candidates and k.lower() != field_lower)


def nested_paths_for_field(field: str, nested_paths: list[str]) -> list[str]:
    """Paths in extra that may correspond to a top-level capture field."""
    field_lower = field.lower()
    found: list[str] = []
    for path in nested_paths:
        path_lower = path.lower()
        if path_lower == field_lower or path_lower.endswith(f".{field_lower}"):
            found.append(path)
    return sorted(set(found))


def build_ch_probe(ch_row: dict) -> dict:
    """Lightweight probe from a raw ClickHouse row (columns + extra keys)."""
    row = dict(ch_row)
    extra_str = row.get("extra", "{}")
    try:
        extra = json.loads(extra_str) if extra_str else {}
    except (json.JSONDecodeError, TypeError):
        extra = {}
    if not isinstance(extra, dict):
        extra = {}

    extra_top_keys = [str(k).lower() for k in extra.keys()]
    nested_paths = [p.lower() for p in collect_leaf_paths(extra)]

    skip_cols = {"extra"}
    non_empty_columns: list[str] = []
    for key, value in row.items():
        if str(key).lower() in skip_cols:
            continue
        if value is None:
            continue
        text = str(value).strip()
        if text and text.lower() not in ("null", "none"):
            non_empty_columns.append(str(key).lower())

    return {
        "extra_top_keys": extra_top_keys,
        "nested_paths": nested_paths,
        "non_empty_columns": non_empty_columns,
    }


def diagnose_missing_field(
    field: str,
    *,
    columns: set[str],
    probes: list[dict],
    server_only_fields: set[str] | frozenset[str] | None = None,
) -> dict:
    """Produce diagnosis for one missing_in_ch field."""
    server_only = frozenset(server_only_fields or SERVER_ONLY_FIELDS)
    field_lower = field.lower()
    in_column = field_lower in columns
    column_name = field_lower if in_column else None
    expected_storage = "column" if in_column else "extra"

    matched_rows = len(probes)
    rows_with_field_in_extra = 0
    rows_with_field_in_column = 0
    all_extra_top: set[str] = set()
    all_nested: list[str] = []

    for probe in probes:
        extra_top = {str(k).lower() for k in probe.get("extra_top_keys", [])}
        nested = [str(p).lower() for p in probe.get("nested_paths", [])]
        non_empty_cols = {str(k).lower() for k in probe.get("non_empty_columns", [])}

        all_extra_top.update(extra_top)
        all_nested.extend(nested)

        if field_lower in extra_top:
            rows_with_field_in_extra += 1
        if field_lower in non_empty_cols:
            rows_with_field_in_column += 1

    nested_found = nested_paths_for_field(field_lower, all_nested)
    similar_keys = find_similar_keys(field_lower, all_extra_top)
    in_extra_top_level = field_lower in all_extra_top

    schema = {
        "in_column": in_column,
        "column_name": column_name,
        "expected_storage": expected_storage,
    }
    row_probe = {
        "in_extra_top_level": in_extra_top_level,
        "nested_paths_found": nested_found,
        "similar_keys": similar_keys,
    }
    sample_stats = {
        "matched_rows": matched_rows,
        "rows_with_field_in_extra": rows_with_field_in_extra,
        "rows_with_field_in_column": rows_with_field_in_column,
    }

    if field_lower in server_only:
        return _result(
            field_lower,
            schema,
            row_probe,
            sample_stats,
            hint="该字段为 CK 服务端独有字段，抓包侧缺失属预期",
            suggested_action="add_to_ignore_fields",
        )

    if in_column and rows_with_field_in_column == 0:
        return _result(
            field_lower,
            schema,
            row_probe,
            sample_stats,
            hint=f"表有独立列 {column_name}，但 {matched_rows} 条匹配行均未写入",
            suggested_action="check_etl_column_mapping",
        )

    if nested_found:
        return _result(
            field_lower,
            schema,
            row_probe,
            sample_stats,
            hint=(
                f"extra 中存在嵌套路径 {nested_found[0]}，"
                f"可能与抓包顶层字段 {field_lower} 的展平路径不一致"
            ),
            suggested_action="fix_nested_path_or_flatten",
        )

    if similar_keys:
        return _result(
            field_lower,
            schema,
            row_probe,
            sample_stats,
            hint=f"extra 中存在相似键 {', '.join(similar_keys)}，疑似字段别名不一致",
            suggested_action="check_field_alias",
        )

    if 0 < rows_with_field_in_extra < matched_rows:
        return _result(
            field_lower,
            schema,
            row_probe,
            sample_stats,
            hint=f"仅 {rows_with_field_in_extra}/{matched_rows} 行 extra 含该字段，疑似条件写入或过滤",
            suggested_action="check_etl_filter_rules",
        )

    if rows_with_field_in_extra == 0 and matched_rows > 0:
        if in_column:
            hint = (
                f"字段为表列 {column_name}，但匹配行中列与 extra 均未出现有效值"
            )
            action = "check_etl_column_mapping"
        else:
            hint = (
                f"字段不在表列中，预期写入 extra；"
                f"{matched_rows} 条匹配行 extra 均无此键，疑似 ETL 未落库"
            )
            action = "check_etl_extra_drop"
        return _result(field_lower, schema, row_probe, sample_stats, hint=hint, suggested_action=action)

    storage = "独立列" if in_column else "extra"
    return _result(
        field_lower,
        schema,
        row_probe,
        sample_stats,
        hint=f"字段预期落库位置为 {storage}，当前行未找到对应值",
        suggested_action="check_etl_mapping",
    )


def _result(
    field: str,
    schema: dict,
    row_probe: dict,
    sample_stats: dict,
    *,
    hint: str,
    suggested_action: str,
) -> dict:
    return {
        "field": field,
        "status": "missing_in_ch",
        "schema": schema,
        "row_probe": row_probe,
        "sample_stats": sample_stats,
        "hint": hint,
        "suggested_action": suggested_action,
        "suggested_action_label": action_label(suggested_action),
    }


def _collect_field_probes(ch_report: dict) -> dict[str, list[dict]]:
    """field -> list of ch_probe dicts from events with that missing_in_ch diff."""
    field_probes: dict[str, list[dict]] = defaultdict(list)
    for event in ch_report.get("events", []):
        if event.get("status") != "diff":
            continue
        probe = event.get("ch_probe")
        if not probe:
            continue
        missing_fields = {
            str(d.get("field", "")).lower()
            for d in (event.get("differences") or [])
            if d.get("status") == "missing_in_ch"
        }
        for field in missing_fields:
            field_probes[field].append(probe)
    return field_probes


def build_ch_field_diagnosis(
    ch_report: dict | None,
    schema_by_table: dict[str, set[str]] | None = None,
) -> dict:
    """Build field-level diagnosis report for all missing_in_ch patterns."""
    if not ch_report:
        return {"summary": {}, "fields": []}

    schema_by_table = schema_by_table or {}
    default_table = ch_report.get("ch_table", "")
    field_probes = _collect_field_probes(ch_report)

    # Also map fields to tables from events
    field_tables: dict[str, set[str]] = defaultdict(set)
    for event in ch_report.get("events", []):
        if event.get("status") != "diff":
            continue
        tbl = event.get("ch_table") or default_table
        for diff in event.get("differences") or []:
            if diff.get("status") == "missing_in_ch":
                field_tables[str(diff.get("field", "")).lower()].add(tbl)

    diagnoses: list[dict] = []
    action_counter: dict[str, int] = defaultdict(int)

    for field in sorted(field_probes.keys()):
        probes = field_probes[field]
        tables = field_tables.get(field) or {default_table}
        columns: set[str] = set()
        for tbl in tables:
            if tbl and tbl in schema_by_table:
                columns |= schema_by_table[tbl]

        diagnosis = diagnose_missing_field(field, columns=columns, probes=probes)
        diagnosis["tables"] = sorted(t for t in tables if t)
        diagnosis["occurrence_count"] = len(probes)
        diagnoses.append(diagnosis)
        action_counter[diagnosis["suggested_action"]] += 1

    top_fields = sorted(diagnoses, key=lambda d: d.get("occurrence_count", 0), reverse=True)[:10]
    summary = {
        "fields_diagnosed": len(diagnoses),
        "top_fields": [
            {
                "field": d["field"],
                "count": d.get("occurrence_count", 0),
                "suggested_action": d.get("suggested_action"),
                "hint": d.get("hint"),
            }
            for d in top_fields
        ],
        "action_distribution": [
            {"action": action, "count": count, "label": action_label(action)}
            for action, count in sorted(action_counter.items(), key=lambda x: -x[1])
        ],
    }
    return {"summary": summary, "fields": diagnoses}


def diagnosis_by_field(ch_field_diagnosis: dict | None) -> dict[str, dict]:
    """Index diagnosis entries by field name."""
    if not ch_field_diagnosis:
        return {}
    return {str(item.get("field", "")).lower(): item for item in ch_field_diagnosis.get("fields", [])}
