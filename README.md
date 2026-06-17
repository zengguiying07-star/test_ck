# Mobile Tracking Validator

移动端埋点全链路验证工具 — 从抓包到对账到报告，一站式自动化。

## 它解决什么问题

移动 App 的埋点验证通常需要：手动抓包 → 肉眼比对文档 → 手动查数据库 → 手写报告。
本工具将整个流程自动化为三步：**抓包 → 验证 → 报告**。

## 核心能力

| 阶段 | 能力 | 产物 |
|------|------|------|
| 抓包 | mitmproxy 插件 + 文档驱动过滤 + 平台识别 + 实时覆盖率 | `tracking_output.ndjson`、`capture_spec.json` |
| 验证 | spec 二次过滤 · 文档覆盖率统计 · 跨平台对比 · ClickHouse 对账 · 可靠性 · 实时性 · 隐私 · 漏斗 · 频率 · 完整性 | `report_bundle.json`、`doc_coverage_summary.json` |
| 报告 | 聚合所有检查结果，输出 Markdown + HTML 仪表盘 | `tracking_report.md`、`*_dashboard.html` |

## 工作流

```
                    ┌─────────────────────────────────────────────┐
                    │           tracking-capture                   │
                    │                                             │
  埋点文档 ──→ analyze_doc.py ──→ capture_spec.json              │
                    │                    ↓                        │
  手机流量 ──→ tracking_capture.py ──→ tracking_output.ndjson    │
                    │   (加载 spec 后自动按文档过滤 + 批量内裁剪)   │
                    │                    ↓ (实时覆盖率反馈)        │
                    └─────────────────────────────────────────────┘
                                         ↓
                    ┌─────────────────────────────────────────────┐
                    │           tracking-validator                 │
                    │                                             │
                    │  run_pipeline.py (自动编排)                  │
                    │    ├── spec 二次过滤 (可选)                   │
                    │    ├── 文档覆盖率统计 (M/N + 原始上报次数)     │
                    │    ├── 按平台拆分 + 跨平台参数对比             │
                    │    ├── ClickHouse 逐字段对账                  │
                    │    └── 增强检查 (可靠性/实时性/隐私/漏斗等)    │
                    │              ↓                              │
                    │  report_bundle.json + doc_coverage_summary  │
                    └─────────────────────────────────────────────┘
                                         ↓
                    ┌─────────────────────────────────────────────┐
                    │       tracking-report-generator              │
                    │                                             │
                    │  generate_report.py ──→ tracking_report.md  │
                    │  generate_html_report.py ──→ dashboard.html │
                    └─────────────────────────────────────────────┘
```

## 快速开始

### 环境依赖

- Python 3.9+
- mitmproxy (`pip install mitmproxy`)

### 1. 配置环境变量

```bash
# 唯一配置文件：config/.env（首次可从模板复制，或 run_pipeline 自动创建）
cp config/.env.example config/.env
```

```bash
# config/.env（抓包 + ClickHouse + SSH 隧道统一在此）
TRACKING_DOMAIN=appzb.test.4dim.ai
CH_USER=your_user
CH_PASS=your_password
CH_TABLE_BUSINESS=kiti.zb_app_event_report_new
CH_TABLE_TECH=kiti.zb_app_tech_event_report
CH_HTTP_PORT=8123
SSH_HOST=jump_server_ip
SSH_USER=ec2-user
SSH_REMOTE=clickhouse_ip:8123
SSH_KEY=/path/to/your.pem
SSH_PORT=22
```

所有脚本通过 `lib/env_config.py` 统一加载 `config/.env`；Shell 中 `export` 的变量可覆盖文件值。若存在废弃的根目录 `.env`，首次加载时会提示迁移。

SSH 隧道由 pipeline 自动管理（基于系统 OpenSSH，跨平台兼容 macOS/Linux/Windows）。

### 2. 解析文档 + 启动抓包

```bash
# 解析埋点文档 → capture_spec.json + 操作指引
python3 .agent/skills/tracking-capture/scripts/analyze_doc.py \
  --doc <埋点文档.md> --module "<模块名>" \
  --output captures/<session>/capture_spec.json --guide

# 启动抓包（加载 tracking_spec 后自动开启文档范围过滤）
mitmdump -p 8080 --set listen_host=0.0.0.0 \
  -s .agent/skills/tracking-capture/scripts/tracking_capture.py \
  --set tracking_session=<session> \
  --set tracking_spec=captures/<session>/capture_spec.json \
  --set tracking_output=tracking_output.ndjson
```

