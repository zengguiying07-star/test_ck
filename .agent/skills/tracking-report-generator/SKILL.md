---
name: tracking-report-generator
description: >
  **报告生成的唯一入口**。基于 tracking-validator 产出的 JSON 文件，
  程序化生成 Markdown 格式的埋点验证报告。
  当用户提到"生成报告"、"出报告"、"埋点报告"、"tracking report"、
  "验证报告"、"对比报告"、"输出报告"时使用此 skill。
  Use this skill to generate a structured Markdown validation report
  from captured tracking data, comparison diffs, and ClickHouse reconciliation results.
---

# 埋点报告生成器

**本 skill 是报告生成的唯一入口**。`tracking-validator` 只负责验证分析，产出 `report_bundle.json` 及各阶段 JSON 文件；本 skill 消费这些产物，生成 Markdown 报告。

```
tracking-capture → tracking-validator → tracking-report-generator
                   ┌──────────────────┐   ┌─────────────────────────┐
                   │ 对比 → CH → 检查  │──▶│ report_bundle.json      │
                   │                  │   │           ↓             │
                   │ 产物: JSON 文件   │   │ generate_report.py      │
                   └──────────────────┘   │           ↓             │
                                          │ tracking_report.md      │
                                          └─────────────────────────┘
```

## 核心原则：先预览，后落盘

此 skill 遵循两阶段流程，避免在用户未确认前生成不合适的正式报告。

### 阶段 A：预览

生成完整报告前，**必须先运行预览**，让用户确认数据范围和关键发现是否符合预期：

```bash
python3 .agent/skills/tracking-report-generator/scripts/generate_report.py \
  --android <android_capture.json> \
  --ios <ios_capture.json> \
  --compare <compare_output.json> \
  --ch-report <validation_report.json> \
  --preview
```

预览输出包含：
- 数据概览（事件计数、匹配率）
- 关键发现（Top 5 跨平台差异、CH 对账问题、平台独有事件）
- 完整报告将包含的章节列表

**预览后必须询问用户**：「请确认是否落盘。回复「确认落盘」后生成完整报告。」

用户可在此时提出调整要求（如排除已知差异、自定义标题、补充说明等）。修改后重新预览，直到用户满意。

### 阶段 B：落盘（仅用户确认后）

用户明确回复「确认落盘」/「确认发布」/「可以写入」后，生成完整报告：

```bash
python3 .agent/skills/tracking-report-generator/scripts/generate_report.py \
  --android <android_capture.json> \
  --ios <ios_capture.json> \
  --compare <compare_output.json> \
  --ch-report <validation_report.json> \
  --output report.md \
  --title "自定义标题"
```

### 阶段 C：预览修订（未确认前）

用户要求修改时（如「排除 XX 事件」「加个标题」「只看业务埋点」），只调整预览内容，不生成正式报告。每次修订后再次请求确认。

## 输入参数

| 参数 | 必需 | 来源 | 说明 |
|------|:--:|------|------|
| `--android` | 否 | 阶段二拆分后的 Android 事件 JSON | 用于平台/类型计数 |
| `--ios` | 否 | 阶段二拆分后的 iOS 事件 JSON | 用于平台/类型计数 |
| `--compare` | 否 | `compare_tracking.py` stdout 重定向文件 | 跨平台差异 + 文档合规 |
| `--ch-report` | 否 | `validate_clickhouse.py --output` | ClickHouse 对账数据 |
| `--doc` | 否 | 用户提供的埋点文档路径 | 文档合规追溯 |
| `--output` | 否 | 输出路径（默认：`./tracking_report.md`） | |
| `--title` | 否 | 报告标题（默认：埋点验证报告） | |
| `--preview` | 否 | 生成预览而非完整报告 | |
| `--reliability` | 否 | `check_reliability.py` 输出 JSON | 上报可靠性数据 |
| `--timeliness` | 否 | `check_timeliness.py` 输出 JSON | 上报实时性数据 |
| `--privacy` | 否 | `check_privacy.py` 输出 JSON | 隐私合规检查数据 |
| `--sequence` | 否 | `check_event_sequence.py` 输出 JSON | 漏斗时序数据 |
| `--no-auto-detect` | 否 | 禁用自动发现报告文件 | |

**注意**：`--android`、`--ios`、`--compare` 现在均为可选。支持以下模式：
- **双端对比模式**：提供 `--android` + `--ios` + `--compare`
- **单端模式**：仅提供 `--ios` 或 `--android`（跳过跨平台比较章节）
- **纯检查模式**：仅提供增强检查参数（reliability/timeliness/privacy/sequence）

## 标准工作流：通过 Bundle 文件生成报告

`tracking-validator` 验证完成后输出 `report_bundle.json`，记录所有产物路径。**这是推荐的使用方式**：

```bash
# Step 1: 运行验证管道（tracking-validator skill）
python3 .agent/skills/tracking-validator/scripts/run_pipeline.py --input tracking_output.ndjson --platform ios
# 产出: captures/<session>/report_bundle.json

# Step 2: 预览报告
python3 .agent/skills/tracking-report-generator/scripts/generate_report.py \
  --bundle captures/<session>/report_bundle.json --preview

# Step 3: 确认后落盘
python3 .agent/skills/tracking-report-generator/scripts/generate_report.py \
  --bundle captures/<session>/report_bundle.json \
  --output captures/<session>/reports/tracking_report.md
```

