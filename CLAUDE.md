# CLAUDE.md

本文件为 Claude Code（claude.ai/code）在此仓库中工作时提供指导。

## 概述

这是一个用于移动端埋点/分析验证的 Claude Code **Skill 项目**。`.claude/skills/` 下包含两个 skill：

- **`mobile-tracking-validator`** — 完整管道：mitmproxy 代理抓包 → 跨平台对比 → ClickHouse 对账 → 报告生成
- **`tracking-report-generator`** — 独立的报告生成器，基于已计算完成的 JSON 产物生成 Markdown 报告

项目根目录还包含抓包数据文件（`.ndjson`、`.json`）和 `mitmproxy-mcp-manual.md`（仅供参考，非活跃代码）。

## 管道架构

```
tracking_capture.py（mitmdump 插件，NDJSON 追加写入）
  → convert_for_compare.py（事件去重 + 分组为 {event_name: params}）
    → compare_tracking.py（跨平台差异对比，stdout → JSON 文件）
      → validate_clickhouse.py（通过 SSH 隧道查询 CH，双表路由）
        → run_all_checks.py（编排器：自动执行可靠性/实时性/隐私/时序检查）
          → generate_report.py（自动探测所有检查结果，输出 Markdown）
```

## 核心脚本

全部位于 `.claude/skills/mobile-tracking-validator/scripts/`：

| 脚本 | 职责 | 输入 | 输出 |
|------|------|------|------|
| `tracking_capture.py` | mitmproxy 插件 — 过滤埋点请求、自动标记平台/埋点类型、追加 NDJSON | HTTP 流量 | NDJSON 行 |
| `preflight_check.py` | 环境就绪检查（7 项：mitmdump、python、局域网 IP、SSH 密钥、CH 环境变量、sshtunnel、手机） | — | 文本 或 `--json` |
| `convert_for_compare.py` | 将抓包数据转为 `{event_name: {params, url}}` 格式；自动添加 `[business]`/`[tech]` 前缀 | NDJSON 或 JSON 数组 | JSON 对象（stdout） |
| `compare_tracking.py` | 跨平台参数对比；跳过 `NATURAL_DIFF_PARAMS`；含重复检测和量级异常检测 | 两个 `{event_name: params}` JSON 文件 + 可选文档 | JSON 差异报告（stdout） |
| `validate_clickhouse.py` | 按 traceId 批量查询 CH，逐字段对比；双表路由（reportV2→业务表, reportTech→技术表） | 抓包 JSON + CH 凭证环境变量 | `validation_report.json` |
| `run_all_checks.py` | **编排器** — 自动执行所有增强检查，输出 JSON 结果 + manifest | NDJSON 或 session 目录 | `reports/*_report.json` + `checks_manifest.json` |
| `check_reliability.py` | 上报可靠性：HTTP 状态码分布、重试行为、数据丢失风险 | NDJSON | JSON |
| `check_timeliness.py` | 实时性检测：clientTs→capture 延迟、Mean/P95/P99 | NDJSON | JSON |
| `check_privacy.py` | 隐私合规：手机号/身份证/邮箱/GPS/IP/银行卡明文扫描 | NDJSON | JSON |
| `check_event_sequence.py` | 漏斗时序校验：事件顺序、完成率、断裂点 | NDJSON + 配置 | JSON |
| `suggest_funnels.py` | 自动推断漏斗配置 — 基于抓包数据中的事件序列推荐 funnel_config.json | NDJSON | `funnel_config.json` |
| `split_capture.py` | 按平台拆分抓包数据（替代内联 Python）| NDJSON/JSON | 各平台 JSON 文件 |
| `run_pipeline.py` | **端到端编排器** — 抓包后一键完成拆分→对比→CH→检查→报告 | NDJSON + 选项 | 完整报告 |
| `generate_report.py` | 数据聚合器 — 自动探测上游 JSON（含增强检查），输出 Markdown。支持单端/双端/纯检查模式 | JSON 文件 | Markdown 报告 |
| `ndjson_to_array.py` | NDJSON → JSON 数组转换（向后兼容） | NDJSON | JSON 数组（stdout） |

## 启动抓包代理

```bash
mitmdump -p 8080 --set listen_host=0.0.0.0 \
  -s .claude/skills/mobile-tracking-validator/scripts/tracking_capture.py \
  --set tracking_domain=appzb.test.4dim.ai,appbak.test.4dim.ai \
  --set tracking_output=capture.ndjson
```

可选过滤参数：`--set tracking_platform=android`、`--set tracking_report_type=business`

## ClickHouse 凭证

绝不硬编码。通过环境变量传入：

```bash
export CH_USER=... CH_PASS=...
export CH_TABLE_BUSINESS=kiti.zb_app_event_report_new
export CH_TABLE_TECH=kiti.zb_app_tech_event_report   # 可选
export SSH_HOST=... SSH_USER=... SSH_REMOTE=...
```

两种隧道模式：自动（需 `pip install sshtunnel`）或手动（先 `ssh -L 8123:... -N user@host`，再加 `--no-ssh-tunnel`）。

## NDJSON 格式

`tracking_capture.py` 以 NDJSON 格式写入（每行一个 JSON 对象，O(1) 追加）。每行包含：`url`、`method`、`request_headers`、`request_body`、`status_code`、`timestamp`、`_platform`（android/ios）、`_report_type`（business/tech）。所有下游脚本均自动兼容 NDJSON 和 JSON 数组两种格式。

## 平台与埋点类型自动识别

- **平台**：请求头 `platform: 1` = Android，`platform: 2` = iOS → `_platform` 字段
- **埋点类型**：URL 路径中 `reportV2` = 业务埋点（business），`reportTech` = 技术埋点（tech） → `_report_type` 字段
- 两者均可作为抓包插件的可选过滤器

## 天然差异过滤

存在两处独立的跳过列表（需保持概念同步）：

- `compare_tracking.py`：`NATURAL_DIFF_PARAMS` — 跨平台对比时跳过的参数（platform、model、deviceId、sessionId、traceId、signature、UA、uid、ts 等）
- `validate_clickhouse.py`：`NATURAL_DIFF_FIELDS` 和 `SERVER_ONLY_FIELDS` — CH 对账时跳过的字段

## 项目设置

`.claude/settings.local.json` 包含项目级别的 Bash 权限授权（mitmdump、python3、ssh、curl 等）。
