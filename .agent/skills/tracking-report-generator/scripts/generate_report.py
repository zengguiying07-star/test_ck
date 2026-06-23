#!/usr/bin/env python3
"""Generate a Markdown tracking validation report by consolidating data from
multiple pipeline stages: platform comparison, ClickHouse reconciliation,
and optional document compliance.

This is a DATA AGGREGATOR — it does not perform diff analysis or query CH.
All analysis is done upstream by compare_tracking.py and validate_clickhouse.py.

Usage:
  python3 generate_report.py \\
    --android android_capture.json \\
    --ios ios_capture.json \\
    --compare compare_output.json \\
    --ch-report validation_report.json \\
    [--doc tracking_doc.md] \\
    [--output report.md] \\
    [--title "My Report"]
"""

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

VALIDATOR_SCRIPTS = Path(__file__).resolve().parent.parent.parent / "tracking-validator" / "scripts"
REPORT_SCRIPTS = Path(__file__).resolve().parent
if VALIDATOR_SCRIPTS.exists() and str(VALIDATOR_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(VALIDATOR_SCRIPTS))
if str(REPORT_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(REPORT_SCRIPTS))

from report_labels import (
    LABEL_CAPTURE_COUNT_COL,
    LABEL_CAPTURE_EVENT_COUNT,
    LABEL_KIND_DUP_TRIGGER,
    LABEL_TRACEID_DUP_COUNT,
    LABEL_TRACEID_MULTI_SUCCESS,
    SECTION_TRACEID_DUP,
    TRACEID_DUP_INTRO,
    capture_overview_bullet,
    render_metric_glossary_md,
)

# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def parse_args():
    p = argparse.ArgumentParser(
        description="Generate Markdown tracking validation report"
    )
    p.add_argument("--bundle",
                   help="report_bundle.json from run_pipeline.py (auto-fills all artifact paths)")
    p.add_argument("--android",
                   help="Android raw capture JSON (NDJSON or array)")
    p.add_argument("--ios",
                   help="iOS raw capture JSON (NDJSON or array)")
    p.add_argument("--compare",
                   help="compare_tracking.py output JSON")
    p.add_argument("--ch-report",
                   help="validate_clickhouse.py output JSON (optional)")
    p.add_argument("--doc",
                   help="Tracking document Markdown (optional)")
    p.add_argument("--output", "-o",
                   help="Output file path (default: ./tracking_report.md)")
    p.add_argument("--title", default=None,
                   help="Report title (default: from bundle or '埋点验证报告')")
    p.add_argument("--timeliness",
                   help="check_timeliness.py output JSON (optional)")
    p.add_argument("--privacy",
                   help="check_privacy.py output JSON (optional)")
    p.add_argument("--sequence",
                   help="check_event_sequence.py output JSON (optional)")
    p.add_argument("--reliability",
                   help="check_reliability.py output JSON (optional)")
    p.add_argument("--coverage",
                   help="check_coverage.py output JSON (optional)")
    p.add_argument("--integrity",
                   help="check_data_integrity.py output JSON (optional)")
    p.add_argument("--doc-coverage",
                   help="doc_coverage_summary.json from run_pipeline (optional)")
    p.add_argument("--no-auto-detect", action="store_true",
                   help="Disable auto-detection of check result files in reports/")
    p.add_argument("--preview", action="store_true",
                   help="Generate a compact preview for confirmation, not the full report")
    return p.parse_args()


# ---------------------------------------------------------------------------
# Bundle loading
# ---------------------------------------------------------------------------

_BUNDLE_ARTIFACT_MAP = {
    "android_capture": "android",
    "ios_capture": "ios",
    "compare": "compare",
    "ch_report": "ch_report",
    "reliability": "reliability",
    "timeliness": "timeliness",
    "privacy": "privacy",
    "sequence": "sequence",
    "coverage": "coverage",
    "doc_coverage": "doc_coverage",
    "doc": "doc",
    "integrity": "integrity",
    "verified_events": "verified_events",
}


def apply_bundle(args):
    """Load report_bundle.json and fill in any unset artifact paths on args."""
    if not args.bundle:
        return
    bundle_path = Path(args.bundle).resolve()
    if not bundle_path.exists():
        print(f"WARNING: Bundle file not found: {args.bundle}", file=sys.stderr)
        return

    with open(bundle_path) as f:
        bundle = json.load(f)

    bundle_dir = bundle_path.parent

    # Fill title from bundle if not explicitly set
    if args.title is None and bundle.get("title"):
        args.title = bundle["title"]

    # Fill artifact paths (bundle values are relative to bundle_dir)
    artifacts = bundle.get("artifacts", {})
    for bundle_key, arg_name in _BUNDLE_ARTIFACT_MAP.items():
        rel_path = artifacts.get(bundle_key)
        if not rel_path:
            continue
        # Only fill if not already set via explicit CLI argument
        current = getattr(args, arg_name, None)
        if current:
            continue
        abs_path = (bundle_dir / rel_path).resolve()
        if abs_path.exists():
            setattr(args, arg_name, str(abs_path))
        else:
            print(f"[bundle] artifact '{bundle_key}' not found: {abs_path}",
                  file=sys.stderr)

    # Propagate include_tech flag
    if not hasattr(args, "include_tech"):
        args.include_tech = bundle.get("include_tech", False)

    # Inline doc_coverage_summary from bundle (preferred over artifact file)
    if bundle.get("doc_coverage_summary"):
        args.doc_coverage_summary = bundle["doc_coverage_summary"]

    if bundle.get("verified_events_summary"):
        args.verified_events_summary = bundle["verified_events_summary"]

    args.bundle_platform = bundle.get("platform", "both")
    args._bundle_data = bundle

    print(f"[bundle] Loaded from {bundle_path}", file=sys.stderr)


# ---------------------------------------------------------------------------
# Auto-detection of check results
# ---------------------------------------------------------------------------

_CHECK_FILES = {
    "reliability": "reliability_report.json",
    "timeliness": "timeliness_report.json",
    "privacy": "privacy_report.json",
    "sequence": "sequence_report.json",
    "coverage": "coverage_report.json",
    "integrity": "integrity_report.json",
}


def _infer_reports_dir(args) -> Path | None:
    """Infer the reports directory from input file paths."""
    for path_attr in ["compare", "ch_report", "android", "ios"]:
        p = getattr(args, path_attr.replace("-", "_"), None)
        if not p:
            continue
        resolved = Path(p).resolve()
        # Check if path is inside captures/<session>/<subdir>/
        parts = resolved.parts
        for i, part in enumerate(parts):
            if part == "captures" and i + 2 < len(parts):
                session_dir = Path(*parts[:i + 2])
                reports_dir = session_dir / "reports"
                if reports_dir.exists():
                    return reports_dir
    return None


def auto_detect_checks(args) -> dict[str, str]:
    """Auto-detect check result files. Returns {check_type: file_path} for
    any results found that aren't already explicitly specified."""
    detected = {}

    reports_dir = _infer_reports_dir(args)
    if not reports_dir:
        return detected

    # First try manifest file (written by run_all_checks.py)
    manifest_path = reports_dir / "checks_manifest.json"
    if manifest_path.exists():
        try:
            with open(manifest_path) as f:
                manifest = json.load(f)
            for check_type, path in manifest.items():
                if check_type in _CHECK_FILES and Path(path).exists():
                    detected[check_type] = path
        except (json.JSONDecodeError, OSError):
            pass

    # Fallback: scan for known filenames
    for check_type, filename in _CHECK_FILES.items():
        if check_type in detected:
            continue
        candidate = reports_dir / filename
        if candidate.exists() and candidate.stat().st_size > 2:
            detected[check_type] = str(candidate)

    return detected


