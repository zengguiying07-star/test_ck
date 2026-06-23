---
name: tracking-validator
description: >
  对已抓取的埋点 NDJSON 数据执行完整验证管道：平台拆分、格式转换、跨平台对比、
  ClickHouse 数据对账、增强检查（可靠性/实时性/隐私/漏斗），输出 report_bundle.json。
  当用户提到"验证埋点"、"对比分析"、"CH 对账"、"数据对账"、
  "跑验证"、"run pipeline"、"跨平台对比"、"clickhouse 验证"时使用此 skill。
  Use this skill for tracking data validation, cross-platform comparison,
  and ClickHouse reconciliation.
---

# 埋点验证 Skill

对已抓取的 NDJSON 数据执行完整验证管道，输出结构化 JSON 结果和 `report_bundle.json`。

## 核心流程

```
NDJSON 输入 → 拆分/转换 → 跨平台对比 → CH 对账 → 增强检查 → 产物输出
```

输入为 NDJSON 文件（来自 `tracking-capture` 或其他来源），输出为 `report_bundle.json` 供 `tracking-report-generator` 消费。

---

## 快速模式：端到端验证

使用 `run_pipeline.py` 一键完成全部验证阶段：

```bash
python3 .agent/skills/tracking-validator/scripts/run_pipeline.py \
  --input captures/<session>/raw/tracking_output.ndjson \
  --platform ios
```

参数说明：

| 参数 | 说明 |
|------|------|
| `--input <path>` | NDJSON 或 JSON 文件路径 |
| `--platform ios\|android\|both` | 验证的目标平台（单端或双端） |
| `--title <标题>` | 验证标题（写入 bundle） |
| `--skip-ch` | (已废弃) 跳过 ClickHouse 对账，使用时会打印警告 |
| `--skip-compare` | 跳过跨平台对比（单端时自动跳过） |
| `--wait-before-query <sec>` | CH 查询前等待秒数 |
| `--retry-not-found <N>` | 未匹配事件重试轮数 |
| `--doc <path>` | 埋点文档路径（用于合规性检查） |
| `--include-tech` | 包含技术埋点（默认跳过）。当 `capture_spec.json` 含 tech SPM 时自动开启 |
| `--skip <checks>` | 跳过的增强检查，逗号分隔 |

> **默认行为**：技术埋点（`_report_type=tech`）默认不参与 CH 对账和增强检查。
> 当 `capture_spec.json` 中 `include_tech=true` 或用户传入 `--include-tech` 时，技术埋点纳入验证。
> `report_bundle.json` 中会记录 `include_tech` 字段供报告阶段使用。

---

## 阶段三：对比分析

### 3.1 格式转换

将平台数据转为 `{event_name: {params, url}}` 映射格式：

```bash
python3 .agent/skills/tracking-validator/scripts/convert_for_compare.py \
  android_tracking.json > android_events.json

python3 .agent/skills/tracking-validator/scripts/convert_for_compare.py \
  ios_tracking.json > ios_events.json
```

事件名按优先级取：`spm` → `action_name` → URL 路径末段。自动添加 `[business]` / `[tech]` 前缀区分埋点类型。

### 3.2 自动对比

```bash
python3 .agent/skills/tracking-validator/scripts/compare_tracking.py \
  android_events.json ios_events.json [doc.json] > compare_output.json
```

输出 JSON diff，**务必重定向到文件**。

### 3.3 手动深挖（按需）

对自动对比标记为有差异的事件，逐参数分析根因：

| 维度 | 检查内容 |
|------|----------|
| **参数存在性** | 两端是否都有 |
| **参数名** | 相同含义是否用了不同 key |
| **参数值格式** | 类型一致性 |
| **必填参数** | 文档标注的必填两端是否都上报 |
| **参数值内容** | 同场景下值是否合理一致 |

### 3.4 文档合规性检查

如果用户提供了埋点文档：
1. **事件存在性**：文档中列出的事件两平台是否都有上报
2. **参数完整性**：文档中定义的参数实际请求是否包含
3. **参数类型**：类型是否与文档一致
4. **多余参数**：是否有文档未定义的参数

