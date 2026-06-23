"""Aggregate ClickHouse field diffs by event kind (spm+action)."""

from __future__ import annotations

from collections import Counter, defaultdict

DEFAULT_CH_IGNORE_FIELDS = frozenset({"signature", "logstreamname"})


def event_key(spm: str, action_name) -> str:
    return f"{spm}/{str(action_name).strip()}"

STATUS_LABELS = {
    "missing_in_capture": "抓包缺失",
    "missing_in_ch": "CH缺失",
    "mismatch": "值不一致",
}


def status_label(status: str) -> str:
    return STATUS_LABELS.get(status, status)


def _norm_val(value) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    if text in ("(missing)", ""):
        return ""
    return text


def _display_val(value, *, empty: str = "—") -> str:
    if value is None:
        return empty
    text = str(value).strip()
    if text == "(missing)":
        return "(missing)"
    if not text:
        return empty
    if len(text) > 80:
        return text[:77] + "..."
    return text


def display_diff_value(value, *, empty: str = "—") -> str:
    return _display_val(value, empty=empty)


def format_field_diff_summary(fields: list[dict], *, max_items: int = 3) -> str:
    """Human-readable CH diff summary for verification issues column."""
    if not fields:
        return ""
    parts = []
    for f in fields[:max_items]:
        label = f.get("status_label") or status_label(f.get("status", ""))
        parts.append(f"{f.get('field', '?')} {label} ({f.get('count', 0)}/{f.get('upload_total', 0)})")
    if len(fields) > max_items:
        parts.append(f"+{len(fields) - max_items}")
    return "; ".join(parts)


def build_ch_diff_by_kind(
    ch_report: dict | None,
    *,
    ch_ignore_fields: set[str] | frozenset[str] | None = None,
    field_diagnosis: dict | None = None,
) -> dict:
    """Roll up per-upload CH diffs to spm+action kind level."""
    ignore = frozenset(ch_ignore_fields or DEFAULT_CH_IGNORE_FIELDS)
    if not ch_report:
        return {"summary": {}, "kinds": []}

    from lib.ch_field_diagnosis import diagnosis_by_field

    diag_index = diagnosis_by_field(field_diagnosis)

    kind_uploads: dict[str, list[dict]] = defaultdict(list)
    for ev in ch_report.get("events", []):
        spm = str(ev.get("spm", "")).strip()
        action = str(ev.get("action_name", "")).strip()
        if not spm and not action:
            continue
        key = event_key(spm, action) if spm else action
        kind_uploads[key].append(ev)

    kinds: list[dict] = []
    field_counter: Counter[str] = Counter()

    for key in sorted(kind_uploads):
        uploads = kind_uploads[key]
        spm, _, action = key.partition("/")
        diff_uploads = [u for u in uploads if u.get("status") == "diff" and u.get("differences")]
        if not diff_uploads:
            continue

        # field -> pattern_key -> {count, captured, ch, status}
        field_patterns: dict[str, dict[tuple, dict]] = defaultdict(dict)
        for upload in diff_uploads:
            for d in upload.get("differences") or []:
                field = str(d.get("field", "")).lower()
                if field in ignore:
                    continue
                status = d.get("status", "")
                cap = _norm_val(d.get("captured"))
                ch = _norm_val(d.get("clickhouse"))
                pattern_key = (status, cap, ch)
                bucket = field_patterns[field].setdefault(
                    pattern_key,
                    {
                        "field": field,
                        "status": status,
                        "status_label": status_label(status),
                        "captured_sample": d.get("captured"),
                        "ch_sample": d.get("clickhouse"),
                        "count": 0,
                    },
                )
                bucket["count"] += 1

        fields_out: list[dict] = []
        upload_total = len(uploads)
        for field in sorted(field_patterns):
            patterns = list(field_patterns[field].values())
            total_count = sum(p["count"] for p in patterns)
            primary = patterns[0]
            multi_value = len(patterns) > 1
            field_entry = {
                "field": field,
                "status": primary["status"],
                "status_label": primary["status_label"],
                "captured_sample": primary["captured_sample"],
                "ch_sample": primary["ch_sample"],
                "count": total_count,
                "upload_total": upload_total,
                "multi_value": multi_value,
                "pattern_count": len(patterns),
            }
            if primary["status"] == "missing_in_ch":
                diag = diag_index.get(field)
                if diag:
                    field_entry["hint"] = diag.get("hint")
                    field_entry["suggested_action"] = diag.get("suggested_action")
                    field_entry["suggested_action_label"] = diag.get("suggested_action_label")
                    field_entry["expected_storage"] = diag.get("schema", {}).get("expected_storage")
            fields_out.append(field_entry)
            field_counter[field] += total_count

        if not fields_out:
            continue

        kinds.append({
            "key": key,
            "spm": spm,
            "action_name": action,
            "upload_total": upload_total,
            "diff_uploads": len(diff_uploads),
            "fields": fields_out,
        })

    summary = {
        "kinds_with_diff": len(kinds),
        "total_field_patterns": sum(len(k["fields"]) for k in kinds),
        "top_fields": [{"field": f, "count": c} for f, c in field_counter.most_common(10)],
    }
    return {"summary": summary, "kinds": kinds}


def kind_field_diffs_for_key(ch_diff_by_kind: dict | None, key: str) -> list[dict]:
    """Lookup aggregated field diffs for a single event kind."""
    if not ch_diff_by_kind:
        return []
    for kind in ch_diff_by_kind.get("kinds", []):
        if kind.get("key") == key:
            return kind.get("fields", [])
    return []