# ---------------------------------------------------------------------------
# Load helpers
# ---------------------------------------------------------------------------

def load_json(path: str):
    """Load a JSON file. Supports: JSON object, JSON array, NDJSON.
    Returns list, dict, or None."""
    try:
        with open(path) as f:
            raw = f.read()
    except FileNotFoundError:
        print(f"WARNING: File not found: {path}", file=sys.stderr)
        return None

    stripped = raw.strip()
    if not stripped:
        return None

    # JSON array
    if stripped.startswith("["):
        try:
            return json.loads(stripped)
        except json.JSONDecodeError as e:
            print(f"WARNING: Could not parse {path}: {e}", file=sys.stderr)
            return None

    # Try single JSON object
    if stripped.startswith("{"):
        try:
            return json.loads(stripped)
        except json.JSONDecodeError:
            pass  # Fall through to NDJSON

    # NDJSON (one JSON per line)
    items = []
    for line in stripped.split("\n"):
        line = line.strip()
        if not line:
            continue
        try:
            items.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    if items:
        return items

    print(f"WARNING: Could not parse {path} (unrecognized format)", file=sys.stderr)
    return None


def count_capture(path: str, platform_label: str = "",
                  include_tech: bool = True) -> dict:
    """Count events per platform and report type from raw capture file.

    platform_label: fallback when _platform field is missing ("android" or "ios").
    include_tech: when False, skip tech events from counts entirely.

    Returns dict with keys:
      android, ios, android_business, android_tech, ios_business, ios_tech
    """
    counts = {
        "android": 0, "ios": 0,
        "android_business": 0, "android_tech": 0, "android_unknown": 0,
        "ios_business": 0, "ios_tech": 0, "ios_unknown": 0,
    }
    data = load_json(path)
    if not data:
        return counts

    for entry in (data if isinstance(data, list) else [data]):
        platform = entry.get("_platform") or platform_label or "unknown"
        report_type = entry.get("_report_type")
        if not report_type:
            url = entry.get("url", "")
            if "reportTech" in url:
                report_type = "tech"
            elif "reportV2" in url:
                report_type = "business"
            else:
                report_type = "unknown"

        if not include_tech and report_type == "tech":
            continue

        # Count events inside request_body (may be a list)
        body_str = entry.get("request_body", "")
        event_count = 1
        if body_str:
            try:
                body = json.loads(body_str)
                if isinstance(body, list):
                    event_count = len(body)
            except json.JSONDecodeError:
                pass

        key = f"{platform}_{report_type}"
        if key in counts:
            counts[key] += event_count
        if platform in counts:
            counts[platform] += event_count

    return counts


# ---------------------------------------------------------------------------
# Build lookup indexes
# ---------------------------------------------------------------------------

def _build_ch_index(ch_data: dict) -> dict:
    """Return {(action_name, spm): event} for all CH events with match key."""
    idx = {}
    for e in ch_data.get("events", []):
        if e.get("status") == "skipped_no_match_key":
            continue
        an = str(e.get("action_name", "")).strip()
        sp = str(e.get("spm", "")).strip()
        if an or sp:
            idx[(an, sp)] = e
    return idx


def _strip_report_prefix(event_name: str) -> str:
    """Remove [business] or [tech] prefix from event name."""
    for prefix in ("[business] ", "[tech] "):
        if event_name.startswith(prefix):
            return event_name[len(prefix):]
    return event_name


def _find_ch_event(event_name: str, ch_index: dict) -> dict | None:
    """Match a compare event to its CH counterpart."""
    name = _strip_report_prefix(event_name)
    # Exact match on action_name
    for (an, sp), ev in ch_index.items():
        if an == name:
            return ev
    # Fallback: match on spm if name looks like a spm path
    for (an, sp), ev in ch_index.items():
        if sp == name:
            return ev
    return None


# ---------------------------------------------------------------------------
# Report section renderers
# ---------------------------------------------------------------------------

def _md_table(headers: list[str], rows: list[list[str]]) -> str:
    """Render a markdown table."""
    lines = ["| " + " | ".join(headers) + " |"]
    lines.append("|" + "|".join(["------" for _ in headers]) + "|")
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return "\n".join(lines)


def _dim_label(status: str) -> str:
    icons = {
        "pass": "✓",
        "skip": "—",
        "partial": "△",
        "diff": "△",
        "warn": "△",
        "fail": "✗",
        "missing": "✗",
        "missing_side": "△",
    }
    return icons.get(status, status)


def _overall_label(overall: str) -> str:
    return {
        "verified": "验证成功",
        "partial": "部分通过",
        "missing": "未覆盖",
    }.get(overall, overall)


def load_verification_matrix(
    args,
    doc_coverage: dict | None,
    ch_data: dict | None,
    compare_data: dict | None,
    integrity_data: dict | None,
) -> dict | None:
    """Load precomputed summary or build at report time."""
    candidates: list[dict | None] = []
    path = getattr(args, "verified_events", None)
    if path and Path(path).exists():
        candidates.append(load_json(path))
    inline = getattr(args, "verified_events_summary", None)
    if inline:
        candidates.append(inline)

    for data in candidates:
        if data and data.get("ch_diff_by_kind"):
            return data

    if not doc_coverage or not doc_coverage.get("spec_total"):
        return candidates[0] if candidates else None
    try:
        from lib.event_verification import build_event_verification_matrix

        platform = getattr(args, "bundle_platform", None) or "both"
        return build_event_verification_matrix(
            doc_coverage,
            ch_report=ch_data,
            compare=compare_data,
            integrity=integrity_data,
            platform_mode=platform,
        )
    except Exception as exc:
        print(f"WARNING: event verification matrix failed: {exc}", file=sys.stderr)
        return candidates[0] if candidates else None


def render_event_verification(verification: dict | None) -> str:
    """Render kind-level verification checklist."""
    if not verification or not verification.get("events"):
        return ""

    summary = verification["summary"]
    events = verification["events"]
    verified = [e for e in events if e["overall"] == "verified"]
    partial = [e for e in events if e["overall"] == "partial"]
    missing = [e for e in events if e["overall"] == "missing"]

    lines = ["## 事件验证清单", ""]
    lines.append(_md_table(
        ["指标", "数值"],
        [
            ["验证成功", f"{summary.get('verified', 0)} / {summary.get('total_spec', 0)}"],
            ["部分通过", f"{summary.get('partial', 0)} / {summary.get('total_spec', 0)}"],
            ["未覆盖", f"{summary.get('missing', 0)} / {summary.get('total_spec', 0)}"],
        ],
    ))
    lines.append("")

    if verified:
        lines.append(f"### 验证成功（{len(verified)}）")
        lines.append("")
        rows = []
        for ev in verified:
            rows.append([
                ev.get("spm", ""),
                ev.get("action_name", ""),
                ev.get("description", ""),
                str(ev.get("count", 0)),
                _dim_label(ev.get("coverage", "")),
                _dim_label(ev.get("ch", "")),
                _dim_label(ev.get("compare", "")),
                _dim_label(ev.get("integrity", "")),
            ])
        lines.append(_md_table(
            ["SPM", "action", "描述", LABEL_CAPTURE_COUNT_COL, "覆盖", "CH", "跨端", "完整性"],
            rows,
        ))
        lines.append("")

    if partial:
        lines.append(f"### 部分通过（{len(partial)}）")
        lines.append("")
        rows = []
        for ev in partial:
            failed_dims = []
            for dim in ("ch", "compare", "integrity"):
                st = ev.get(dim, "")
                if st not in ("pass", "skip"):
                    failed_dims.append(dim)
            rows.append([
                ev.get("spm", ""),
                ev.get("action_name", ""),
                ev.get("description", ""),
                str(ev.get("count", 0)),
                ", ".join(failed_dims) or "—",
                "; ".join(ev.get("issues", [])) or "—",
            ])
        lines.append(_md_table(
            ["SPM", "action", "描述", LABEL_CAPTURE_COUNT_COL, "未通过项", "问题摘要"],
            rows,
        ))
        lines.append("")

    if missing:
        lines.append(f"### 未覆盖（{len(missing)}）")
        lines.append("")
        lines.append("详见上方「漏抓清单」。")
        lines.append("")

    return "\n".join(lines)


