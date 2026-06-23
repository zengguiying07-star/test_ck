"""Roll up per-upload validation results to spec-kind level (spm+action).

Used by run_pipeline (verified_events_summary.json) and tracking-report-generator.
"""

from __future__ import annotations

from lib.ch_diff_summary import (
    build_ch_diff_by_kind,
    format_field_diff_summary,
    kind_field_diffs_for_key,
)

DEFAULT_CH_IGNORE_FIELDS = frozenset({"signature", "logstreamname"})

_DIM_PASS = frozenset({"pass", "skip"})


def event_key(spm: str, action_name) -> str:
    return f"{spm}/{str(action_name).strip()}"


def strip_compare_event_name(name: str) -> str:
    for prefix in ("[business] ", "[tech] "):
        if name.startswith(prefix):
            return name[len(prefix):]
    return name


def _ch_upload_ok(ev: dict, ignore_fields: frozenset[str]) -> bool:
    status = ev.get("status", "")
    if status == "ok":
        return True
    if status in ("not_found", "not_found_in_ch", "error"):
        return False
    if status != "diff":
        return False
    diffs = ev.get("differences") or []
    if not diffs:
        return True
    for d in diffs:
        field = str(d.get("field", "")).lower()
        if field not in ignore_fields:
            return False
    return True


def _rollup_ch(
    ch_report: dict | None,
    ignore_fields: frozenset[str],
) -> dict[str, dict]:
    """Group CH validation rows by spm+action key."""
    groups: dict[str, dict] = {}
    if not ch_report:
        return groups

    for ev in ch_report.get("events", []):
        spm = str(ev.get("spm", "")).strip()
        action = str(ev.get("action_name", "")).strip()
        if not spm and not action:
            continue
        key = event_key(spm, action) if spm else action
        g = groups.setdefault(key, {
            "ok": 0,
            "diff": 0,
            "not_found": 0,
            "total": 0,
            "issue_fields": set(),
        })
        g["total"] += 1
        status = ev.get("status", "")
        if status in ("not_found", "not_found_in_ch"):
            g["not_found"] += 1
        elif _ch_upload_ok(ev, ignore_fields):
            g["ok"] += 1
        else:
            g["diff"] += 1
            for d in ev.get("differences") or []:
                field = str(d.get("field", "")).lower()
                if field not in ignore_fields:
                    g["issue_fields"].add(field)

    return groups


def _ch_dimension(
    g: dict | None,
    covered: bool,
    ch_field_diffs: list[dict] | None = None,
) -> tuple[str, list[str]]:
    if not covered:
        return "skip", []
    if g is None:
        return "fail", ["CH: 无对账记录"]
    if g["total"] == 0:
        return "fail", ["CH: 无对账记录"]
    if g["not_found"] > 0:
        return "fail", [f"CH: {g['not_found']}/{g['total']} 未入库"]
    if g["diff"] > 0:
        if ch_field_diffs:
            summary = format_field_diff_summary(ch_field_diffs)
            if summary:
                return "partial", [summary]
        fields = ", ".join(sorted(g["issue_fields"])[:3])
        return "partial", [f"CH: {g['diff']}/{g['total']} 字段差异 ({fields})"]
    return "pass", []


def _rollup_compare(
    compare: dict | None,
    platform_mode: str,
) -> dict[str, dict]:
    """Map compare_tracking events to spec keys."""
    result: dict[str, dict] = {}
    if not compare or not compare.get("events"):
        return result
    if platform_mode not in ("both",):
        return result

    for ev in compare["events"]:
        raw_name = ev.get("event_name", "")
        key = strip_compare_event_name(raw_name)
        has_a = bool(ev.get("android"))
        has_i = bool(ev.get("ios"))
        diffs = ev.get("differences") or {}

        issues: list[str] = []
        if not has_a or not has_i:
            status = "missing_side"
            missing = "Android" if not has_a else "iOS"
            issues.append(f"跨端: 仅 {missing} 有数据")
        elif diffs:
            status = "diff"
            sample = list(diffs.keys())[:3]
            issues.append(f"跨端: 参数差异 ({', '.join(sample)})")
        else:
            status = "pass"

        result[key] = {"status": status, "issues": issues}

    return result


def _compare_dimension(
    cmp_info: dict | None,
    platform_mode: str,
    covered: bool,
) -> tuple[str, list[str]]:
    if not covered:
        return "skip", []
    if platform_mode != "both":
        return "skip", []
    if cmp_info is None:
        return "pass", []
    status = cmp_info.get("status", "pass")
    issues = list(cmp_info.get("issues", []))
    return status, issues


def _build_integrity_index(
    integrity: dict | None,
    captured_keys: set[str],
) -> dict[str, list[dict]]:
    """Map integrity violations to spec keys by action_name."""
    index: dict[str, list[dict]] = {k: [] for k in captured_keys}
    if not integrity:
        return index

    key_by_action: dict[str, list[str]] = {}
    for key in captured_keys:
        _, _, action = key.partition("/")
        key_by_action.setdefault(action, []).append(key)

    for v in integrity.get("violations", []):
        action = str(v.get("event", "")).strip()
        if action == "(cross-event)":
            for key in captured_keys:
                index[key].append(v)
            continue
        targets = key_by_action.get(action, [])
        for key in targets:
            index[key].append(v)

    return index


