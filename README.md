# Mobile Tracking Validator

移动端埋点全链路验证工具 — 从抓包到对账到报告，一站式自动化。

## 它解决什么问题

移动 App 的埋点验证通常需要：手动抓包 → 肉眼比对文档 → 手动查数据库 → 手写报告。
本工具将整个流程自动化为三步：**抓包 → 验证 → 报告**。

## 核心能力

| 阶段 | 能力 | 产物 |
|------|------|------|
| 抓包 | mitmproxy 插件自动过滤 + 平台识别 + 文档驱动实时覆盖率 | `tracking_output.ndjson` |
| 验证 | 跨平台对比 · ClickHouse 对账 · 可靠性 · 实时性 · 隐私 · 漏斗 · 覆盖率 · 频率 · 完整性 | `report_bundle.json` |
| 报告 | 聚合所有检查结果，输出结构化 Markdown | `tracking_report.md` |

## 工作流

```
                    ┌─────────────────────────────────────────────┐
                    │           tracking-capture                   │
                    │                                             │
  埋点文档 ──→ analyze_doc.py ──→ capture_spec.json              │
                    │                    ↓                        │
  手机流量 ──→ tracking_capture.py ──→ tracking_output.ndjson    │
                    │                    ↓ (实时覆盖率反馈)        │
                    └─────────────────────────────────────────────┘
                                         ↓
                    ┌─────────────────────────────────────────────┐
                    │           tracking-validator                 │
                    │                                             │
                    │  run_pipeline.py (自动编排)                  │
                    │    ├── 按平台拆分                            │
                    │    ├── 跨平台参数对比                         │
                    │    ├── ClickHouse 逐字段对账                  │
                    │    └── 增强检查 (可靠性/实时性/隐私/漏斗)       │
                    │              ↓                              │
                    │       report_bundle.json                    │
                    └─────────────────────────────────────────────┘
                                         ↓
                    ┌─────────────────────────────────────────────┐
                    │       tracking-report-generator              │
                    │                                             │
                    │  generate_report.py ──→ tracking_report.md  │
                    └─────────────────────────────────────────────┘
```

## 快速开始

### 环境依赖

- Python 3.9+
- mitmproxy (`pip install mitmproxy`)

### 1. 配置 ClickHouse 连接

```bash
# 项目根目录创建 .env
cat > .env << 'EOF'
CH_USER=your_user
CH_PASS=your_password
CH_TABLE_BUSINESS=kiti.zb_app_event_report_new
CH_TABLE_TECH=kiti.zb_app_tech_event_report
SSH_HOST=jump_server_ip
SSH_USER=ec2-user
SSH_REMOTE=clickhouse_ip:8123
EOF
```

SSH 隧道由 pipeline 自动管理（基于系统 OpenSSH，跨平台兼容 macOS/Linux/Windows）。

### 2. 启动抓包

```bash
mitmdump -p 8080 --set listen_host=0.0.0.0 \
  -s .agent/skills/tracking-capture/scripts/tracking_capture.py \
  --set tracking_domain=your.tracking.domain \
  --set tracking_output=tracking_output.ndjson
```

手机配置 Wi-Fi 代理 → 局域网 IP:8080，安装 CA 证书（http://mitm.it）。

### 3. 执行验证

```bash
python3 .agent/skills/tracking-validator/scripts/run_pipeline.py \
  --input captures/<session>/raw/tracking_output.ndjson \
  --platform both
```

Pipeline 自动完成：拆分 → 对比 → SSH 隧道 → ClickHouse 对账 → 增强检查 → 输出 bundle。

### 4. 生成报告

```bash
python3 .agent/skills/tracking-report-generator/scripts/generate_report.py \
  --bundle captures/<session>/report_bundle.json
```

## 项目结构

```
.
├── .agent/skills/
│   ├── tracking-capture/           # 阶段 1：抓包
│   │   └── scripts/
│   │       ├── tracking_capture.py     # mitmdump 插件
│   │       ├── analyze_doc.py          # 文档解析 → capture_spec.json
│   │       └── preflight_check.py      # 环境预检
│   ├── tracking-validator/         # 阶段 2：验证
│   │   └── scripts/
│   │       ├── run_pipeline.py         # 端到端编排器
│   │       ├── compare_tracking.py     # 跨平台对比
│   │       ├── validate_clickhouse.py  # CH 对账
│   │       └── check_*.py             # 增强检查 (7 种)
│   └── tracking-report-generator/  # 阶段 3：报告
│       └── scripts/
│           └── generate_report.py
├── captures/                       # 抓包数据 + 验证产物
├── .env                            # ClickHouse/SSH 凭证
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
| 触发覆盖率 | spec 定义事件 vs 实际抓包（漏报/误报） | 覆盖率 >= 80% |
| 上报频率 | 重复上报、防抖违规、频率异常 | 0 duplicates |
| 数据完整性 | 字段非空、值域、格式、类型一致性 | 0 critical |

## License

Internal tool — 4Dimension team.