def render_doc_coverage(doc_coverage: dict | None,
                        verification: dict | None = None) -> str:
    """Render document coverage section (kinds vs raw upload volume)."""
    if not doc_coverage or not doc_coverage.get("spec_total"):
        return ""

    spec_total = doc_coverage["spec_total"]
    unique_captured = doc_coverage.get("unique_captured", 0)
    coverage_rate = doc_coverage.get("coverage_rate", 0)
    raw_count = doc_coverage.get("raw_upload_count", 0)
    dup_count = doc_coverage.get("duplicate_upload_count", 0)
    unique_missing = doc_coverage.get("unique_missing", 0)

    lines = ["## 文档覆盖率", ""]
    lines.append(_md_table(
        ["指标", "数值"],
        [
            ["文档预期事件", str(spec_total)],
            ["已捕获（种类）", f"{unique_captured} / {spec_total}（{coverage_rate * 100:.1f}%）"],
            [LABEL_CAPTURE_EVENT_COUNT, str(raw_count)],
            [LABEL_KIND_DUP_TRIGGER, str(dup_count)],
            ["漏抓事件", str(unique_missing)],
        ],
    ))
    lines.append("")
    lines.append(render_metric_glossary_md(
        unique_captured=unique_captured,
        spec_total=spec_total,
        raw_upload=raw_count,
        dup_upload=dup_count,
    ))
    lines.append("")

    missing = doc_coverage.get("missing_events", [])
    if missing:
        lines.append("### 漏抓清单")
        lines.append("")
        rows = []
        for ev in missing:
            rows.append([
                ev.get("spm", ""),
                ev.get("action_name", ""),
                ev.get("description", ""),
                ev.get("trigger_hint", ""),
            ])
        lines.append(_md_table(["SPM", "action", "描述", "操作提示"], rows))
        lines.append("")

    captured = doc_coverage.get("captured_events", [])
    if captured:
        status_by_key = {}
        if verification:
            status_by_key = {e["key"]: e["overall"] for e in verification.get("events", [])}

        title = "### 已覆盖事件（含验证状态）" if status_by_key else "### 已捕获事件（按文档）"
        lines.append(title)
        lines.append("")
        rows = []
        for ev in captured:
            key = ev.get("key") or f"{ev.get('spm', '')}/{ev.get('action_name', '')}"
            row = [
                ev.get("spm", ""),
                ev.get("action_name", ""),
                ev.get("description", ""),
            ]
            if status_by_key:
                row.append(_overall_label(status_by_key.get(key, "partial")))
            row.append(str(ev.get("count", 0)))
            rows.append(row)

        headers = ["SPM", "action", "描述"]
        if status_by_key:
            headers.append("综合状态")
        headers.append(LABEL_CAPTURE_COUNT_COL)
        lines.append(_md_table(headers, rows))
        lines.append("")

    return "\n".join(lines)


def render_overview(capture_counts: dict, compare_data: dict,
                    doc_coverage: dict | None = None) -> str:
    lines = ["## 概览", ""]
    lines.append(f"- 报告生成时间：{datetime.now().isoformat()}")

    if doc_coverage and doc_coverage.get("spec_total"):
        uc = doc_coverage.get("unique_captured", 0)
        st = doc_coverage["spec_total"]
        rate = doc_coverage.get("coverage_rate", 0)
        raw = doc_coverage.get("raw_upload_count", 0)
        lines.append(capture_overview_bullet(uc, st, rate, raw))

    lines.append(
        f"- Android 埋点：{capture_counts['android']} "
        f"（业务 {capture_counts['android_business']} / "
        f"技术 {capture_counts['android_tech']}）"
    )
    lines.append(
        f"- iOS 埋点：{capture_counts['ios']} "
        f"（业务 {capture_counts['ios_business']} / "
        f"技术 {capture_counts['ios_tech']}）"
    )

    events = compare_data.get("events", [])
    matched = sum(1 for e in events if e.get("android") and e.get("ios"))
    android_only = sum(1 for e in events if e.get("android") and not e.get("ios"))
    ios_only = sum(1 for e in events if e.get("ios") and not e.get("android"))

    lines.append(f"- 匹配事件数：{matched}")
    lines.append(f"- 仅 Android 事件：{android_only}")
    lines.append(f"- 仅 iOS 事件：{ios_only}")
    lines.append("")
    return "\n".join(lines)


def render_per_event(compare_data: dict, ch_data: dict | None) -> str:
    events = compare_data.get("events", [])
    ch_index = _build_ch_index(ch_data) if ch_data else {}
    lines = ["## 逐事件分析", ""]

    has_content = False
    for ev in events:
        event_name = ev.get("event_name", "unknown")
        diffs = ev.get("differences", [])
        ch_ev = _find_ch_event(event_name, ch_index)
        doc_comp = ev.get("doc_comparison", [])

        # Skip platform-only events (listed in platform-only section)
        if not ev.get("android") or not ev.get("ios"):
            continue

        # Skip events with no issues at all
        if not diffs and (not ch_ev or ch_ev.get("status") == "ok") and not doc_comp:
            continue

        has_content = True
        lines.append(f"### 事件：{event_name}")
        lines.append("")

        # Cross-platform diffs
        if diffs:
            lines.append("**跨平台参数差异**：")
            lines.append("")
            lines.append(_md_table(
                ["参数路径", "Android", "iOS", "问题"],
                [[d["param"], str(d.get("android_value", ""))[:60],
                  str(d.get("ios_value", ""))[:60], d["issue"]]
                 for d in diffs]
            ))
            lines.append("")

        # Document compliance for this event
        if doc_comp:
            lines.append("**文档合规**：")
            lines.append("")
            rows = []
            for dc in doc_comp:
                android_ok = "✅" if dc.get("android_status") is True else str(dc.get("android_status", "?"))
                ios_ok = "✅" if dc.get("ios_status") is True else str(dc.get("ios_status", "?"))
                rows.append([
                    dc["param"],
                    str(dc.get("doc_type", "")),
                    "是" if dc.get("required") else "否",
                    android_ok,
                    ios_ok,
                ])
            lines.append(_md_table(
                ["参数", "文档类型", "必填", "Android", "iOS"], rows
            ))
            lines.append("")

        # CH reconciliation for this event
        if ch_ev:
            ch_status = ch_ev.get("status")
            if ch_status == "not_found_in_ch":
                lines.append(f"**ClickHouse**：未找到（表: {ch_ev.get('ch_table', '?')}）")
                lines.append("")
            elif ch_status == "diff":
                ch_diffs = ch_ev.get("differences", [])
                lines.append(f"**ClickHouse 字段差异**（表: {ch_ev.get('ch_table', '?')}）：")
                lines.append("")
                lines.append(_md_table(
                    ["参数字段", "抓包值", "ClickHouse 值", "问题类型"],
                    [[d["field"], str(d.get("captured", ""))[:50],
                      str(d.get("clickhouse", ""))[:50], d["status"]]
                     for d in ch_diffs]
                ))
                lines.append("")

    if not has_content:
        lines.append("*所有事件均无差异。*")
        lines.append("")
    return "\n".join(lines)