def _integrity_dimension(
    violations: list[dict],
    covered: bool,
) -> tuple[str, list[str]]:
    if not covered:
        return "skip", []
    if not violations:
        return "pass", []
    critical = [v for v in violations if v.get("severity") == "CRITICAL"]
    warning = [v for v in violations if v.get("severity") == "WARNING"]
    if critical:
        sample = critical[0]
        return "fail", [
            f"完整性: {sample.get('field')} {sample.get('issue')} (CRITICAL)"
        ]
    if warning:
        sample = warning[0]
        return "warn", [
            f"完整性: {sample.get('field')} {sample.get('issue')} (WARNING)"
        ]
    return "pass", []


def _overall_status(
    covered: bool,
    ch: str,
    compare: str,
    integrity: str,
) -> str:
    if not covered:
        return "missing"
    if (
        ch in _DIM_PASS
        and compare in _DIM_PASS
        and integrity in _DIM_PASS
    ):
        return "verified"
    return "partial"


def _dim_icon(status: str) -> str:
    return {
        "pass": "✓",
        "skip": "—",
        "partial": "△",
        "diff": "△",
        "warn": "△",
        "fail": "✗",
        "missing": "✗",
        "missing_side": "△",
    }.get(status, "?")


def build_event_verification_matrix(
    doc_coverage: dict | None,
    ch_report: dict | None = None,
    compare: dict | None = None,
    integrity: dict | None = None,
    *,
    ch_ignore_fields: set[str] | frozenset[str] | None = None,
    field_diagnosis: dict | None = None,
    platform_mode: str = "both",
) -> dict:
    """Build kind-level verification matrix for report rendering."""
    ignore = frozenset(ch_ignore_fields or DEFAULT_CH_IGNORE_FIELDS)
    doc_coverage = doc_coverage or {}

    captured_list = doc_coverage.get("captured_events", [])
    missing_list = doc_coverage.get("missing_events", [])
    spec_total = doc_coverage.get("spec_total", 0)

    captured_map = {ev.get("key") or event_key(ev.get("spm", ""), ev.get("action_name", "")): ev
                    for ev in captured_list}
    captured_keys = set(captured_map.keys())

    ch_groups = _rollup_ch(ch_report, ignore)
    ch_diff_by_kind = build_ch_diff_by_kind(
        ch_report,
        ch_ignore_fields=ignore,
        field_diagnosis=field_diagnosis,
    )
    compare_map = _rollup_compare(compare, platform_mode)
    integrity_index = _build_integrity_index(integrity, captured_keys)

    events: list[dict] = []
    counts = {"verified": 0, "partial": 0, "missing": 0}

    for key, ev in sorted(captured_map.items()):
        spm = ev.get("spm", "")
        action = str(ev.get("action_name", ""))
        ch_g = ch_groups.get(key)
        ch_field_diffs = kind_field_diffs_for_key(ch_diff_by_kind, key)
        ch_status, ch_issues = _ch_dimension(ch_g, covered=True, ch_field_diffs=ch_field_diffs)
        cmp_status, cmp_issues = _compare_dimension(compare_map.get(key), platform_mode, True)
        int_status, int_issues = _integrity_dimension(integrity_index.get(key, []), True)

        overall = _overall_status(True, ch_status, cmp_status, int_status)
        issues = (ch_issues + cmp_issues + int_issues)[:3]

        counts[overall] += 1
        events.append({
            "key": key,
            "spm": spm,
            "action_name": action,
            "description": ev.get("description", ""),
            "count": ev.get("count", 0),
            "overall": overall,
            "coverage": "pass",
            "ch": ch_status,
            "compare": cmp_status,
            "integrity": int_status,
            "ch_detail": {
                "ok": ch_g["ok"] if ch_g else 0,
                "diff": ch_g["diff"] if ch_g else 0,
                "not_found": ch_g["not_found"] if ch_g else 0,
            },
            "ch_field_diffs": ch_field_diffs,
            "issues": issues,
        })

    for ev in missing_list:
        key = ev.get("key") or event_key(ev.get("spm", ""), ev.get("action_name", ""))
        counts["missing"] += 1
        events.append({
            "key": key,
            "spm": ev.get("spm", ""),
            "action_name": str(ev.get("action_name", "")),
            "description": ev.get("description", ""),
            "count": 0,
            "overall": "missing",
            "coverage": "missing",
            "ch": "skip",
            "compare": "skip",
            "integrity": "skip",
            "ch_detail": {"ok": 0, "diff": 0, "not_found": 0},
            "issues": [],
            "trigger_hint": ev.get("trigger_hint", ""),
        })

    if not spec_total:
        spec_total = len(events)

    return {
        "summary": {
            "total_spec": spec_total,
            "verified": counts["verified"],
            "partial": counts["partial"],
            "missing": counts["missing"],
            "covered": counts["verified"] + counts["partial"],
            "platform_mode": platform_mode,
            "verification_mode": "full_stack",
        },
        "ch_diff_by_kind": ch_diff_by_kind,
        "events": events,
    }
