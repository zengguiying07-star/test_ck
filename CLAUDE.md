# CLAUDE.md

本文件为 AI Agent 在此仓库中工作时提供指导。

## 概述

移动端埋点全链路验证工具，三阶段 Skill 架构：

1. **`tracking-capture`** — 文档解析 + mitmproxy 抓包 + 文档范围过滤 + 实时覆盖率追踪
2. **`tracking-validator`** — spec 二次过滤 + 文档覆盖率统计 + 跨平台对比 + ClickHouse 对账 + 增强检查
3. **`tracking-report-generator`** — 消费 JSON 产物，输出 Markdown 报告 + HTML 仪表盘

数据流：`埋点文档 + 手机流量 → NDJSON → report_bundle.json → Markdown / HTML`

## 管道架构

```
tracking-capture:
  analyze_doc.py（文档解析 → capture_spec.json）
  tracking_capture.py（mitmdump 插件，NDJSON 追加 + spec 覆盖率追踪）
      ↓ captures/<session>/raw/tracking_output.ndjson

tracking-validator:
  run_pipeline.py（端到端编排器，SSH 隧道自动管理）
    → spec 二次过滤（默认按 capture_spec.json，--no-spec-filter 跳过）
    → doc_coverage_summary.json（M/N 种类 + 抓包事件条数）
    → split_capture.py（按平台拆分）
    → convert_for_compare.py（按 spm/action_name 去重 + 分组）
    → compare_tracking.py（跨平台差异对比）
    → validate_clickhouse.py（CH 逐字段对账，必须执行）
    → run_all_checks.py（可靠性 / 实时性 / 隐私 / 漏斗 / 覆盖率 / 频率 / 完整性）
      ↓ captures/<session>/report_bundle.json

tracking-report-generator:
  generate_report.py（消费 bundle，输出 Markdown）
  generate_html_report.py（消费 bundle，输出 HTML 仪表盘）
      ↓ captures/<session>/reports/
```

## 核心脚本

### tracking-capture（`.agent/skills/tracking-capture/scripts/`）

| 脚本 | 职责 |
|------|------|
| `tracking_capture.py` | mitmdump 插件 — 过滤埋点请求、平台识别、NDJSON 追加、spec 覆盖率追踪；加载 `tracking_spec` 后自动开启 `tracking_spec_filter`（文档范围落盘 + 批量内事件级裁剪） |
| `analyze_doc.py` | 文档解析器 — 支持 MD/Excel/JSON，输出 `capture_spec.json` + 操作指引 |
| `preflight_check.py` | 环境就绪检查（7 项） |

### tracking-validator（`.agent/skills/tracking-validator/scripts/`）

| 脚本 | 职责 |
|------|------|
| `run_pipeline.py` | 端到端编排器 — spec 过滤→覆盖率统计→拆分→对比→CH→检查→bundle，SSH 隧道自动管理 |
| `lib/env_config.py` | 统一加载 `config/.env`、legacy 迁移、凭证补全 |
| `lib/capture_io.py` | 共享 I/O — `event_key`、`count_captured_by_spec`、`filter_capture_entries_by_spec` |
| `split_capture.py` | 按平台拆分抓包数据 |
| `convert_for_compare.py` | 转为 `{event_name: {params}}` 格式，去重键为 spm/action_name |
| `compare_tracking.py` | 跨平台参数对比，含重复/量级异常检测 |
| `validate_clickhouse.py` | 按 traceId 批量查询 CH，逐字段对比，双表路由 |
| `run_all_checks.py` | 检查编排器 — 执行全部增强检查 |
| `check_reliability.py` | HTTP 状态码 + 重试 + 丢失率 |
| `check_timeliness.py` | clientTs→capture 延迟分布 |
| `check_privacy.py` | 敏感信息明文扫描 |
| `check_event_sequence.py` | 漏斗时序校验 |
| `check_coverage.py` | 文档覆盖率（spm+action 复合键，漏报/误报） |
| `check_frequency.py` | 重复上报、防抖违规 |
| `check_data_integrity.py` | 字段非空、值域、格式 |
| `suggest_funnels.py` | 自动推断漏斗配置 |