def render_platform_only(compare_data: dict) -> str:
    events = compare_data.get("events", [])
    android_only = [e["event_name"] for e in events
                    if e.get("android") and not e.get("ios")]
    ios_only = [e["event_name"] for e in events
                if e.get("ios") and not e.get("android")]

    lines = ["## 仅某平台的事件", ""]
    lines.append("### 仅 Android")
    if android_only:
        for name in sorted(android_only):
            lines.append(f"- `{name}`")
    else:
        lines.append("- （无）")
    lines.append("")

    lines.append("### 仅 iOS")
    if ios_only:
        for name in sorted(ios_only):
            lines.append(f"- `{name}`")
    else:
        lines.append("- （无）")
    lines.append("")
    return "\n".join(lines)


def render_ch_field_diagnosis(ch_field_diagnosis: dict | None) -> str:
    """Render CH missing_in_ch field storage diagnosis section."""
    if not ch_field_diagnosis or not ch_field_diagnosis.get("fields"):
        return ""

    lines = ["### CH 字段落库诊断", ""]
    summary = ch_field_diagnosis.get("summary", {})
    lines.append(
        f"- 已诊断 `missing_in_ch` 字段：**{summary.get('fields_diagnosed', 0)}** 个"
    )
    action_dist = summary.get("action_distribution", [])
    if action_dist:
        parts = [f"{item.get('label', item.get('action'))} ({item.get('count', 0)})" for item in action_dist[:5]]
        lines.append(f"- 归因分布：{'; '.join(parts)}")
    lines.append("")

    rows = []
    for item in ch_field_diagnosis.get("fields", [])[:20]:
        schema = item.get("schema", {})
        storage = "独立列" if schema.get("expected_storage") == "column" else "extra"
        rows.append([
            item.get("field", ""),
            storage,
            str(item.get("occurrence_count", 0)),
            item.get("hint", ""),
            item.get("suggested_action_label", item.get("suggested_action", "")),
        ])
    if rows:
        lines.append(_md_table(
            ["字段", "预期落库", "出现次数", "排查提示", "建议操作"],
            rows,
        ))
        lines.append("")
    return "\n".join(lines)


def render_clickhouse(
    ch_data: dict | None,
    ch_diff_by_kind: dict | None = None,
    *,
    field_diagnosis: dict | None = None,
) -> str:
    from lib.ch_diff_summary import build_ch_diff_by_kind, display_diff_value

    lines = ["## ClickHouse 数据写入对账", ""]
    if not ch_data:
        lines.append("*未提供 ClickHouse 对账数据。*")
        lines.append("")
        return "\n".join(lines)

    table_stats = ch_data.get("table_stats", {})
    for tbl, stats in sorted(table_stats.items()):
        if tbl == "N/A":
            continue
        matched_count = stats.get("total", 0) - stats.get("not_found", 0)
        lines.append(f"### {tbl}")
        lines.append(f"- 抓包事件：{stats.get('total', 0)} | "
                     f"匹配成功：{matched_count} | "
                     f"一致：{stats.get('ok', 0)} | "
                     f"差异：{stats.get('diff', 0)} | "
                     f"未找到：{stats.get('not_found', 0)}")
        lines.append("")

    diag_section = render_ch_field_diagnosis(field_diagnosis)
    if diag_section:
        lines.append(diag_section)

    diff_agg = ch_diff_by_kind or build_ch_diff_by_kind(ch_data, field_diagnosis=field_diagnosis)
    kinds = diff_agg.get("kinds", [])
    has_hints = any(
        f.get("hint")
        for kind in kinds
        for f in kind.get("fields", [])
    )
    if kinds:
        lines.append("### 差异明细（按事件种类）")
        lines.append("")
        for kind in kinds:
            spm = kind.get("spm", "")
            action = kind.get("action_name", "")
            diff_n = kind.get("diff_uploads", 0)
            total_n = kind.get("upload_total", 0)
            lines.append(f"#### {spm} / action={action}（差异 {diff_n}/{total_n}）")
            lines.append("")
            rows = []
            for f in kind.get("fields", []):
                cap = display_diff_value(f.get("captured_sample"), empty="(missing)")
                ch_val = display_diff_value(f.get("ch_sample"), empty="—")
                if f.get("multi_value"):
                    cap = f"{cap} 多值 ({f.get('pattern_count', 0)}种)"
                count_str = f"{f.get('count', 0)}/{f.get('upload_total', 0)}"
                row = [
                    f["field"],
                    f.get("status_label", f.get("status", "")),
                    cap,
                    ch_val,
                    count_str,
                ]
                if has_hints:
                    row.append(f.get("hint") or f.get("suggested_action_label") or "—")
                rows.append(row)
            headers = ["字段", "问题类型", "抓包值", "CH 值", "出现次数"]
            if has_hints:
                headers.append("排查提示")
            lines.append(_md_table(headers, rows))
            lines.append("")

    return "\n".join(lines)


def render_duplicates(compare_data: dict) -> str:
    """Render duplicate detection section from compare output."""
    dup = compare_data.get("duplicates")
    if not dup:
        return ""
    lines = [f"## {SECTION_TRACEID_DUP}", "", TRACEID_DUP_INTRO, ""]
    for label, display in [("android", "Android"), ("ios", "iOS")]:
        info = dup.get(label, {})
        dup_count = info.get("duplicate_trace_id_count", 0)
        total = info.get("total_events", 0)
        unique = info.get("unique_events", 0)
        lines.append(f"### {display}")
        lines.append(f"- 总事件数：{total}，去重后：{unique}")
        lines.append(f"- {LABEL_TRACEID_DUP_COUNT}：{dup_count}")
        dup_events = info.get("events_with_duplicates", [])
        if dup_events:
            lines.append("")
            lines.append(_md_table(
                ["事件", "重复份数"],
                [[d["event"], str(d["extra_copies"])] for d in dup_events[:20]]
            ))
        lines.append("")
    return "\n".join(lines)


def render_volume_anomalies(compare_data: dict) -> str:
    """Render volume anomaly section from compare output."""
    vol = compare_data.get("volume_anomalies")
    if not vol:
        return ""
    anomalies = vol.get("anomalies", [])
    lines = ["## 数据量级异常检测", ""]
    lines.append(f"- Android 总事件：{vol.get('total_android', 0)}")
    lines.append(f"- iOS 总事件：{vol.get('total_ios', 0)}")
    lines.append(f"- 整体差异率：{vol.get('overall_diff_ratio', 0):.0%}")
    lines.append(f"- 阈值：{vol.get('threshold', 0.5):.0%}")
    lines.append("")
    if anomalies:
        lines.append(_md_table(
            ["事件", "Android 次数", "iOS 次数", "差异率"],
            [[a["event"], str(a["android_count"]), str(a["ios_count"]),
              f"{a['diff_ratio']:.0%}"] for a in anomalies]
        ))
    else:
        lines.append("*未发现量级异常事件。*")
    lines.append("")
    return "\n".join(lines)


