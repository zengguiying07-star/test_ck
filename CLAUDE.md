# CLAUDE.md

本文件为 AI Agent 在此仓库中工作时提供指导。

## 概述

移动端埋点全链路验证工具，三阶段 Skill 架构：

1. **`tracking-capture`** — 文档解析 + mitmproxy 抓包 + 实时覆盖率追踪
2. **`tracking-validator`** — 跨平台对比 + ClickHouse 对账 + 增强检查（可靠性/实时性/隐私/漏斗/覆盖率/频率/完整性）
3. **`tracking-report-generator`** — 消费 JSON 产物，输出 Markdown 报告

数据流：`埋点文档 + 手机流量 → NDJSON → report_bundle.json → Markdown`

## 管道架构

```
tracking-capture:
  analyze_doc.py（文档解析 → capture_spec.json）
  tracking_capture.py（mitmdump 插件，NDJSON 追加 + spec 覆盖率追踪）
      ↓ captures/<session>/raw/tracking_output.ndjson

tracking-validator:
  run_pipeline.py（端到端编排器，SSH 隧道自动管理）
    → split_capture.py（按平台拆分）
    → convert_for_compare.py（事件去重 + 分组）
    → compare_tracking.py（跨平台差异对比）
    → validate_clickhouse.py（CH 逐字段对账，必须执行）
    → run_all_checks.py（可靠性 / 实时性 / 隐私 / 漏斗 / 覆盖率 / 频率 / 完整性）
      ↓ captures/<session>/report_bundle.json

tracking-report-generator:
  generate_report.py（消费 bundle，输出 Markdown）
      ↓ captures/<session>/reports/tracking_report.md
```

## 核心脚本

### tracking-capture（`.agent/skills/tracking-capture/scripts/`）

| 脚本 | 职责 |
|------|------|
| `tracking_capture.py` | mitmdump 插件 — 过滤埋点请求、平台识别、NDJSON 追加、spec 覆盖率追踪 |
| `analyze_doc.py` | 文档解析器 — 支持 MD/Excel/JSON，输出 `capture_spec.json` + 操作指引 |
| `preflight_check.py` | 环境就绪检查（7 项） |

### tracking-validator（`.agent/skills/tracking-validator/scripts/`）

| 脚本 | 职责 |
|------|------|
| `run_pipeline.py` | 端到端编排器 — 拆分→对比→CH→检查→bundle，SSH 隧道自动管理 |
| `split_capture.py` | 按平台拆分抓包数据 |
| `convert_for_compare.py` | 转为 `{event_name: {params}}` 格式 |
| `compare_tracking.py` | 跨平台参数对比，含重复/量级异常检测 |
| `validate_clickhouse.py` | 按 traceId 批量查询 CH，逐字段对比，双表路由 |
| `run_all_checks.py` | 检查编排器 — 执行全部增强检查 |
| `check_reliability.py` | HTTP 状态码 + 重试 + 丢失率 |
| `check_timeliness.py` | clientTs→capture 延迟分布 |
| `check_privacy.py` | 敏感信息明文扫描 |
| `check_event_sequence.py` | 漏斗时序校验 |
| `check_coverage.py` | spec-driven 漏报/误报检测 |
| `check_frequency.py` | 重复上报 + 防抖 + 频率异常 |
| `check_data_integrity.py` | 字段非空/值域/格式/类型一致性 |
| `suggest_funnels.py` | 自动推断漏斗配置 |

### tracking-report-generator（`.agent/skills/tracking-report-generator/scripts/`）

| 脚本 | 职责 |
|------|------|
| `generate_report.py` | 聚合 bundle + 各阶段 JSON，输出 Markdown 报告 |

## 关键配置

### ClickHouse 凭证

通过项目根目录 `.env` 或 `config/.env` 加载（绝不硬编码）：

```bash
CH_USER=...
CH_PASS=...
CH_TABLE_BUSINESS=kiti.zb_app_event_report_new
CH_TABLE_TECH=kiti.zb_app_tech_event_report
SSH_HOST=...
SSH_USER=...
SSH_REMOTE=clickhouse_ip:8123
```

SSH 隧道由 `run_pipeline.py` 自动管理（检测端口 → 按需建立 → 基于系统 OpenSSH）。

### 启动抓包

```bash
mitmdump -p 8080 --set listen_host=0.0.0.0 \
  -s .agent/skills/tracking-capture/scripts/tracking_capture.py \
  --set tracking_domain=<目标域名> \
  --set tracking_output=tracking_output.ndjson \
  --set tracking_spec=captures/<session>/capture_spec.json
```

### 天然差异过滤

两处独立的跳过列表：

- `compare_tracking.py`：`NATURAL_DIFF_PARAMS` — 跨平台对比时跳过（platform、model、deviceId 等）
- `validate_clickhouse.py`：`NATURAL_DIFF_FIELDS` + `SERVER_ONLY_FIELDS` — CH 对账时跳过

## 平台识别规则

- **平台**：请求头 `platform: 1` = Android，`platform: 2` = iOS
- **埋点类型**：URL 路径 `reportV2` = 业务埋点，`reportTech` = 技术埋点

## 项目设置

`.agent/settings.local.json` 包含项目级别的 Bash 权限授权（mitmdump、python3、ssh、curl 等）。