手机配置 Wi-Fi 代理 → 局域网 IP:8080，安装 CA 证书（http://mitm.it）。

> 加载 `tracking_spec` 后自动开启 `tracking_spec_filter`：只落盘 spec 内事件，批量上报请求内会做事件级裁剪。需要全量落盘时加 `--set tracking_spec_filter=false`。

### 3. 执行验证

```bash
python3 .agent/skills/tracking-validator/scripts/run_pipeline.py \
  --input captures/<session>/raw/tracking_output.ndjson \
  --platform both
```

Pipeline 自动完成：spec 过滤 → 文档覆盖率统计 → 拆分 → 对比 → SSH 隧道 → ClickHouse 对账 → 增强检查 → 输出 bundle。

### 4. 生成报告

```bash
# Markdown 报告（推荐入口：--bundle）
python3 .agent/skills/tracking-report-generator/scripts/generate_report.py \
  --bundle captures/<session>/report_bundle.json

# HTML 仪表盘
python3 .agent/skills/tracking-report-generator/scripts/generate_html_report.py \
  --bundle captures/<session>/report_bundle.json
```

报告首屏展示 **文档覆盖 M/N**（spm+action 种类数）与 **原始上报 X 次**（含重复，不去重）；CH 对账按 traceId 逐条比对。

## Session 产物

```
captures/<session>/
├── capture_spec.json              # 文档解析产物
├── capture_coverage.json          # 抓包阶段实时覆盖率
├── raw/
│   ├── tracking_output.ndjson     # 原始抓包
│   └── tracking_output_spec_scoped.ndjson  # pipeline spec 过滤后（如有）
├── report_bundle.json             # 验证汇总
├── reports/
│   ├── doc_coverage_summary.json  # 文档覆盖率（M/N + 原始次数）
│   ├── tracking_report.md
│   └── <session>_dashboard.html
└── ...
```

## 项目结构

```
.
├── .agent/skills/
│   ├── tracking-capture/           # 阶段 1：抓包
│   │   └── scripts/
│   │       ├── tracking_capture.py     # mitmdump 插件（文档过滤 + 覆盖率）
│   │       ├── analyze_doc.py          # 文档解析 → capture_spec.json
│   │       └── preflight_check.py      # 环境预检
│   ├── tracking-validator/         # 阶段 2：验证
│   │   └── scripts/
│   │       ├── run_pipeline.py         # 端到端编排器
│   │       ├── lib/env_config.py       # 统一 env 加载
│   │       ├── lib/capture_io.py       # event_key、文档覆盖率统计
│   │       ├── compare_tracking.py     # 跨平台对比
│   │       ├── validate_clickhouse.py  # CH 对账
│   │       └── check_*.py             # 增强检查（8 种）
│   └── tracking-report-generator/  # 阶段 3：报告
│       └── scripts/
│           ├── generate_report.py      # Markdown 报告
│           └── generate_html_report.py # HTML 仪表盘
├── captures/                       # 抓包数据 + 验证产物
├── config/
│   ├── .env.example                # 配置模板（可提交）
│   └── .env                        # 实际凭证（已 gitignore）
├── CLAUDE.md                       # Agent 指引文件
└── kiti-ai-tracking-master.md      # 埋点文档示例
```

## 验证维度

| 维度 | 检查内容 | 判定标准 |
|------|----------|----------|
| 跨平台一致性 | Android vs iOS 参数对比 | 自动排除天然差异字段 |
| 数据入库 | traceId 匹配 + 逐字段对比 | 区分服务端补充字段 vs 真实差异 |
| 上报可靠性 | 状态码分布、重试、丢失率 | 丢失率 < 1% |
| 上报实时性 | clientTs → 服务端接收延迟 | P95 < 30s |
| 隐私合规 | 手机号/身份证/邮箱/GPS/IP 明文检测 | 0 critical |
| 漏斗时序 | 事件触发顺序、完成率 | 无断裂 |
| 触发覆盖率 | spec 定义事件 vs 实际抓包（spm+action 种类 M/N） | 覆盖率 >= 80% |
| 上报频率 | 重复上报、防抖违规、频率异常 | 0 duplicates |
| 数据完整性 | 字段非空、值域、格式、类型一致性 | 0 critical |

## License

Internal tool — 4Dimension team.