def render_reliability(reliability_data: dict | None) -> str:
    if not reliability_data:
        return ""
    lines = ["## 上报可靠性", ""]

    sd = reliability_data.get("status_distribution", {})
    # Adapt: check script outputs success_rate as 0-1 decimal inside status_distribution
    success_rate = sd.get("success_rate", reliability_data.get("success_rate", 0))
    if isinstance(success_rate, (int, float)) and success_rate <= 1:
        success_rate = round(success_rate * 100, 1)

    lines.append(f"- 总请求：{reliability_data.get('total_requests', 0)}")
    lines.append(f"- 成功率：{success_rate}%")
    # Adapt: keys may be "200_success"/"4xx_client_error"/"5xx_server_error" or "2xx"/"4xx"/"5xx"
    s2xx = sd.get("2xx", sd.get("200_success", 0))
    s4xx = sd.get("4xx", sd.get("4xx_client_error", 0))
    s5xx = sd.get("5xx", sd.get("5xx_server_error", 0))
    lines.append(f"- 2xx：{s2xx} | 4xx：{s4xx} | 5xx：{s5xx}")
    lines.append("")

    retry = reliability_data.get("retry_analysis", {})
    lines.append(f"- 重试成功：{retry.get('retried_and_succeeded', 0)}")
    lines.append(f"- 失败未重试（数据丢失风险）：{retry.get('failed_not_retried', retry.get('failed_no_retry', 0))}")
    lines.append(f"- {LABEL_TRACEID_MULTI_SUCCESS}：{retry.get('duplicate_success', 0)}")

    # Adapt: lost events may be in details.not_retried or retry_analysis.lost_events
    lost = retry.get("lost_events", [])
    if not lost:
        details = reliability_data.get("details", {})
        lost = details.get("not_retried", [])
    if lost:
        lines.append("")
        lines.append("### 失败未重试事件")
        lines.append("")
        rows = []
        for e in lost[:10]:
            tid = e.get("traceId", "?")[:24]
            codes = e.get("failed_codes", e.get("status_code", "?"))
            count = e.get("request_count", 1)
            rows.append([tid, str(codes), str(count)])
        lines.append(_md_table(["traceId", "失败状态码", "请求次数"], rows))
    lines.append("")
    return "\n".join(lines)


def render_timeliness(timeliness_data: dict | None) -> str:
    if not timeliness_data:
        return ""
    lines = ["## 上报实时性", ""]

    # Adapt: check script uses "summary" dict and "total_events_analyzed"; old format used "overall" and "total_measured"
    overall = timeliness_data.get("overall") or timeliness_data.get("summary", {})
    total = timeliness_data.get("total_measured", timeliness_data.get("total_events_analyzed", 0))
    threshold = timeliness_data.get("threshold_sec", 30)

    lines.append(f"- 统计事件数：{total}")
    lines.append(f"- 平均延迟：{overall.get('mean_sec', 0)}s")
    p50 = overall.get("p50_sec", overall.get("median_sec", 0))
    lines.append(f"- P50：{p50}s | P95：{overall.get('p95_sec', 0)}s | Max：{overall.get('max_sec', 0)}s")

    # Adapt: exceeded_threshold may be int (old) or dict with .count (new)
    exceeded_raw = timeliness_data.get("exceeded_threshold", 0)
    if isinstance(exceeded_raw, dict):
        exceeded_count = exceeded_raw.get("count", 0)
    else:
        exceeded_count = exceeded_raw
    lines.append(f"- 超阈值（>{threshold}s）：{exceeded_count} 个")
    lines.append("")

    # Adapt: per_event may be dict (old) or list "per_event_type" (new)
    per_event = timeliness_data.get("per_event")
    per_event_list = timeliness_data.get("per_event_type", [])
    if per_event_list and not per_event:
        lines.append("### 按事件统计")
        lines.append("")
        rows = []
        for stats in sorted(per_event_list, key=lambda x: -x.get("p95_sec", 0))[:20]:
            rows.append([
                stats.get("event", "?"), str(stats.get("count", 0)),
                f"{stats.get('mean_sec', 0)}s", f"{stats.get('p95_sec', 0)}s", f"{stats.get('max_sec', 0)}s",
            ])
        lines.append(_md_table(["事件", "数量", "平均", "P95", "Max"], rows))
        lines.append("")
    elif per_event and isinstance(per_event, dict):
        lines.append("### 按事件统计")
        lines.append("")
        rows = []
        for name, stats in sorted(per_event.items(), key=lambda x: -x[1].get("p95_sec", 0)):
            rows.append([
                name, str(stats["count"]),
                f"{stats['mean_sec']}s", f"{stats['p95_sec']}s", f"{stats['max_sec']}s",
            ])
        lines.append(_md_table(["事件", "数量", "平均", "P95", "Max"], rows[:20]))
        lines.append("")

    # Adapt: exceeded events may be in exceeded_events (old) or exceeded_threshold.events (new)
    exceeded_events = timeliness_data.get("exceeded_events", [])
    if not exceeded_events and isinstance(exceeded_raw, dict):
        exceeded_events = exceeded_raw.get("events", [])
    if exceeded_events:
        lines.append("### 超阈值事件")
        lines.append("")
        lines.append(_md_table(
            ["事件", "traceId", "延迟(s)"],
            [[e.get("event", "?"), e.get("traceId", "")[:20], str(e.get("delay_sec", "?"))]
             for e in exceeded_events[:15]]
        ))
        lines.append("")
    return "\n".join(lines)


def render_privacy(privacy_data: dict | None) -> str:
    if not privacy_data:
        return ""
    lines = ["## 隐私合规检查", ""]

    # Adapt: severity counts may be in "by_severity" (old) or "summary" (new)
    by_sev = privacy_data.get("by_severity", {})
    summary = privacy_data.get("summary", {})
    critical = by_sev.get("CRITICAL", summary.get("critical", 0))
    warning = by_sev.get("WARNING", summary.get("warning", 0))
    lines.append(f"- 违规总数：{privacy_data.get('total_violations', 0)}")
    lines.append(f"- CRITICAL：{critical} | WARNING：{warning}")
    lines.append("")

    # Adapt: violations may be flat list (old) or dict with critical/warning keys (new)
    violations_raw = privacy_data.get("violations", [])
    if isinstance(violations_raw, dict):
        violations = []
        for items in violations_raw.values():
            if isinstance(items, list):
                violations.extend(items)
    else:
        violations = violations_raw

    if violations:
        rows = []
        for v in violations[:30]:
            severity = v.get("severity", "?")
            label = v.get("label", v.get("type", v.get("description", "?")))
            event = v.get("event", "?")
            param = v.get("param", v.get("key", "?"))
            matched = v.get("matched_value", "")[:30]
            platform = v.get("platform", "?")
            rows.append([severity, label, event, param, matched, platform])
        lines.append(_md_table(
            ["严重级别", "类型", "事件", "参数", "匹配值", "平台"], rows
        ))
    else:
        lines.append("*未发现隐私合规问题。*")
    lines.append("")
    return "\n".join(lines)