### tracking-report-generator（`.agent/skills/tracking-report-generator/scripts/`）

| 脚本 | 职责 |
|------|------|
| `generate_report.py` | 聚合 bundle + 各阶段 JSON，输出 Markdown 报告（含 `## 文档覆盖率` 章节） |
| `generate_html_report.py` | 消费 bundle，输出 HTML 仪表盘（KPI：M/N 种类 + 抓包事件条数） |

## 关键配置

### 环境变量

唯一配置文件：`config/.env`（模板：`config/.env.example`）。由 [`lib/env_config.py`](.agent/skills/tracking-validator/scripts/lib/env_config.py) 统一加载（绝不硬编码）：

```bash
TRACKING_DOMAIN=...
CH_USER=...
CH_PASS=...
CH_TABLE_BUSINESS=kiti.zb_app_event_report_new
CH_TABLE_TECH=kiti.zb_app_tech_event_report
CH_HTTP_PORT=8123
SSH_HOST=...
SSH_USER=...
SSH_REMOTE=clickhouse_ip:8123
SSH_KEY=/path/to/key.pem
SSH_PORT=22
```

- Shell `export` 优先于文件值
- `config/.env` 不存在时，`run_pipeline` 从 example 自动创建并提示编辑
- 废弃的根目录 `.env` 若仍存在，加载时会打印迁移/冲突警告

SSH 隧道由 `run_pipeline.py` 自动管理（检测端口 → 按需建立 → 基于系统 OpenSSH）。

### 启动抓包

```bash
mitmdump -p 8080 --set listen_host=0.0.0.0 \
  -s .agent/skills/tracking-capture/scripts/tracking_capture.py \
  --set tracking_session=<session> \
  --set tracking_spec=captures/<session>/capture_spec.json \
  --set tracking_output=tracking_output.ndjson
```

加载 `tracking_spec` 后自动 `tracking_spec_filter=true`。可选：
- `--set tracking_spec_filter=false` — 全量落盘，仅做覆盖率 UI
- `--set tracking_spec_filter_strict=true` — 精确匹配 spm+action（默认 SPM 级）

### 文档覆盖率口径

- **种类覆盖 M/N**：按 `spm/action_name` 复合键统计 spec 内已抓到的独立事件种类
- **抓包事件条数 X**：mitmproxy 代理流量内事件总条数（不去重）
- **同种类重复触发**：同一 spm+action 超出首次的条数合计（非 traceId 重复）
- **CH 对账**：按 traceId 逐条比对，与种类统计独立

### 天然差异过滤

两处独立的跳过列表：

- `compare_tracking.py`：`NATURAL_DIFF_PARAMS` — 跨平台对比时跳过（platform、model、deviceId 等）
- `validate_clickhouse.py`：`NATURAL_DIFF_FIELDS` + `SERVER_ONLY_FIELDS` — CH 对账时跳过

## 平台识别规则

- **平台**：请求头 `platform: 1` = Android，`platform: 2` = iOS
- **埋点类型**：URL 路径 `reportV2` = 业务埋点，`reportTech` = 技术埋点

## Session 产物

```
captures/<session>/
├── capture_spec.json
├── capture_coverage.json
├── raw/tracking_output.ndjson
├── raw/tracking_output_spec_scoped.ndjson   # pipeline spec 过滤后
├── report_bundle.json
└── reports/
    ├── doc_coverage_summary.json
    ├── tracking_report.md
    └── <session>_dashboard.html
```

## 项目设置

`.agent/settings.local.json` 包含项目级别的 Bash 权限授权（mitmdump、python3、ssh、curl 等）。