`--bundle` 会自动填充所有产物路径（android/ios/compare/ch-report/reliability/timeliness/privacy/sequence）。显式传入的参数会覆盖 bundle 中的值。

### Bundle 文件结构

```json
{
  "version": "1.0",
  "session": "2026-06-04_login-test",
  "platform": "ios",
  "title": "登录模块埋点验证",
  "artifacts": {
    "ios_capture": "raw/tracking_ios.json",
    "ch_report": "reports/validation_report.json",
    "reliability": "reports/reliability_report.json",
    "verified_events": "reports/verified_events_summary.json",
    "ch_diff_by_kind": "reports/ch_diff_by_kind.json",
    "ch_field_diagnosis": "reports/ch_field_diagnosis.json",
    ...
  },
  "verified_events_summary": { "summary": {...}, "events": [...] },
  "include_tech": false,
  "checks_summary": {"reliability": "pass", "privacy": "pass", ...}
}
```

## 独立使用（手动指定各阶段产物）

如果没有 bundle 文件，也可手动指定路径：

1. 确认各 JSON 文件路径
2. 先运行 `--preview` 预览
3. 等待用户确认落盘
4. 运行完整生成（去掉 `--preview`，加上 `--output`）

## 报告结构

生成的完整报告包含（按可用数据自动裁剪）：

1. **文档覆盖率** — 种类 M/N、漏抓清单、已覆盖事件（含验证状态列）
2. **事件验证清单** — 验证成功 / 部分通过 / 未覆盖 三表，全链路口径 rollup
3. **概览** — Android/iOS 事件计数（按业务/技术拆分），匹配/仅单平台事件数。当 `include_tech=false`（默认）时不统计技术埋点
4. **逐事件分析** — 仅列出有差异的事件，包含跨平台参数对比、文档合规、CH 字段差异
5. **仅某平台的事件** — Android 独有 / iOS 独有事件列表
6. **traceId 重复检测（跨端对比）** — 相同 traceId 多份上报（与「同种类重复触发」不同）
7. **数据量级异常检测** — 跨平台数量比对
8. **ClickHouse 数据写入对账** — 按表统计 + **按事件种类分组的字段差异明细**（抓包值 vs CH 值）
9. **上报可靠性** — HTTP 成功率、重试行为、数据丢失风险
10. **上报实时性** — 客户端→服务端延迟统计、超阈值事件
11. **隐私合规检查** — PII 明文传输扫描
12. **埋点时序/漏斗校验** — 漏斗完成率、乱序/缺失步骤检测
13. **文档合规性总结** — 参数合规率（如有文档）
14. **总结** — 关键问题 Top 5 + 修复建议
15. **质量自检** — 自动化检查清单（命名规范、失败态字段、action_name 规范等）

## HTML 仪表盘模式

除 Markdown 报告外，还支持生成**单文件 HTML 仪表盘**（零依赖，浏览器直开）：

```bash
python3 .agent/skills/tracking-report-generator/scripts/generate_html_report.py \
  --bundle captures/<session>/report_bundle.json
```

仪表盘包含：
- **KPI 卡片**：文档覆盖、**验证成功 X/Y**、**抓包事件条数**、CH 入库率、上报成功率、延迟 P95、隐私问题
- **指标口径说明**：KPI 下方可折叠块，解释抓包条数 vs traceId 重复 vs CH 对账
- **事件验证清单**：Tab 切换（全部 / 验证成功 / 部分通过 / 未覆盖），验证成功表含四维状态
- **漏抓事件表**
- **事件平台分布**：环形图（双端/Android独有/iOS独有）
- **延迟分布**：柱状图 + Mean/P95/P99 标注
- **CH 对账详情**：一致率 + 差异字段 Top 10 + **按种类展开的手风琴字段对比表**
- **部分通过 Tab**：问题摘要 + CH 字段差异子表（如有）
- **隐私合规**：CRITICAL/WARNING 分级告警卡片
- **问题清单**：按严重程度排序的修复建议

产物为单个 `.html` 文件，内嵌 Tailwind CSS + Chart.js（CDN），无需安装任何依赖。

### 参数

| 参数 | 说明 |
|------|------|
| `--bundle` | report_bundle.json 路径（必需） |
| `--output` | 输出路径（默认：`reports/<session>_dashboard.html`）|
| `--title` | 仪表盘标题 |

## 注意事项

- `generate_report.py`（Markdown）和 `generate_html_report.py`（HTML 仪表盘）可并行使用
- 所有 diff 分析、CH 查询、文档合规检查均在上游脚本已完成
- 输入文件可以混合 NDJSON 和 JSON 数组格式（自动检测）
- `--compare` 文件来自 `compare_tracking.py` **重定向输出**（脚本默认输出到 stdout，需要用 `>` 保存）
- **不要跳过预览步骤**——预览让用户在报告定稿前有机会调整，避免反复重跑