def render_event_sequence(sequence_data: dict | None) -> str:
    if not sequence_data:
        return ""
    lines = ["## 埋点时序/漏斗校验", ""]
    lines.append(f"- 总 session 数：{sequence_data.get('total_sessions', 0)}")
    lines.append("")

    for funnel in sequence_data.get("funnels", []):
        # Adapt: key may be "funnel" (old) or "funnel_name" (new)
        funnel_name = funnel.get("funnel", funnel.get("funnel_name", "?"))
        lines.append(f"### {funnel_name}")
        lines.append(f"- 步骤：{' → '.join(funnel.get('steps', []))}")
        lines.append(f"- 开始 session：{funnel.get('sessions_started', 0)}")
        lines.append(f"- 完成 session：{funnel.get('sessions_completed', 0)}")
        # Adapt: completion_rate may be 0-1 (new) or already percentage (old)
        rate = funnel.get("completion_rate", 0)
        if isinstance(rate, (int, float)) and rate <= 1:
            rate_pct = round(rate * 100, 1)
        else:
            rate_pct = rate
        lines.append(f"- 完成率：{rate_pct}%")
        lines.append("")

        dropoff = funnel.get("step_dropoff", [])
        if dropoff:
            lines.append("**漏斗留存**：")
            lines.append("")
            rows = []
            started = funnel.get("sessions_started", 1) or 1
            for d in dropoff:
                step = d.get("step", "?")
                # Adapt: may have "reached" (old) or "sessions" (new)
                reached = d.get("reached", d.get("sessions", 0))
                rate_val = d.get("rate")
                if rate_val is None:
                    rate_val = round(reached / started * 100, 1) if started else 0
                rows.append([step, str(reached), f"{rate_val}%"])
            lines.append(_md_table(["步骤", "到达数", "到达率"], rows))
            lines.append("")

        # Adapt: may be "anomalies" (old) or "violations" (new)
        anomalies = funnel.get("anomalies", funnel.get("violations", []))
        if anomalies:
            lines.append(f"**异常 session（{len(anomalies)} 个）**：")
            lines.append("")
            for a in anomalies[:5]:
                sid = a.get("sessionId", a.get("session_id", "?"))
                reached = a.get("reached_step", a.get("steps_reached", 0))
                total = a.get("total_steps", len(funnel.get("steps", [])))
                order_v = a.get("out_of_order", a.get("order_violations", []))
                missing = a.get("missing_steps", [])
                missing_names = [m.get("step", m) if isinstance(m, dict) else m for m in missing]
                lines.append(f"- `{str(sid)[:20]}`: "
                             f"到达 {reached}/{total}, "
                             f"乱序 {len(order_v)} 次, "
                             f"缺失 {missing_names}")
            lines.append("")
    return "\n".join(lines)


def render_doc_compliance(compare_data: dict, doc_path: str | None) -> str:
    if not doc_path:
        return ""

    events = compare_data.get("events", [])
    total_params = 0
    pass_params = 0
    events_with_doc = 0

    for ev in events:
        doc = ev.get("doc_comparison", [])
        if doc:
            events_with_doc += 1
            for dc in doc:
                total_params += 1
                if dc.get("android_status") is True and dc.get("ios_status") is True:
                    pass_params += 1

    lines = ["## 文档合规性总结", ""]
    lines.append(f"- 文档：`{doc_path}`")
    lines.append(f"- 有文档定义的事件数：{events_with_doc}")
    lines.append(f"- 检查的参数总数：{total_params}")
    if total_params > 0:
        rate = pass_params / total_params * 100
        lines.append(f"- 参数合规率：{rate:.1f}%")
    lines.append("")
    return "\n".join(lines)


def render_preview(capture_counts: dict, compare_data: dict, ch_data: dict | None,
                   doc_coverage: dict | None = None,
                   verification: dict | None = None) -> str:
    """Generate a compact preview for user confirmation before full report."""
    events = compare_data.get("events", [])
    matched = sum(1 for e in events if e.get("android") and e.get("ios"))
    android_only = sum(1 for e in events if e.get("android") and not e.get("ios"))
    ios_only = sum(1 for e in events if e.get("ios") and not e.get("android"))

    diff_events = [(len(e.get("differences", [])), e["event_name"])
                   for e in events
                   if e.get("differences") and e.get("android") and e.get("ios")]
    diff_events.sort(reverse=True)

    lines = [
        "# 埋点验证报告 — 预览",
        "",
        "## 数据概览",
        "",
        f"| 指标 | 数值 |",
        f"|------|------|",
    ]

    if doc_coverage and doc_coverage.get("spec_total"):
        uc = doc_coverage.get("unique_captured", 0)
        st = doc_coverage["spec_total"]
        rate = doc_coverage.get("coverage_rate", 0)
        raw = doc_coverage.get("raw_upload_count", 0)
        lines.append(f"| 文档覆盖 | {uc}/{st}（种类，{rate * 100:.1f}%）|")
        lines.append(f"| {LABEL_CAPTURE_EVENT_COUNT} | {raw} |")
        dup = doc_coverage.get("duplicate_upload_count", 0)
        if dup:
            lines.append(f"| {LABEL_KIND_DUP_TRIGGER} | {dup} |")

    if verification:
        vs = verification["summary"]
        lines.append(
            f"| 验证成功 | {vs.get('verified', 0)}/{vs.get('total_spec', 0)} |"
        )
        lines.append(
            f"| 部分通过 | {vs.get('partial', 0)}/{vs.get('total_spec', 0)} |"
        )

    lines.extend([
        f"| Android 事件总数 | {capture_counts['android']}（业务 {capture_counts['android_business']} / 技术 {capture_counts['android_tech']}）|",
        f"| iOS 事件总数 | {capture_counts['ios']}（业务 {capture_counts['ios_business']} / 技术 {capture_counts['ios_tech']}）|",
        f"| 匹配事件 | {matched} |",
        f"| 仅 Android | {android_only} |",
        f"| 仅 iOS | {ios_only} |",
        "",
        "## 关键发现",
        "",
    ])

    if diff_events:
        lines.append(f"### 跨平台差异（Top {min(5, len(diff_events))}）")
        lines.append("")
        lines.append("| 事件 | 差异数 |")
        lines.append("|------|--------|")
        for count, name in diff_events[:5]:
            lines.append(f"| `{name}` | {count} |")
        lines.append("")

    if ch_data:
        not_found = [e for e in ch_data.get("events", []) if e.get("status") == "not_found_in_ch"]
        ch_diff = [e for e in ch_data.get("events", []) if e.get("status") == "diff"]
        if not_found or ch_diff:
            lines.append("### ClickHouse 对账")
            lines.append("")
            if not_found:
                lines.append(f"- {len(not_found)} 个事件在 CH 中未找到")
            if ch_diff:
                lines.append(f"- {len(ch_diff)} 个事件存在字段差异")
            lines.append("")

    if verification:
        verified = [e for e in verification["events"] if e["overall"] == "verified"]
        partial = [e for e in verification["events"] if e["overall"] == "partial"]
        if verified or partial:
            lines.append("### 事件验证")
            lines.append("")
            if verified:
                lines.append("**验证成功（Top 5）**")
                lines.append("")
                lines.append("| SPM | action | 描述 |")
                lines.append("|-----|--------|------|")
                for ev in verified[:5]:
                    lines.append(
                        f"| `{ev.get('spm', '')}` | {ev.get('action_name', '')} "
                        f"| {ev.get('description', '')} |"
                    )
                lines.append("")
            if partial:
                lines.append("**部分通过（Top 5）**")
                lines.append("")
                lines.append("| SPM | action | 问题摘要 |")
                lines.append("|-----|--------|----------|")
                for ev in partial[:5]:
                    issues = "; ".join(ev.get("issues", [])) or "—"
                    lines.append(
                        f"| `{ev.get('spm', '')}` | {ev.get('action_name', '')} | {issues} |"
                    )
                lines.append("")

    if android_only or ios_only:
        lines.append("### 平台独有事件")
        lines.append("")
        if android_only:
            lines.append(f"- 仅 Android：{android_only} 个")
        if ios_only:
            lines.append(f"- 仅 iOS：{ios_only} 个")
        lines.append("")

    lines.append("## 完整报告将包含")
    lines.append("")
    lines.append("1. 概览 — 详细事件计数与统计")
    lines.append("2. 事件验证清单 — 验证成功 / 部分通过 / 未覆盖")
    lines.append("3. 逐事件分析 — 每个差异事件的参数对比表、文档合规、CH 字段差异")
    lines.append("4. 仅某平台的事件 — 完整列表")
    lines.append("5. ClickHouse 数据写入对账 — 按表统计 + 差异明细")
    lines.append("6. 文档合规性总结（如有文档）")
    lines.append("7. 总结 — 关键问题 + 修复建议")
    lines.append("8. 质量自检 — 自动化检查清单")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append('**请确认是否落盘。回复「确认落盘」后生成完整报告。**')
    lines.append("如需调整（排除某些已知差异、修改标题等），请说明。")

    return "\n".join(lines)


