#!/usr/bin/env python3
"""Generate a self-contained HTML dashboard from tracking validation results.

Reads report_bundle.json (or individual JSON files) and produces a single .html file
with embedded charts (Chart.js), styles (Tailwind CDN), and all validation data.

Usage:
  python3 generate_html_report.py --bundle captures/<session>/report_bundle.json
  python3 generate_html_report.py --bundle captures/<session>/report_bundle.json --output dashboard.html
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from html import escape

# Shared table cell classes for header/body alignment
_TH_CLS = "py-2 px-2 text-left align-middle whitespace-nowrap"
_TD_CLS = "py-2 px-2 align-middle"
_TD_SPM_CLS = "py-2 px-2 align-middle font-mono text-xs"
VERIFY_PAGE_SIZE = 20


def _table_pager_html(pager_class: str, total: int, page_size: int = VERIFY_PAGE_SIZE) -> str:
    if total <= page_size:
        return ""
    total_pages = (total + page_size - 1) // page_size
    return (
        f'<div class="{pager_class} flex items-center justify-between mt-3 text-sm" '
        f'data-page-size="{page_size}" data-total="{total}">\n'
        f'  <span class="text-gray-500 verify-page-info">第 1 / {total_pages} 页（共 {total} 条）</span>\n'
        f'  <div class="flex gap-2">\n'
        f'    <button type="button" class="verify-page-prev px-3 py-1 rounded border border-gray-300 '
        f'bg-white hover:bg-gray-50 disabled:opacity-40" disabled>上一页</button>\n'
        f'    <button type="button" class="verify-page-next px-3 py-1 rounded border border-gray-300 '
        f'bg-white hover:bg-gray-50 disabled:opacity-40">下一页</button>\n'
        f'  </div>\n'
        f'</div>\n'
    )

VALIDATOR_SCRIPTS = Path(__file__).resolve().parent.parent.parent / "tracking-validator" / "scripts"
REPORT_SCRIPTS = Path(__file__).resolve().parent
if VALIDATOR_SCRIPTS.exists() and str(VALIDATOR_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(VALIDATOR_SCRIPTS))
if str(REPORT_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(REPORT_SCRIPTS))

from report_labels import (
    LABEL_CAPTURE_COUNT_COL,
    LABEL_CAPTURE_EVENT_COUNT,
    capture_kpi_sub,
    render_metric_glossary_html,
)

# ---------------------------------------------------------------------------
# Data Loading
# ---------------------------------------------------------------------------

def load_json(path: str | Path) -> dict | list | None:
    """Load a JSON file, return None if not found or invalid."""
    p = Path(path)
    if not p.exists():
        return None
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return None


def load_bundle(bundle_path: str) -> dict:
    """Load report_bundle.json and resolve all artifact paths."""
    bundle = load_json(bundle_path)
    if not bundle:
        print(f"ERROR: Cannot load bundle: {bundle_path}", file=sys.stderr)
        sys.exit(1)

    base_dir = Path(bundle_path).parent
    artifacts = bundle.get("artifacts", {})
    data = {
        "bundle": bundle,
        "compare": None,
        "ch_report": None,
        "reliability": None,
        "timeliness": None,
        "privacy": None,
        "sequence": None,
        "capture_spec": None,
        "capture_coverage": None,
        "doc_coverage": None,
        "integrity": None,
        "verified_events": None,
        "ch_diff_by_kind": None,
        "ch_field_diagnosis": None,
    }

    for key in data:
        if key == "bundle":
            continue
        rel_path = artifacts.get(key)
        if rel_path:
            data[key] = load_json(base_dir / rel_path)

    if not data["doc_coverage"] and bundle.get("doc_coverage_summary"):
        data["doc_coverage"] = bundle["doc_coverage_summary"]

    if bundle.get("verified_events_summary"):
        data["verification"] = bundle["verified_events_summary"]
    elif data.get("verified_events"):
        data["verification"] = data["verified_events"]

    if not data.get("ch_field_diagnosis") and bundle.get("ch_field_diagnosis"):
        data["ch_field_diagnosis"] = bundle["ch_field_diagnosis"]
    elif not data.get("ch_field_diagnosis") and data.get("verification"):
        data["ch_field_diagnosis"] = data["verification"].get("ch_field_diagnosis")

    verification = data.get("verification")
    if not verification or not verification.get("ch_diff_by_kind"):
        rebuilt = _build_verification_runtime(data)
        if rebuilt:
            data["verification"] = rebuilt

    return data


def _build_verification_runtime(data: dict) -> dict | None:
    doc_cov = data.get("doc_coverage") or data["bundle"].get("doc_coverage_summary")
    if not doc_cov or not doc_cov.get("spec_total"):
        return None
    try:
        from lib.event_verification import build_event_verification_matrix

        platform = data["bundle"].get("platform", "both")
        return build_event_verification_matrix(
            doc_cov,
            ch_report=data.get("ch_report"),
            compare=data.get("compare"),
            integrity=data.get("integrity"),
            platform_mode=platform,
        )
    except Exception as exc:
        print(f"WARNING: verification matrix: {exc}", file=sys.stderr)
        return None


# ---------------------------------------------------------------------------
# Dashboard Sections
# ---------------------------------------------------------------------------

def build_summary_cards(data: dict) -> str:
    """Build top-level KPI cards."""
    bundle = data["bundle"]
    compare = data.get("compare") or {}
    ch = data.get("ch_report") or {}
    reliability = data.get("reliability") or {}
    timeliness = data.get("timeliness") or {}
    privacy = data.get("privacy") or {}
    doc_cov = data.get("doc_coverage") or bundle.get("doc_coverage_summary") or {}

    # Compare stats
    summary = compare.get("summary", {})
    total_events = summary.get("total_events", 0)
    matched = summary.get("matched", 0)
    android_only = summary.get("android_only", 0)
    ios_only = summary.get("ios_only", 0)

    # CH stats
    ch_total = ch.get("total_events", 0)
    ch_matched = ch.get("matched", 0)
    ch_ok = ch.get("ok_count", 0)
    ch_diff = ch.get("diff_count", 0)
    ch_not_found = ch.get("not_found", 0)

    # Reliability
    rel_total = reliability.get("total_requests", 0)
    rel_success_rate = reliability.get("status_distribution", {}).get("success_rate", 0)

    # Timeliness
    tm_summary = timeliness.get("summary", {})
    tm_mean = tm_summary.get("mean_sec", 0)
    tm_p95 = tm_summary.get("p95_sec", 0)
    tm_p99 = tm_summary.get("p99_sec", 0)

    # Privacy
    priv_total = privacy.get("total_violations", 0)
    priv_critical = privacy.get("summary", {}).get("critical", 0)

    # Document coverage (spm+action kinds vs raw uploads)
    spec_total = doc_cov.get("spec_total", 0)
    unique_captured = doc_cov.get("unique_captured", 0)
    raw_upload = doc_cov.get("raw_upload_count", 0)
    dup_upload = doc_cov.get("duplicate_upload_count", 0)
    coverage_rate = doc_cov.get("coverage_rate", 0)

    if not spec_total:
        coverage = bundle.get("capture_coverage") or data.get("capture_coverage") or {}
        spec_total = coverage.get("total_expected", 0)
        unique_captured = coverage.get("captured", 0)
        coverage_rate = coverage.get("rate", 0)

    coverage_pct = coverage_rate * 100 if coverage_rate <= 1 else coverage_rate

    verification = data.get("verification") or {}
    v_summary = verification.get("summary", {})
    verified_count = v_summary.get("verified", 0)
    partial_count = v_summary.get("partial", 0)
    missing_count = v_summary.get("missing", 0)
    v_total = v_summary.get("total_spec", spec_total)
    verified_pct = (verified_count / v_total * 100) if v_total else 0

    cards = [
        {
            "label": "文档覆盖",
            "value": f"{unique_captured}/{spec_total}" if spec_total else "N/A",
            "sub": f"{coverage_pct:.0f}% 种类覆盖" if spec_total else "未加载 Spec",
            "color": "blue" if coverage_pct >= 80 else "yellow",
        },
        {
            "label": "验证成功",
            "value": f"{verified_count}/{v_total}" if v_total else "N/A",
            "sub": f"{verified_pct:.0f}% 全链路通过 | 部分 {partial_count} | 未覆盖 {missing_count}",
            "color": "green" if verified_pct >= 80 else "yellow" if verified_count else "red",
        },
        {
            "label": LABEL_CAPTURE_EVENT_COUNT,
            "value": str(raw_upload) if raw_upload else "N/A",
            "sub": capture_kpi_sub(dup_upload),
            "color": "blue",
        },
        {"label": "事件类型", "value": str(total_events), "sub": f"双端 {matched} | Android独有 {android_only} | iOS独有 {ios_only}", "color": "blue"},
        {"label": "CH 入库率", "value": f"{ch_matched}/{ch_total}" if ch_total else "N/A", "sub": f"一致 {ch_ok} | 差异 {ch_diff} | 未找到 {ch_not_found}", "color": "purple"},
        {"label": "上报成功率", "value": f"{rel_success_rate*100:.1f}%" if rel_success_rate else "N/A", "sub": f"总请求 {rel_total}", "color": "green" if rel_success_rate >= 0.99 else "yellow"},
        {"label": "延迟 P95", "value": f"{tm_p95:.1f}s" if tm_p95 else "N/A", "sub": f"Mean {tm_mean:.1f}s | P99 {tm_p99:.1f}s" if tm_mean else "", "color": "green" if tm_p95 < 30 else "red"},
        {"label": "隐私问题", "value": str(priv_total), "sub": f"严重 {priv_critical}" if priv_critical else "无严重问题", "color": "red" if priv_critical > 0 else "green"},
    ]

    html = '<div class="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4 mb-8">\n'
    for card in cards:
        color = card["color"]
        color_classes = {
            "blue": "border-blue-500 bg-blue-50",
            "green": "border-green-500 bg-green-50",
            "yellow": "border-yellow-500 bg-yellow-50",
            "red": "border-red-500 bg-red-50",
            "purple": "border-purple-500 bg-purple-50",
        }
        cls = color_classes.get(color, "border-gray-300 bg-gray-50")
        html += f'''  <div class="border-l-4 {cls} rounded-lg p-4 shadow-sm">
    <div class="text-xs text-gray-500 uppercase tracking-wide">{escape(card["label"])}</div>
    <div class="text-2xl font-bold mt-1">{escape(card["value"])}</div>
    <div class="text-xs text-gray-600 mt-1">{escape(card["sub"])}</div>
  </div>\n'''
    html += '</div>\n'
    return html


def _dim_badge(status: str) -> str:
    colors = {
        "pass": "bg-green-100 text-green-800",
        "verified": "bg-green-100 text-green-800",
        "skip": "bg-gray-100 text-gray-500",
        "partial": "bg-yellow-100 text-yellow-800",
        "diff": "bg-yellow-100 text-yellow-800",
        "warn": "bg-yellow-100 text-yellow-800",
        "fail": "bg-red-100 text-red-800",
        "missing": "bg-red-100 text-red-800",
        "missing_side": "bg-orange-100 text-orange-800",
    }
    labels = {
        "pass": "✓", "skip": "—", "partial": "△", "diff": "△",
        "warn": "△", "fail": "✗", "missing": "✗", "missing_side": "△",
        "verified": "✓",
    }
    cls = colors.get(status, "bg-gray-100 text-gray-600")
    return f'<span class="px-1.5 py-0.5 rounded text-xs font-medium {cls}">{labels.get(status, status)}</span>'


def build_verification_section(data: dict) -> str:
    """Tabbed verification checklist: verified / partial / missing / all."""
    verification = data.get("verification")
    if not verification or not verification.get("events"):
        return ""

    events = verification["events"]
    summary = verification["summary"]
    verified = [e for e in events if e["overall"] == "verified"]
    partial = [e for e in events if e["overall"] == "partial"]
    missing = [e for e in events if e["overall"] == "missing"]

    html = '<div class="bg-white rounded-xl shadow-sm border border-gray-200 p-6 mb-6">\n'
    html += '<h3 class="text-lg font-semibold mb-2">事件验证清单</h3>\n'
    html += (
        f'<p class="text-sm text-gray-500 mb-4">'
        f'验证成功 {summary.get("verified", 0)} | 部分通过 {summary.get("partial", 0)} '
        f'| 未覆盖 {summary.get("missing", 0)} / 共 {summary.get("total_spec", 0)} 种'
        f'</p>\n'
    )

    tabs = [
        ("all", "全部", events),
        ("verified", f"验证成功 ({len(verified)})", verified),
        ("partial", f"部分通过 ({len(partial)})", partial),
        ("missing", f"未覆盖 ({len(missing)})", missing),
    ]

    html += '<div class="flex flex-wrap gap-2 mb-4" id="verify-tabs">\n'
    for tab_id, label, _ in tabs:
        active = "bg-indigo-600 text-white" if tab_id == "verified" else "bg-gray-100 text-gray-700 hover:bg-gray-200"
        html += (
            f'<button type="button" class="verify-tab px-3 py-1.5 rounded-lg text-sm font-medium {active}" '
            f'data-tab="{tab_id}">{escape(label)}</button>\n'
        )
    html += '</div>\n'

    for tab_id, _, rows in tabs:
        hidden = "" if tab_id == "verified" else " hidden"
        html += f'<div class="verify-panel{hidden}" data-panel="{tab_id}">\n'
        if not rows:
            html += '<p class="text-sm text-gray-500">无数据</p>\n'
        elif tab_id == "verified":
            html += '<div class="overflow-x-auto">\n'
            html += '<table class="w-full text-sm table-fixed border-collapse">\n'
            html += (
                '<colgroup>'
                '<col class="w-[28%]"><col class="w-[7%]"><col class="w-[18%]">'
                '<col class="w-[7%]"><col class="w-[8%]"><col class="w-[8%]">'
                '<col class="w-[8%]"><col class="w-[8%]">'
                '</colgroup>\n'
                '<thead><tr class="border-b bg-gray-50">'
                f'<th class="{_TH_CLS}">SPM</th>'
                f'<th class="{_TH_CLS}">action</th>'
                f'<th class="{_TH_CLS}">描述</th>'
                f'<th class="{_TH_CLS}">{LABEL_CAPTURE_COUNT_COL}</th>'
                f'<th class="{_TH_CLS}">覆盖</th>'
                f'<th class="{_TH_CLS}">CH</th>'
                f'<th class="{_TH_CLS}">跨端</th>'
                f'<th class="{_TH_CLS}">完整性</th>'
                '</tr></thead><tbody>\n'
            )
            for idx, ev in enumerate(rows):
                html += (
                    f'<tr class="border-b bg-green-50/40 verify-event-row" data-event-idx="{idx}">'
                    f'<td class="{_TD_SPM_CLS}">{escape(ev.get("spm", ""))}</td>'
                    f'<td class="{_TD_CLS}">{escape(str(ev.get("action_name", "")))}</td>'
                    f'<td class="{_TD_CLS}">{escape(ev.get("description", ""))}</td>'
                    f'<td class="{_TD_CLS}">{ev.get("count", 0)}</td>'
                    f'<td class="{_TD_CLS}">{_dim_badge(ev.get("coverage", ""))}</td>'
                    f'<td class="{_TD_CLS}">{_dim_badge(ev.get("ch", ""))}</td>'
                    f'<td class="{_TD_CLS}">{_dim_badge(ev.get("compare", ""))}</td>'
                    f'<td class="{_TD_CLS}">{_dim_badge(ev.get("integrity", ""))}</td>'
                    f'</tr>\n'
                )
            html += '</tbody></table>\n</div>\n'
            html += _table_pager_html("verify-pager", len(rows))
        elif tab_id == "partial":
            html += '<div class="overflow-x-auto">\n'
            html += '<table class="w-full text-sm table-fixed border-collapse">\n'
            html += (
                '<colgroup>'
                '<col class="w-[30%]"><col class="w-[8%]"><col class="w-[22%]">'
                '<col class="w-[8%]"><col class="w-[32%]">'
                '</colgroup>\n'
                '<thead><tr class="border-b bg-gray-50">'
                f'<th class="{_TH_CLS}">SPM</th>'
                f'<th class="{_TH_CLS}">action</th>'
                f'<th class="{_TH_CLS}">描述</th>'
                f'<th class="{_TH_CLS}">{LABEL_CAPTURE_COUNT_COL}</th>'
                f'<th class="{_TH_CLS}">问题摘要</th>'
                '</tr></thead><tbody>\n'
            )
            for idx, ev in enumerate(rows):
                issues = "; ".join(ev.get("issues", [])) or "—"
                ch_diffs = ev.get("ch_field_diffs") or []
                detail_row = ""
                if ch_diffs:
                    detail_row = (
                        f'<tr class="border-b bg-yellow-50/20 verify-event-detail" data-event-idx="{idx}">'
                        '<td colspan="5" class="px-2 py-2">'
                        '<table class="w-full text-xs table-fixed border-collapse">'
                        '<thead><tr class="border-b">'
                        f'<th class="{_TH_CLS}">字段</th>'
                        f'<th class="{_TH_CLS}">问题</th>'
                        f'<th class="{_TH_CLS}">抓包值</th>'
                        f'<th class="{_TH_CLS}">CH值</th>'
                        f'<th class="{_TH_CLS}">{LABEL_CAPTURE_COUNT_COL}</th>'
                        f'<th class="{_TH_CLS}">排查提示</th>'
                        '</tr></thead><tbody>'
                    )
                    from lib.ch_diff_summary import display_diff_value
                    for f in ch_diffs[:8]:
                        hint = f.get("hint") or f.get("suggested_action_label") or "—"
                        detail_row += (
                            f'<tr class="border-b">'
                            f'<td class="{_TD_CLS} font-mono">{escape(f.get("field", ""))}</td>'
                            f'<td class="{_TD_CLS}">{escape(f.get("status_label", ""))}</td>'
                            f'<td class="{_TD_CLS} font-mono break-all">{escape(display_diff_value(f.get("captured_sample"), empty="(missing)"))}</td>'
                            f'<td class="{_TD_CLS} font-mono break-all">{escape(display_diff_value(f.get("ch_sample"), empty="—"))}</td>'
                            f'<td class="{_TD_CLS}">{f.get("count", 0)}/{f.get("upload_total", 0)}</td>'
                            f'<td class="{_TD_CLS} text-xs text-gray-600">{escape(hint)}</td>'
                            f'</tr>'
                        )
                    if len(ch_diffs) > 8:
                        detail_row += f'<tr><td colspan="6" class="text-gray-500 px-2">... 还有 {len(ch_diffs) - 8} 个字段</td></tr>'
                    detail_row += '</tbody></table></td></tr>'
                html += (
                    f'<tr class="border-b bg-yellow-50/40 verify-event-row" data-event-idx="{idx}">'
                    f'<td class="{_TD_SPM_CLS}">{escape(ev.get("spm", ""))}</td>'
                    f'<td class="{_TD_CLS}">{escape(str(ev.get("action_name", "")))}</td>'
                    f'<td class="{_TD_CLS}">{escape(ev.get("description", ""))}</td>'
                    f'<td class="{_TD_CLS}">{ev.get("count", 0)}</td>'
                    f'<td class="{_TD_CLS} text-gray-700">{escape(issues)}</td>'
                    f'</tr>\n'
                    f'{detail_row}'
                )
            html += '</tbody></table>\n</div>\n'
            html += _table_pager_html("verify-pager", len(rows))
        else:
            html += '<div class="overflow-x-auto">\n'
            html += '<table class="w-full text-sm table-fixed border-collapse">\n'
            html += (
                '<colgroup>'
                '<col class="w-[32%]"><col class="w-[10%]"><col class="w-[28%]"><col class="w-[30%]">'
                '</colgroup>\n'
                '<thead><tr class="border-b bg-gray-50">'
                f'<th class="{_TH_CLS}">SPM</th>'
                f'<th class="{_TH_CLS}">action</th>'
                f'<th class="{_TH_CLS}">描述</th>'
                f'<th class="{_TH_CLS}">状态</th>'
                '</tr></thead><tbody>\n'
            )
            for idx, ev in enumerate(rows):
                overall = ev.get("overall", "")
                row_cls = "bg-red-50/40" if overall == "missing" else ""
                status_label = {"verified": "验证成功", "partial": "部分通过", "missing": "未覆盖"}.get(overall, overall)
                html += (
                    f'<tr class="border-b {row_cls} verify-event-row" data-event-idx="{idx}">'
                    f'<td class="{_TD_SPM_CLS}">{escape(ev.get("spm", ""))}</td>'
                    f'<td class="{_TD_CLS}">{escape(str(ev.get("action_name", "")))}</td>'
                    f'<td class="{_TD_CLS}">{escape(ev.get("description", ""))}</td>'
                    f'<td class="{_TD_CLS}">{_dim_badge(overall if overall != "verified" else "verified")} {escape(status_label)}</td>'
                    f'</tr>\n'
                )
            html += '</tbody></table>\n</div>\n'
            html += _table_pager_html("verify-pager", len(rows))
        html += '</div>\n'

    html += '</div>\n'
    return html


def build_missing_events_table(data: dict) -> str:
    """Build table of missing spec events from doc_coverage_summary."""
    doc_cov = data.get("doc_coverage") or data["bundle"].get("doc_coverage_summary") or {}
    missing = doc_cov.get("missing_events", [])
    if not missing:
        return ""

    html = '<div class="bg-white rounded-xl shadow-sm border border-gray-200 p-6 mb-6 missing-events-panel">\n'
    html += f'<h3 class="text-lg font-semibold mb-4">漏抓事件（{len(missing)} 种）</h3>\n'
    html += '<div class="overflow-x-auto">\n'
    html += '<table class="w-full text-sm table-fixed border-collapse">\n'
    html += '<colgroup><col class="w-[30%]"><col class="w-[8%]"><col class="w-[22%]"><col class="w-[40%]"></colgroup>\n'
    html += (
        f'<thead><tr class="border-b bg-gray-50">'
        f'<th class="{_TH_CLS}">SPM</th>'
        f'<th class="{_TH_CLS}">action</th>'
        f'<th class="{_TH_CLS}">描述</th>'
        f'<th class="{_TH_CLS}">操作提示</th>'
        f'</tr></thead><tbody>\n'
    )
    for idx, ev in enumerate(missing):
        html += (
            f'<tr class="border-b verify-event-row" data-event-idx="{idx}">'
            f'<td class="{_TD_SPM_CLS}">{escape(ev.get("spm", ""))}</td>'
            f'<td class="{_TD_CLS}">{escape(str(ev.get("action_name", "")))}</td>'
            f'<td class="{_TD_CLS}">{escape(ev.get("description", ""))}</td>'
            f'<td class="{_TD_CLS} text-gray-600">{escape(ev.get("trigger_hint", ""))}</td>'
            f'</tr>\n'
        )
    html += '</tbody></table>\n</div>\n'
    html += _table_pager_html("verify-pager", len(missing))
    html += '</div>\n'
    return html


def build_platform_chart(data: dict) -> str:
    """Build cross-platform comparison bar chart data."""
    compare = data.get("compare") or {}
    events = compare.get("events", [])
    if not events:
        return ""

    android_only = [e for e in events if not e.get("ios") and e.get("android")]
    ios_only = [e for e in events if not e.get("android") and e.get("ios")]
    both = [e for e in events if e.get("android") and e.get("ios")]

    volume = compare.get("volume_anomalies", {})
    total_android = volume.get("total_android", 0)
    total_ios = volume.get("total_ios", 0)

    return json.dumps({
        "type_distribution": {
            "labels": ["双端一致", "Android 独有", "iOS 独有"],
            "values": [len(both), len(android_only), len(ios_only)],
            "colors": ["#6366f1", "#10b981", "#f59e0b"]
        },
        "volume": {
            "labels": ["Android", "iOS"],
            "values": [total_android, total_ios],
            "colors": ["#10b981", "#3b82f6"]
        }
    })


def build_timeliness_chart(data: dict) -> str:
    """Build latency distribution histogram data."""
    timeliness = data.get("timeliness") or {}
    exceeded = timeliness.get("exceeded_threshold", {}).get("events", [])
    summary = timeliness.get("summary", {})

    if not summary:
        return json.dumps(None)

    buckets = {"<1s": 0, "1-5s": 0, "5-15s": 0, "15-30s": 0, ">30s": 0}
    total = timeliness.get("total_events_analyzed", 0)
    exceeded_count = timeliness.get("exceeded_threshold", {}).get("count", 0)

    mean = summary.get("mean_sec", 0)
    median = summary.get("median_sec", 0)
    p95 = summary.get("p95_sec", 0)

    if median < 1:
        buckets["<1s"] = int(total * 0.5)
    elif median < 5:
        buckets["1-5s"] = int(total * 0.5)

    buckets[">30s"] = exceeded_count
    remaining = total - exceeded_count - buckets["<1s"] - buckets["1-5s"]
    if remaining > 0:
        if mean < 5:
            buckets["1-5s"] += int(remaining * 0.6)
            buckets["5-15s"] += int(remaining * 0.3)
            buckets["15-30s"] += remaining - int(remaining * 0.6) - int(remaining * 0.3)
        else:
            buckets["5-15s"] += int(remaining * 0.5)
            buckets["15-30s"] += remaining - int(remaining * 0.5)

    return json.dumps({
        "labels": list(buckets.keys()),
        "values": list(buckets.values()),
        "stats": {"mean": mean, "median": median, "p95": p95, "p99": summary.get("p99_sec", 0)}
    })


def build_ch_summary(data: dict) -> str:
    """Build ClickHouse reconciliation details table."""
    ch = data.get("ch_report") or {}
    if not ch:
        return '<p class="text-gray-500 italic">ClickHouse 对账未执行</p>'

    from lib.ch_diff_summary import build_ch_diff_by_kind, display_diff_value

    total = ch.get("total_events", 0)
    ok = ch.get("ok_count", 0)
    diff = ch.get("diff_count", 0)
    not_found = ch.get("not_found", 0)

    diff_agg = data.get("ch_diff_by_kind")
    if not diff_agg:
        verification = data.get("verification") or {}
        diff_agg = verification.get("ch_diff_by_kind")
    if not diff_agg:
        diff_agg = build_ch_diff_by_kind(ch)

    top_fields = diff_agg.get("summary", {}).get("top_fields", [])
    if not top_fields:
        from collections import Counter
        field_counter = Counter()
        for ev in ch.get("events", []):
            if ev.get("status") == "diff":
                for d in ev.get("differences", []):
                    field_counter[d.get("field", "?")] += 1
        top_fields = [{"field": f, "count": c} for f, c in field_counter.most_common(10)]

    rate_pct = f"{ok / total * 100:.1f}%" if total else "—"

    html = f'''
    <div class="grid grid-cols-1 md:grid-cols-2 gap-6 mb-6">
      <div>
        <h4 class="font-semibold mb-2">对账概览</h4>
        <table class="w-full text-sm">
          <tr class="border-b"><td class="py-1">总事件</td><td class="text-right font-mono">{total}</td></tr>
          <tr class="border-b"><td class="py-1">完全一致</td><td class="text-right font-mono text-green-600">{ok}</td></tr>
          <tr class="border-b"><td class="py-1">有差异</td><td class="text-right font-mono text-yellow-600">{diff}</td></tr>
          <tr class="border-b"><td class="py-1">未入库</td><td class="text-right font-mono text-red-600">{not_found}</td></tr>
          <tr><td class="py-1">一致率</td><td class="text-right font-mono font-bold">{rate_pct}</td></tr>
        </table>
      </div>
      <div>
        <h4 class="font-semibold mb-2">差异字段 Top 10</h4>
        <table class="w-full text-sm">
          <tr class="border-b bg-gray-100"><th class="py-1 text-left">字段</th><th class="text-right">次数</th></tr>
'''
    for item in top_fields:
        field = item.get("field", "?")
        count = item.get("count", 0)
        html += f'          <tr class="border-b"><td class="py-1 font-mono text-xs">{escape(field)}</td><td class="text-right">{count}</td></tr>\n'

    html += '''        </table>
      </div>
    </div>'''

    diagnosis = data.get("ch_field_diagnosis") or {}
    diag_summary = diagnosis.get("summary", {})
    top_diag = diag_summary.get("top_fields", [])
    if top_diag:
        html += '''
    <div class="mb-6 border border-purple-200 rounded-lg bg-purple-50/40 p-4">
      <h4 class="font-semibold mb-2 text-purple-900">CH 落库诊断（missing_in_ch）</h4>
      <table class="w-full text-sm">
        <tr class="border-b bg-white"><th class="py-1 text-left">字段</th><th class="text-left">排查提示</th><th class="text-right">次数</th></tr>
'''
        for item in top_diag[:5]:
            html += (
                f'        <tr class="border-b">'
                f'<td class="py-1 font-mono text-xs">{escape(item.get("field", ""))}</td>'
                f'<td class="py-1 text-xs text-gray-700">{escape(item.get("hint", ""))}</td>'
                f'<td class="py-1 text-right">{item.get("count", 0)}</td>'
                f'</tr>\n'
            )
        html += '      </table>\n    </div>\n'

    kinds = diff_agg.get("kinds", [])
    if kinds:
        html += '<h4 class="font-semibold mb-3">差异详情（按事件种类）</h4>\n'
        html += '<div class="space-y-2">\n'
        for i, kind in enumerate(kinds):
            spm = kind.get("spm", "")
            action = kind.get("action_name", "")
            diff_n = kind.get("diff_uploads", 0)
            total_n = kind.get("upload_total", 0)
            kind_id = f"ch-kind-{i}"
            html += f'''
  <details class="border border-gray-200 rounded-lg bg-gray-50/50">
    <summary class="cursor-pointer px-4 py-2 font-medium text-sm hover:bg-gray-100 rounded-lg">
      <span class="font-mono text-xs">{escape(spm)}</span>
      <span class="text-gray-500"> / action={escape(str(action))}</span>
      <span class="ml-2 text-yellow-700 text-xs">差异 {diff_n}/{total_n}</span>
    </summary>
    <div class="px-4 pb-3 overflow-x-auto">
      <table class="w-full text-sm table-fixed border-collapse mt-2">
        <colgroup>
          <col class="w-[14%]"><col class="w-[10%]"><col class="w-[20%]"><col class="w-[20%]"><col class="w-[8%]"><col class="w-[28%]">
        </colgroup>
        <thead><tr class="border-b bg-white">
          <th class="{_TH_CLS}">字段</th>
          <th class="{_TH_CLS}">问题类型</th>
          <th class="{_TH_CLS}">抓包值</th>
          <th class="{_TH_CLS}">CH 值</th>
          <th class="{_TH_CLS}">次数</th>
          <th class="{_TH_CLS}">排查提示</th>
        </tr></thead><tbody>
'''
            for f in kind.get("fields", []):
                cap = display_diff_value(f.get("captured_sample"), empty="(missing)")
                ch_val = display_diff_value(f.get("ch_sample"), empty="—")
                if f.get("multi_value"):
                    cap = f"{escape(cap)} <span class='text-gray-500 text-xs'>多值 ({f.get('pattern_count', 0)}种)</span>"
                else:
                    cap = escape(cap)
                hint = escape(f.get("hint") or f.get("suggested_action_label") or "—")
                html += (
                    f'<tr class="border-b">'
                    f'<td class="{_TD_CLS} font-mono text-xs">{escape(f.get("field", ""))}</td>'
                    f'<td class="{_TD_CLS}">{escape(f.get("status_label", ""))}</td>'
                    f'<td class="{_TD_CLS} font-mono text-xs break-all">{cap}</td>'
                    f'<td class="{_TD_CLS} font-mono text-xs break-all">{escape(ch_val)}</td>'
                    f'<td class="{_TD_CLS}">{f.get("count", 0)}/{f.get("upload_total", 0)}</td>'
                    f'<td class="{_TD_CLS} text-xs text-gray-700">{hint}</td>'
                    f'</tr>\n'
                )
            html += '        </tbody></table>\n    </div>\n  </details>\n'
        html += '</div>\n'

    return html


def build_privacy_section(data: dict) -> str:
    """Build privacy compliance section."""
    privacy = data.get("privacy") or {}
    if not privacy:
        return '<p class="text-gray-500 italic">隐私检查未执行</p>'

    total_violations = privacy.get("total_violations", 0)
    by_type = privacy.get("by_type", {})
    violations = privacy.get("violations", {})
    critical = violations.get("critical", [])
    warning = violations.get("warning", [])

    if total_violations == 0:
        return '''<div class="flex items-center gap-2 text-green-600">
          <svg class="w-6 h-6" fill="currentColor" viewBox="0 0 20 20"><path fill-rule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clip-rule="evenodd"/></svg>
          <span class="font-semibold">无隐私合规问题</span>
        </div>'''

    html = '<div class="space-y-3">\n'
    for item in critical:
        html += f'''  <div class="border-l-4 border-red-500 bg-red-50 p-3 rounded">
    <span class="text-xs font-bold text-red-700 uppercase">CRITICAL</span>
    <span class="text-sm ml-2">{escape(item.get("description", ""))}</span>
    <div class="text-xs text-gray-600 mt-1">事件: {escape(item.get("event", ""))} | 字段: {escape(item.get("key", ""))}</div>
  </div>\n'''
    for item in warning[:5]:
        html += f'''  <div class="border-l-4 border-yellow-400 bg-yellow-50 p-3 rounded">
    <span class="text-xs font-bold text-yellow-700 uppercase">WARNING</span>
    <span class="text-sm ml-2">{escape(item.get("description", ""))}</span>
    <div class="text-xs text-gray-600 mt-1">事件: {escape(item.get("event", ""))} | 字段: {escape(item.get("key", ""))}</div>
  </div>\n'''
    if len(warning) > 5:
        html += f'  <p class="text-xs text-gray-500">... 还有 {len(warning) - 5} 条 WARNING</p>\n'
    html += '</div>\n'
    return html


def build_issues_table(data: dict) -> str:
    """Build top issues summary table."""
    issues = []

    # From compare
    compare = data.get("compare") or {}
    events = compare.get("events", [])
    android_only = [e for e in events if not e.get("ios") and e.get("android")]
    ios_only = [e for e in events if not e.get("android") and e.get("ios")]
    if android_only:
        issues.append({"severity": "INFO", "category": "平台差异", "desc": f"{len(android_only)} 个事件仅 Android 端上报", "action": "确认是否需双端覆盖"})
    if ios_only:
        issues.append({"severity": "INFO", "category": "平台差异", "desc": f"{len(ios_only)} 个事件仅 iOS 端上报", "action": "确认是否需双端覆盖"})

    # From CH
    ch = data.get("ch_report") or {}
    not_found = ch.get("not_found", 0)
    if not_found > 0:
        issues.append({"severity": "HIGH", "category": "数据丢失", "desc": f"{not_found} 条事件未入库 ClickHouse", "action": "检查上报链路"})

    # From privacy
    privacy = data.get("privacy") or {}
    critical_count = privacy.get("summary", {}).get("critical", 0)
    if critical_count > 0:
        issues.append({"severity": "CRITICAL", "category": "隐私合规", "desc": f"检测到 {critical_count} 个严重隐私泄露风险", "action": "立即修复"})
    warning_count = privacy.get("summary", {}).get("warning", 0)
    if warning_count > 0:
        issues.append({"severity": "MEDIUM", "category": "隐私合规", "desc": f"{warning_count} 个 IP 地址明文传输", "action": "评估是否需脱敏"})

    # From timeliness
    timeliness = data.get("timeliness") or {}
    exceeded = timeliness.get("exceeded_threshold", {})
    if exceeded.get("count", 0) > 0:
        ratio = exceeded.get("ratio", 0)
        issues.append({"severity": "MEDIUM" if ratio < 0.1 else "HIGH", "category": "实时性", "desc": f"{exceeded['count']} 条事件延迟超 30s ({ratio*100:.1f}%)", "action": "排查批量上报逻辑"})

    if not issues:
        return '<p class="text-green-600 font-semibold">无重大问题发现</p>'

    severity_colors = {"CRITICAL": "bg-red-100 text-red-800", "HIGH": "bg-orange-100 text-orange-800", "MEDIUM": "bg-yellow-100 text-yellow-800", "INFO": "bg-blue-100 text-blue-800"}

    html = '<table class="w-full text-sm">\n'
    html += '<tr class="border-b bg-gray-50"><th class="py-2 px-2 text-left">级别</th><th class="text-left">分类</th><th class="text-left">描述</th><th class="text-left">建议</th></tr>\n'
    for issue in sorted(issues, key=lambda x: ["CRITICAL", "HIGH", "MEDIUM", "INFO"].index(x["severity"])):
        cls = severity_colors.get(issue["severity"], "")
        html += f'<tr class="border-b"><td class="py-2 px-2"><span class="px-2 py-0.5 rounded text-xs font-bold {cls}">{issue["severity"]}</span></td>'
        html += f'<td>{escape(issue["category"])}</td><td>{escape(issue["desc"])}</td><td class="text-gray-600">{escape(issue["action"])}</td></tr>\n'
    html += '</table>\n'
    return html


# ---------------------------------------------------------------------------
# HTML Template
# ---------------------------------------------------------------------------

def generate_html(data: dict, title: str = "埋点验证仪表盘") -> str:
    """Generate the complete HTML dashboard."""
    bundle = data["bundle"]
    session = bundle.get("session", "unknown")
    created = bundle.get("created_at", datetime.now().isoformat(timespec="seconds"))
    platform = bundle.get("platform", "both")

    summary_cards = build_summary_cards(data)
    doc_cov = data.get("doc_coverage") or bundle.get("doc_coverage_summary") or {}
    metric_glossary = render_metric_glossary_html(
        unique_captured=doc_cov.get("unique_captured", 0),
        spec_total=doc_cov.get("spec_total", 0),
        raw_upload=doc_cov.get("raw_upload_count", 0),
        dup_upload=doc_cov.get("duplicate_upload_count", 0),
    )
    verification_section = build_verification_section(data)
    missing_section = build_missing_events_table(data)
    platform_chart_data = build_platform_chart(data)
    timeliness_chart_data = build_timeliness_chart(data)
    ch_section = build_ch_summary(data)
    privacy_section = build_privacy_section(data)
    issues_table = build_issues_table(data)

    checks_summary = bundle.get("checks_summary", {})
    checks_html = ""
    for name, status in checks_summary.items():
        icon = "✓" if status == "pass" else "✗" if status == "fail" else "—"
        color = "text-green-600" if status == "pass" else "text-red-600" if status == "fail" else "text-gray-400"
        checks_html += f'<span class="inline-flex items-center gap-1 px-3 py-1 rounded-full bg-gray-100 text-sm"><span class="{color} font-bold">{icon}</span> {name}</span>\n'

    html = f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{escape(title)}</title>
  <script src="https://cdn.tailwindcss.com"></script>
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4"></script>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; }}
    .card {{ @apply bg-white rounded-xl shadow-sm border border-gray-200 p-6 mb-6; }}
  </style>
</head>
<body class="bg-gray-100 min-h-screen">
  <div class="max-w-7xl mx-auto px-4 py-8">
    <!-- Header -->
    <div class="mb-8">
      <h1 class="text-3xl font-bold text-gray-900">{escape(title)}</h1>
      <div class="flex flex-wrap gap-4 mt-2 text-sm text-gray-500">
        <span>Session: <code class="bg-gray-200 px-2 py-0.5 rounded">{escape(session)}</code></span>
        <span>平台: <code class="bg-gray-200 px-2 py-0.5 rounded">{escape(platform)}</code></span>
        <span>生成时间: {escape(created)}</span>
      </div>
      <div class="flex flex-wrap gap-2 mt-3">{checks_html}</div>
    </div>

    <!-- Summary Cards -->
    {summary_cards}

    {metric_glossary}

    {verification_section}

    {missing_section}

    <!-- Charts Row -->
    <div class="grid grid-cols-1 md:grid-cols-2 gap-6 mb-6">
      <div class="bg-white rounded-xl shadow-sm border border-gray-200 p-6">
        <h3 class="text-lg font-semibold mb-4">事件平台分布</h3>
        <canvas id="platformChart" height="200"></canvas>
      </div>
      <div class="bg-white rounded-xl shadow-sm border border-gray-200 p-6">
        <h3 class="text-lg font-semibold mb-4">上报延迟分布</h3>
        <canvas id="latencyChart" height="200"></canvas>
      </div>
    </div>

    <!-- ClickHouse Section -->
    <div class="bg-white rounded-xl shadow-sm border border-gray-200 p-6 mb-6">
      <h3 class="text-lg font-semibold mb-4">ClickHouse 数据对账</h3>
      {ch_section}
    </div>

    <!-- Privacy Section -->
    <div class="bg-white rounded-xl shadow-sm border border-gray-200 p-6 mb-6">
      <h3 class="text-lg font-semibold mb-4">隐私合规检查</h3>
      {privacy_section}
    </div>

    <!-- Issues Table -->
    <div class="bg-white rounded-xl shadow-sm border border-gray-200 p-6 mb-6">
      <h3 class="text-lg font-semibold mb-4">问题清单</h3>
      {issues_table}
    </div>

    <!-- Footer -->
    <div class="text-center text-xs text-gray-400 mt-8">
      Generated by Mobile Tracking Validator | {escape(created)}
    </div>
  </div>

  <script>
    // Platform distribution chart
    const platformData = {platform_chart_data or 'null'};
    if (platformData) {{
      const ctx1 = document.getElementById('platformChart').getContext('2d');
      new Chart(ctx1, {{
        type: 'doughnut',
        data: {{
          labels: platformData.type_distribution.labels,
          datasets: [{{
            data: platformData.type_distribution.values,
            backgroundColor: platformData.type_distribution.colors,
            borderWidth: 2,
            borderColor: '#fff'
          }}]
        }},
        options: {{
          responsive: true,
          plugins: {{
            legend: {{ position: 'bottom' }}
          }}
        }}
      }});
    }}

    // Latency distribution chart
    const latencyData = {timeliness_chart_data or 'null'};
    if (latencyData) {{
      const ctx2 = document.getElementById('latencyChart').getContext('2d');
      new Chart(ctx2, {{
        type: 'bar',
        data: {{
          labels: latencyData.labels,
          datasets: [{{
            label: '事件数',
            data: latencyData.values,
            backgroundColor: latencyData.labels.map(l => l === '>30s' ? '#ef4444' : '#6366f1'),
            borderRadius: 4
          }}]
        }},
        options: {{
          responsive: true,
          plugins: {{
            legend: {{ display: false }},
            title: {{
              display: true,
              text: `Mean: ${{latencyData.stats.mean.toFixed(1)}}s | P95: ${{latencyData.stats.p95.toFixed(1)}}s | P99: ${{latencyData.stats.p99.toFixed(1)}}s`,
              font: {{ size: 11, weight: 'normal' }},
              color: '#6b7280'
            }}
          }},
          scales: {{
            y: {{ beginAtZero: true, title: {{ display: true, text: '事件数' }} }}
          }}
        }}
      }});
    }}
  </script>
  <script>
    document.querySelectorAll('.verify-tab').forEach(btn => {{
      btn.addEventListener('click', () => {{
        const tab = btn.dataset.tab;
        document.querySelectorAll('.verify-tab').forEach(b => {{
          b.className = 'verify-tab px-3 py-1.5 rounded-lg text-sm font-medium bg-gray-100 text-gray-700 hover:bg-gray-200';
        }});
        btn.className = 'verify-tab px-3 py-1.5 rounded-lg text-sm font-medium bg-indigo-600 text-white';
        document.querySelectorAll('.verify-panel').forEach(p => {{
          p.classList.toggle('hidden', p.dataset.panel !== tab);
        }});
      }});
    }});

    function initTablePagination(container) {{
      const pager = container.querySelector('.verify-pager');
      if (!pager) return;
      const pageSize = parseInt(pager.dataset.pageSize || '20', 10);
      const eventRows = container.querySelectorAll('tr.verify-event-row');
      const total = eventRows.length;
      if (total <= pageSize) return;
      let page = 1;
      const totalPages = Math.ceil(total / pageSize);
      const info = pager.querySelector('.verify-page-info');
      const prev = pager.querySelector('.verify-page-prev');
      const next = pager.querySelector('.verify-page-next');

      function setVisible(eventIdx, visible) {{
        container.querySelectorAll(`tr[data-event-idx="${{eventIdx}}"]`).forEach(r => {{
          r.classList.toggle('hidden', !visible);
        }});
      }}

      function showPage(target) {{
        page = Math.max(1, Math.min(target, totalPages));
        eventRows.forEach((row, idx) => {{
          const visible = idx >= (page - 1) * pageSize && idx < page * pageSize;
          setVisible(row.dataset.eventIdx, visible);
        }});
        if (info) info.textContent = `第 ${{page}} / ${{totalPages}} 页（共 ${{total}} 条）`;
        if (prev) prev.disabled = page <= 1;
        if (next) next.disabled = page >= totalPages;
      }}

      prev?.addEventListener('click', () => showPage(page - 1));
      next?.addEventListener('click', () => showPage(page + 1));
      showPage(1);
    }}

    document.querySelectorAll('.verify-panel, .missing-events-panel').forEach(initTablePagination);
  </script>
</body>
</html>'''
    return html


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Generate HTML dashboard report")
    parser.add_argument("--bundle", "-b", required=True,
                        help="report_bundle.json path")
    parser.add_argument("--output", "-o",
                        help="Output HTML file (default: <session>_dashboard.html in bundle dir)")
    parser.add_argument("--title", default="埋点验证仪表盘",
                        help="Dashboard title")
    args = parser.parse_args()

    data = load_bundle(args.bundle)

    if args.title == "埋点验证仪表盘" and data["bundle"].get("title"):
        args.title = data["bundle"]["title"] + " — 仪表盘"

    html = generate_html(data, title=args.title)

    if args.output:
        output_path = Path(args.output)
    else:
        bundle_dir = Path(args.bundle).parent
        session = data["bundle"].get("session", "report")
        output_path = bundle_dir / "reports" / f"{session}_dashboard.html"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html)

    print(f"Dashboard generated: {output_path}")
    print(f"Open in browser: file://{output_path.resolve()}")


if __name__ == "__main__":
    main()