---

## 阶段四：ClickHouse 数据对账（必选）

> **CH 对账为必选项**，pipeline 启动时自动检查凭证，缺失时交互式补全或中止。

### 4.1 凭证配置

Pipeline 启动时会自动检查 `config/.env`：

1. **文件不存在** → 自动从 `config/.env.example` 创建，提示编辑后重新运行
2. **CH_PASS 或 SSH_KEY 为空/占位符** → 交互式提示用户当场输入，输入后自动写回文件
3. **非交互终端（CI/CD）缺失凭证** → 直接报错退出

配置文件格式（`config/.env`）：

```bash
TRACKING_DOMAIN=appzb.test.4dim.ai,appbak.test.4dim.ai
CH_USER=ck_user_test
CH_PASS=your-password-here
CH_TABLE_BUSINESS=kiti.zb_app_event_report_new
CH_TABLE_TECH=kiti.zb_app_tech_event_report
CH_HTTP_PORT=8123
SSH_HOST=18.185.9.137
SSH_USER=ec2-user
SSH_REMOTE=172.29.14.23:8123
SSH_KEY=                          # 必填，SSH 私钥路径
SSH_PORT=22
```

所有入口脚本通过 `lib/env_config.py` 统一加载 `config/.env`，无需每次手动 `export`。根目录 `.env` 已废弃，若仍存在会打印迁移警告。

> **安全提示**：`config/.env` 已加入 `.gitignore`。
> **注意**：`--skip-ch` 参数已废弃，使用时会打印警告。

### 4.2 运行验证

SSH 隧道由 `run_pipeline.py` 自动管理（基于系统 OpenSSH，跨平台兼容）：

```bash
python3 .agent/skills/tracking-validator/scripts/run_pipeline.py \
  --input captures/<session>/raw/tracking_output.ndjson --platform both
```

如需单独运行 CH 对账（需先确保隧道已建立）：

```bash
ssh -f -N -L 8123:172.29.14.23:8123 ec2-user@18.185.9.137

python3 .agent/skills/tracking-validator/scripts/validate_clickhouse.py \
  --input capture.ndjson --no-ssh-tunnel
```

### 4.3 匹配与对比逻辑

1. **批量精确匹配**：`traceId IN (...)`，每批 100 个
2. **回退匹配**：`(uid, action_name, clientTs ± 10s)` 时间窗口
3. **字段对比**：逐字段展开，标记 `mismatch` / `missing_in_ch` / `missing_in_capture`

### 4.4 高级参数

```bash
python3 validate_clickhouse.py --input capture.ndjson \
  --wait-before-query 30 \
  --retry-not-found 3 \
  --exclude-events kiti.app.tech.http
```

| 参数 | 说明 |
|------|------|
| `--wait-before-query <sec>` | 查询前等待，解决写入延迟 |
| `--retry-not-found <N>` | 未匹配事件重试，间隔递增 5s |
| `--exclude-events <pattern>` | 排除不入库的事件 |

### 4.5 常见问题

| 现象 | 可能原因 | 解决方案 |
|------|----------|----------|
| 全部 `not_found_in_ch` | 写入延迟或表名不对 | 加 `--wait-before-query 60` |
| 技术事件 `not_found` | 未配 `CH_TABLE_TECH` | 设置 `CH_TABLE_TECH` 或 `--exclude-events` |
| 某字段 `missing_in_ch` | ETL 丢弃、字段映射或 extra 嵌套路径不一致 | 查看 `reports/ch_field_diagnosis.json` 自动诊断；确认后可用 `--ignore-fields` 排除 |

### 4.6 CH 字段落库诊断（自动）

`run_pipeline.py` 在 CH 对账完成后自动执行字段落库诊断，无需额外命令。

**产物**：

| 文件 | 说明 |
|------|------|
| `reports/ch_field_diagnosis.json` | 按字段聚合的 `missing_in_ch` 诊断专报 |
| `reports/ch_diff_by_kind.json` | 差异汇总（含 `hint` / `suggested_action`） |
| `report_bundle.json` → `ch_field_diagnosis` | 报告生成器消费入口 |