def render_quality_gate(compare_data: dict, ch_data: dict | None) -> str:
    """Generate an auto-checked quality gate checklist."""
    events = compare_data.get("events", [])
    lines = ["## 质量自检", ""]

    # 1. Check for non-numeric action_name values
    non_numeric = []
    for ev in events:
        name = ev.get("event_name", "")
        # Strip prefix to get raw event name
        raw_name = _strip_report_prefix(name)
        # Check if it's a pure number (valid action_name)
        android_params = ev.get("android", {}) or {}
        ios_params = ev.get("ios", {}) or {}
        action_a = android_params.get("action_name", "")
        action_i = ios_params.get("action_name", "")
        for action_val in [action_a, action_i]:
            if action_val and str(action_val).strip():
                val = str(action_val).strip()
                # Non-numeric action_name is a violation
                if not val.isdigit():
                    non_numeric.append(f"`{name}` (action_name={val})")
                    break

    if non_numeric:
        lines.append(f"- [ ] **action_name 数字规范**：{len(non_numeric)} 个事件使用非数字 action_name — {', '.join(non_numeric[:5])}")
    else:
        lines.append("- [x] **action_name 数字规范**：所有 action_name 均为数字")

    # 2. Check for camelCase params (naming convention)
    _skip_camel = {
        "UA", "appsFlyerUID", "ttId", "spmCnt", "deviceId", "sessionId",
        "traceId", "serverTraceId", "loginUserId", "userId",
    }
    camel_params = set()
    for ev in events:
        for platform_key in ["android", "ios"]:
            params = ev.get(platform_key, {}) or {}
            for key in params:
                if key in _skip_camel:
                    continue
                if key != key.lower() and "_" not in key and any(c.isupper() for c in key):
                    camel_params.add(key)
    if camel_params:
        lines.append(f"- [ ] **snake_case 命名规范**：发现 camelCase 参数 — {', '.join(sorted(camel_params)[:10])}")
    else:
        lines.append("- [x] **snake_case 命名规范**：未发现 camelCase 参数")

    # 3. Check failure events for error_code/error_msg
    failure_events_missing = []
    for ev in events:
        name = ev.get("event_name", "")
        raw_name = _strip_report_prefix(name).lower()
        if any(kw in raw_name for kw in ["error", "fail", "exception"]):
            for platform_key, platform_label in [("android", "Android"), ("ios", "iOS")]:
                params = ev.get(platform_key, {}) or {}
                has_error_code = "error_code" in params or "errorCode" in params
                has_error_msg = "error_msg" in params or "errorMsg" in params
                if not has_error_code and not has_error_msg:
                    failure_events_missing.append(f"`{name}` ({platform_label})")
    if failure_events_missing:
        lines.append(f"- [ ] **失败态字段**：{len(failure_events_missing)} 个失败类事件缺少 error_code/error_msg — {', '.join(failure_events_missing[:5])}")
    else:
        lines.append("- [x] **失败态字段**：所有失败/异常类事件均包含 error_code 或 error_msg")

    # 4. Platform-only events check
    android_only = [e for e in events if e.get("android") and not e.get("ios")]
    ios_only = [e for e in events if e.get("ios") and not e.get("android")]
    if android_only:
        lines.append(f"- [ ] **仅 Android 事件**：{len(android_only)} 个 — 需确认是否为功能差异")
    else:
        lines.append("- [x] **仅 Android 事件**：无")
    if ios_only:
        lines.append(f"- [ ] **仅 iOS 事件**：{len(ios_only)} 个 — 需确认是否为功能差异")
    else:
        lines.append("- [x] **仅 iOS 事件**：无")

    # 5. CH unmatched events
    if ch_data:
        not_found = [e for e in ch_data.get("events", []) if e.get("status") == "not_found_in_ch"]
        if not_found:
            lines.append(f"- [ ] **ClickHouse 未匹配**：{len(not_found)} 个事件在 CH 中未找到 — 需确认写入延迟或表路由")
        else:
            lines.append("- [x] **ClickHouse 未匹配**：所有事件均已匹配")

    # 6. Check for boolean type inconsistencies (True/False vs true/false)
    bool_inconsistencies = []
    for ev in events:
        diffs = ev.get("differences", [])
        for d in diffs:
            issue = d.get("issue", "")
            if "不一致" not in issue:
                continue
            a_val = d.get("android_value")
            i_val = d.get("ios_value")
            # Detect when one is Python bool and other is string-bool or different case
            a_str = str(a_val)
            i_str = str(i_val)
            if a_str.lower() in ("true", "false") and i_str.lower() in ("true", "false"):
                # Both look boolean — check if they're truly different
                is_a_bool = isinstance(a_val, bool)
                is_i_bool = isinstance(i_val, bool)
                if is_a_bool != is_i_bool or a_str != i_str:
                    bool_inconsistencies.append(
                        f"`{ev.get('event_name','?')}.{d.get('param','?')}` "
                        f"({type(a_val).__name__}={a_str} vs {type(i_val).__name__}={i_str})"
                    )
    if bool_inconsistencies:
        lines.append(f"- [ ] **布尔值一致性**：{len(bool_inconsistencies)} 处布尔值类型/大小写不一致 — {', '.join(bool_inconsistencies[:5])}")
    else:
        lines.append("- [x] **布尔值一致性**：未发现 True/False 类型或大小写不一致")

    lines.append("")
    return "\n".join(lines)


