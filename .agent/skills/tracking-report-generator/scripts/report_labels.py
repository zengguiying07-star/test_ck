"""Shared display labels for tracking validation reports (presentation layer only)."""

from __future__ import annotations

# Document coverage metrics
LABEL_CAPTURE_EVENT_COUNT = "抓包事件条数"
LABEL_KIND_DUP_TRIGGER = "同种类重复触发"
LABEL_CAPTURE_COUNT_COL = "抓包条数"

CAPTURE_FOOTNOTE = (
    "mitmproxy 代理捕获的埋点 HTTP 请求内事件；条数不去重。"
    "同种类重复 = 同一 spm+action 在测试期间第 2 次及以后的条数合计。"
)

# Duplicate detection (compare / traceId)
SECTION_TRACEID_DUP = "traceId 重复检测（跨端对比）"
TRACEID_DUP_INTRO = (
    "与文档覆盖率中的「同种类重复触发」不同，本节按 traceId 检测。"
)
LABEL_TRACEID_DUP_COUNT = "相同 traceId 多份上报"

# Reliability
LABEL_TRACEID_MULTI_SUCCESS = "同 traceId 多次成功（非重试）"

# Glossary
GLOSSARY_TITLE = "指标口径说明"


def capture_overview_bullet(unique_captured: int, spec_total: int, rate: float, raw: int) -> str:
    return (
        f"- **文档覆盖**：{unique_captured}/{spec_total}（种类，{rate * 100:.1f}%）；"
        f"抓包 {raw} 条（代理流量，不去重）"
    )


def capture_kpi_sub(dup_upload: int) -> str:
    if dup_upload:
        return f"同种类重复 {dup_upload} 条 · 代理流量不去重"
    return "代理流量不去重"


def render_metric_glossary_md(
    *,
    unique_captured: int = 0,
    spec_total: int = 0,
    raw_upload: int = 0,
    dup_upload: int = 0,
) -> str:
    """Markdown blockquote footnote for document coverage section."""
    lines = [
        f"> **{GLOSSARY_TITLE}**",
        f"> - **种类覆盖**：文档 spec 中已抓到的独立 spm+action 数"
        f"（当前 {unique_captured}/{spec_total}）。",
        f"> - **{LABEL_CAPTURE_EVENT_COUNT}**：本次 session 代理捕获的埋点事件总条数"
        f"（不去重，当前 {raw_upload}）。",
        f"> - **{LABEL_KIND_DUP_TRIGGER}**：同一 spm+action 在抓包中第 2 次及以后的条数合计"
        f"（当前 {dup_upload}）。",
        f"> - **traceId 重复**：见「{SECTION_TRACEID_DUP}」章节，按 traceId 去重前的多份上报。",
        "> - **CH 对账条数**：按 traceId 与 ClickHouse 逐条比对，与抓包条数独立统计。",
    ]
    return "\n".join(lines)


def render_metric_glossary_html(
    *,
    unique_captured: int = 0,
    spec_total: int = 0,
    raw_upload: int = 0,
    dup_upload: int = 0,
) -> str:
    """Collapsible HTML glossary below KPI cards."""
    return f'''
<details class="border border-gray-200 rounded-lg bg-gray-50/50 mb-6">
  <summary class="cursor-pointer px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-100 rounded-lg">
    {GLOSSARY_TITLE}
  </summary>
  <ul class="px-4 pb-3 text-sm text-gray-600 space-y-1 list-disc list-inside">
    <li><strong>种类覆盖</strong>：文档 spec 中已抓到的独立 spm+action 数（当前 {unique_captured}/{spec_total}）。</li>
    <li><strong>{LABEL_CAPTURE_EVENT_COUNT}</strong>：本次 session 代理捕获的埋点事件总条数（不去重，当前 {raw_upload}）。</li>
    <li><strong>{LABEL_KIND_DUP_TRIGGER}</strong>：同一 spm+action 在抓包中第 2 次及以后的条数合计（当前 {dup_upload}）。</li>
    <li><strong>traceId 重复</strong>：见「{SECTION_TRACEID_DUP}」章节，按 traceId 去重前的多份上报。</li>
    <li><strong>CH 对账条数</strong>：按 traceId 与 ClickHouse 逐条比对，与抓包条数独立统计。</li>
  </ul>
</details>
'''