**诊断逻辑**（`lib/ch_field_diagnosis.py`）：

1. 查询 CK 表结构（`system.columns`），判断字段应为**独立列**还是 **extra**
2. 读取对账时附带的 `ch_probe`（extra 顶层键、嵌套路径、非空列）
3. 输出 `hint` + `suggested_action`（如 `check_etl_extra_drop`、`fix_nested_path_or_flatten`、`check_field_alias`）

**`suggested_action` 跟进清单**：

| action | 含义 | 人工动作 |
|--------|------|----------|
| `check_etl_column_mapping` | 表有列但未写入 | 查 ETL 列映射与入库任务 |
| `check_etl_extra_drop` | extra 系统性缺失 | 查 ETL 是否过滤该业务字段 |
| `fix_nested_path_or_flatten` | extra 嵌套路径不一致 | 对齐抓包展平规则或 ETL 路径 |
| `check_field_alias` | 字段别名不一致 | 核对 camelCase/snake_case 映射 |
| `check_etl_filter_rules` | 部分行缺失 | 查条件写入/过滤规则 |
| `add_to_ignore_fields` | 预期差异 | 加入 `--ignore-fields` |

详细手册见 [`references/ch-field-diagnosis.md`](references/ch-field-diagnosis.md)。

---

## 阶段 4.5：增强验证检查

在 CH 对账完成后自动执行所有增强检查：

```bash
python3 .agent/skills/tracking-validator/scripts/run_all_checks.py \
  captures/<session>/raw/tracking_output.ndjson \
  [--funnel-config funnel_config.json]
```

或传入 session 目录：

```bash
python3 .agent/skills/tracking-validator/scripts/run_all_checks.py captures/<session>/
```

### 检查项

| 检查 | 脚本 | 输出 | 说明 |
|------|------|------|------|
| 上报可靠性 | `check_reliability.py` | `reliability_report.json` | HTTP 状态码、重试、丢失风险 |
| 上报实时性 | `check_timeliness.py` | `timeliness_report.json` | 延迟 Mean/P95/P99 |
| 隐私合规 | `check_privacy.py` | `privacy_report.json` | PII 明文扫描 |
| 漏斗时序 | `check_event_sequence.py` | `sequence_report.json` | 事件时序、漏斗完成率 |
| 触发覆盖率 | `check_coverage.py` | `coverage_report.json` | 漏报/误报检测（需 capture_spec.json） |
| 上报频率 | `check_frequency.py` | `frequency_report.json` | 重复上报、防抖、频率异常 |
| 数据完整性 | `check_data_integrity.py` | `integrity_report.json` | 字段非空、值域、格式、类型一致性 |

- 可靠性、实时性、隐私、频率、数据完整性**无需配置**，自动执行
- 触发覆盖率：需要 `capture_spec.json` 存在（由 tracking-capture 阶段生成），否则自动跳过
- 漏斗时序：无配置时自动调用 `suggest_funnels.py` 推断
- 可通过 `--skip reliability,privacy,coverage` 跳过特定检查

### 漏斗配置

**自动推断**：

```bash
python3 .agent/skills/tracking-validator/scripts/suggest_funnels.py \
  <capture.ndjson> [--output funnel_config.json]
```

**手动编写** `funnel_config.json`：

```json
{
  "funnels": [
    {"name": "购买漏斗", "steps": ["goods_show", "click_buy", "pay_success"]},
    {"name": "直播间", "steps": ["room_cover_show", "room_enter", "room_leave"]}
  ]
}
```

### 触发覆盖率检查

基于 `capture_spec.json` 对比实际抓包，检测漏报和误报：

```bash
python3 .agent/skills/tracking-validator/scripts/check_coverage.py \
  <capture.ndjson> --spec capture_spec.json [--output report.json] [--threshold 0.8]
```

检测内容：
- **漏报**：spec 中定义的事件未在抓包数据中出现
- **误报/多余**：抓包中出现但 spec 未定义的事件
- **覆盖率**：已覆盖事件数 / spec 总事件数