def render_summary(compare_data: dict, ch_data: dict | None) -> str:
    lines = ["## 总结", ""]

    issues = []
    events = compare_data.get("events", [])

    # Top cross-platform issues (only matched events, not platform-only)
    diff_events = [(len(e.get("differences", [])), e["event_name"])
                   for e in events
                   if e.get("differences") and e.get("android") and e.get("ios")]
    diff_events.sort(reverse=True)
    for count, name in diff_events[:3]:
        issues.append(f"- 跨平台差异：`{name}` 有 {count} 个参数不一致")

    # CH issues
    if ch_data:
        not_found = [e for e in ch_data.get("events", [])
                     if e.get("status") == "not_found_in_ch"]
        ch_diff = [e for e in ch_data.get("events", [])
                   if e.get("status") == "diff"]
        if not_found:
            issues.append(f"- ClickHouse 未找到：{len(not_found)} 个事件在 CH 中未匹配")
        if ch_diff:
            issues.append(f"- ClickHouse 字段差异：{len(ch_diff)} 个事件存在字段不一致")

    # Platform-only events
    android_only = [e for e in events if e.get("android") and not e.get("ios")]
    ios_only = [e for e in events if e.get("ios") and not e.get("android")]
    if android_only:
        issues.append(f"- 仅 Android 事件：{len(android_only)} 个（iOS 缺失）")
    if ios_only:
        issues.append(f"- 仅 iOS 事件：{len(ios_only)} 个（Android 缺失）")

    lines.append("### 关键问题")
    if issues:
        for issue in issues:
            lines.append(issue)
    else:
        lines.append("- 未发现明显问题")

    lines.append("")
    lines.append("### 建议")
    if diff_events:
        lines.append("- 对齐 Android/iOS 参数集，确保同名事件上报相同字段")
    if ch_data:
        ch_diff_events = [e for e in ch_data.get("events", [])
                         if e.get("status") == "diff"]
        if ch_diff_events:
            lines.append("- 检查后端 ETL 逻辑，确认 CH 写入时未丢弃或映射错误字段")
        not_found = [e for e in ch_data.get("events", [])
                    if e.get("status") == "not_found_in_ch"]
        if not_found:
            lines.append("- 确认后端转发链路正常，检查是否有写入延迟或表路由错误")
    if android_only or ios_only:
        lines.append("- 确认单平台事件是否为功能差异，如是埋点遗漏则补充上报")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    args = parse_args()

    # Apply bundle if provided (fills unset artifact paths from bundle JSON)
    apply_bundle(args)

    # Default title if still unset
    if args.title is None:
        args.title = "埋点验证报告"

    # Load inputs (all optional now)
    inc_tech = getattr(args, "include_tech", True)
    capture_counts = {
        "android": 0, "ios": 0,
        "android_business": 0, "android_tech": 0,
        "ios_business": 0, "ios_tech": 0,
    }
    if args.android:
        android_counts = count_capture(args.android, "android",
                                       include_tech=inc_tech)
        capture_counts.update({
            "android": android_counts["android"],
            "android_business": android_counts["android_business"],
            "android_tech": android_counts["android_tech"],
        })
    if args.ios:
        ios_counts = count_capture(args.ios, "ios",
                                   include_tech=inc_tech)
        capture_counts.update({
            "ios": ios_counts["ios"],
            "ios_business": ios_counts["ios_business"],
            "ios_tech": ios_counts["ios_tech"],
        })

    compare_data = None
    if args.compare:
        compare_data = load_json(args.compare)
        if compare_data and isinstance(compare_data, list):
            print("ERROR: --compare file should be a JSON object, not array", file=sys.stderr)
            sys.exit(1)
    if not compare_data:
        compare_data = {"events": []}

    ch_data = load_json(args.ch_report) if args.ch_report else None
    if ch_data and isinstance(ch_data, list):
        print("ERROR: --ch-report file should be a JSON object, not array", file=sys.stderr)
        sys.exit(1)

    # Auto-detect check results from reports/ directory (unless disabled)
    if not getattr(args, "no_auto_detect", False):
        detected = auto_detect_checks(args)
        for check_type, path in detected.items():
            attr_name = check_type
            if not getattr(args, attr_name, None):
                setattr(args, attr_name, path)
                print(f"[auto-detect] {check_type}: {path}", file=sys.stderr)

    timeliness_data = load_json(args.timeliness) if getattr(args, "timeliness", None) else None
    privacy_data = load_json(args.privacy) if getattr(args, "privacy", None) else None
    sequence_data = load_json(args.sequence) if getattr(args, "sequence", None) else None
    reliability_data = load_json(args.reliability) if getattr(args, "reliability", None) else None
    coverage_data = load_json(args.coverage) if getattr(args, "coverage", None) else None
    integrity_data = load_json(getattr(args, "integrity", None)) if getattr(args, "integrity", None) else None

    # Doc coverage: inline bundle field > artifact file > coverage report fallback
    doc_coverage = getattr(args, "doc_coverage_summary", None)
    if not doc_coverage and getattr(args, "doc_coverage", None):
        doc_coverage = load_json(args.doc_coverage)
    if not doc_coverage and coverage_data:
        doc_coverage = coverage_data.get("doc_coverage")

    verification = load_verification_matrix(
        args, doc_coverage, ch_data, compare_data, integrity_data
    )

    # Preview mode: compact summary only
    if args.preview:
        preview = render_preview(
            capture_counts, compare_data, ch_data, doc_coverage, verification
        )
        output_path = args.output or "tracking_report_preview.md"
        with open(output_path, "w") as f:
            f.write(preview)
        print(f"[preview] Written to {output_path}")
        return

    # Build full report
    sections = [f"# {args.title}", ""]

    doc_section = render_doc_coverage(doc_coverage, verification)
    if doc_section:
        sections.append(doc_section)

    verification_section = render_event_verification(verification)
    if verification_section:
        sections.append(verification_section)

    # Cross-platform sections (only if compare data has events)
    if compare_data.get("events"):
        sections.append(render_overview(capture_counts, compare_data, doc_coverage))
        sections.append(render_per_event(compare_data, ch_data))
        sections.append(render_platform_only(compare_data))
        sections.append(render_duplicates(compare_data))
        sections.append(render_volume_anomalies(compare_data))
    elif capture_counts["android"] or capture_counts["ios"]:
        # Single-platform overview
        lines = ["## 概览", ""]
        lines.append(f"- 报告生成时间：{datetime.now().isoformat()}")
        if doc_coverage and doc_coverage.get("spec_total"):
            uc = doc_coverage.get("unique_captured", 0)
            st = doc_coverage["spec_total"]
            rate = doc_coverage.get("coverage_rate", 0)
            raw = doc_coverage.get("raw_upload_count", 0)
            lines.append(capture_overview_bullet(uc, st, rate, raw))
        if capture_counts["android"]:
            lines.append(f"- Android 埋点：{capture_counts['android']} "
                         f"（业务 {capture_counts['android_business']} / 技术 {capture_counts['android_tech']}）")
        if capture_counts["ios"]:
            lines.append(f"- iOS 埋点：{capture_counts['ios']} "
                         f"（业务 {capture_counts['ios_business']} / 技术 {capture_counts['ios_tech']}）")
        lines.append("")
        sections.append("\n".join(lines))

    ch_diff_by_kind = (verification or {}).get("ch_diff_by_kind")
    ch_field_diagnosis = None
    bundle = getattr(args, "_bundle_data", None)
    if bundle:
        ch_field_diagnosis = bundle.get("ch_field_diagnosis")
    if not ch_field_diagnosis and verification:
        ch_field_diagnosis = verification.get("ch_field_diagnosis")
    sections.append(render_clickhouse(
        ch_data,
        ch_diff_by_kind,
        field_diagnosis=ch_field_diagnosis,
    ))

    doc_compliance = render_doc_compliance(compare_data, args.doc)
    if doc_compliance:
        sections.append(doc_compliance)

    # Enhanced check sections (always render if data provided)
    for section in [
        render_reliability(reliability_data),
        render_timeliness(timeliness_data),
        render_privacy(privacy_data),
        render_event_sequence(sequence_data),
    ]:
        if section:
            sections.append(section)

    if compare_data.get("events"):
        sections.append(render_summary(compare_data, ch_data))
        sections.append(render_quality_gate(compare_data, ch_data))

    report = "\n".join(sections)

    output_path = args.output or "tracking_report.md"
    with open(output_path, "w") as f:
        f.write(report)
    print(f"[report] Written to {output_path}")


if __name__ == "__main__":
    main()