判定规则：覆盖率 >= 80% 且无 CRITICAL 漏报 → pass

### 上报频率检查

检测重复上报、防抖失败、频率异常：

```bash
python3 .agent/skills/tracking-validator/scripts/check_frequency.py \
  <capture.ndjson> [--rules frequency_rules.json] [--output report.json]
```

检测内容：
- **重复上报**：同一 traceId 多次成功上报（非重试）
- **防抖违规**：click/tap 类事件在短时间窗口（默认 300ms）内重复触发
- **频率异常**：单事件每秒触发率超过阈值（默认 10/s）
- **单次约束**：app_launch 等事件每 session 应只触发 1 次

可选 `frequency_rules.json` 自定义规则：
```json
{
  "rules": [
    {"event": "app_launch", "max_per_session": 1},
    {"event": "*_click", "debounce_ms": 300},
    {"event": "*_show", "max_per_second": 10}
  ]
}
```

### 数据完整性检查

字段级深度校验，覆盖异常和边界场景：

```bash
python3 .agent/skills/tracking-validator/scripts/check_data_integrity.py \
  <capture.ndjson> [--spec capture_spec.json] [--output report.json]
```

检测内容：

| 规则类别 | 检查项 |
|----------|--------|
| 必填非空 | traceId, action_name 不能为 null/空串 |
| 推荐字段 | spm, clientTs, uid 缺失时告警 |
| 时间范围 | clientTs 与抓包时间偏差不超 24h |
| 数值范围 | duration >= 0, page_index >= 0 |
| 枚举合法 | platform 值域合法 |
| 格式规范 | traceId 长度 8-128, 不含空格 |
| 编码完整 | 无 UTF-8 替换字符, 字符串不超 2000 字符 |
| 类型一致 | 同字段跨请求类型应一致 |

---

## 产物输出规范

### 目录结构

```
captures/<session>/
├── raw/
│   ├── tracking_output.ndjson
│   ├── tracking_android.json
│   └── tracking_ios.json
├── events/
│   ├── android_events.json
│   └── ios_events.json
├── reports/
│   ├── compare_output.json
│   ├── validation_report.json
│   ├── reliability_report.json
│   ├── timeliness_report.json
│   ├── privacy_report.json
│   ├── sequence_report.json
│   ├── coverage_report.json
│   ├── frequency_report.json
│   ├── integrity_report.json
│   └── checks_summary.json
├── report_bundle.json
├── capture_spec.json
└── funnel_config.json
```

### report_bundle.json 结构

```json
{
  "version": "1.0",
  "session": "2026-06-04_login-test",
  "created_at": "2026-06-04T13:30:00",
  "platform": "ios",
  "title": "登录注册模块埋点验证",
  "artifacts": {
    "android_capture": "raw/tracking_android.json",
    "ios_capture": "raw/tracking_ios.json",
    "compare": "reports/compare_output.json",
    "ch_report": "reports/validation_report.json",
    "reliability": "reports/reliability_report.json",
    "timeliness": "reports/timeliness_report.json",
    "privacy": "reports/privacy_report.json",
    "sequence": "reports/sequence_report.json",
    "coverage": "reports/coverage_report.json",
    "frequency": "reports/frequency_report.json",
    "integrity": "reports/integrity_report.json",
    "doc": null,
    "capture_spec": "capture_spec.json"
  },
  "checks_summary": {
    "reliability": "pass",
    "timeliness": "pass",
    "privacy": "pass",
    "sequence": "skip",
    "coverage": "fail",
    "frequency": "warn",
    "integrity": "pass"
  },
  "pipeline_info": {
    "skip_ch": false,
    "skip_compare": true,
    "ch_wait": 30
  }
}
```

路径均为相对于 `report_bundle.json` 所在目录的相对路径。

---

## 注意事项

- **自然差异不是 bug**：timestamp、device_id、session_id 等因设备和时间不同是正常的
- **参数缺失可能是功能差异**：先确认两平台是否都有该功能
- **嵌套 JSON 需展开对比**：递归展开嵌套对象
- **数组参数的顺序**：关注元素内容而非顺序
