# 移动端埋点验证工具

基于 mitmproxy 的移动端埋点自动化验证工具集，以 Claude Code Skill 形式运行。覆盖抓包采集 → 跨平台对比 → ClickHouse 数据对账 → 报告生成的完整管道。

## 功能概览

| 能力 | 说明 |
|------|------|
| 抓包采集 | mitmproxy 插件自动过滤埋点请求，标记平台（Android/iOS）和埋点类型（业务/技术） |
| 跨平台对比 | Android vs iOS 埋点参数一致性校验，自动跳过天然差异字段 |
| ClickHouse 对账 | 按 traceId 批量查询 CH，逐字段验证上报数据准确性 |
| 可靠性检测 | HTTP 状态码分布、重试行为、数据丢失风险分析 |
| 实时性检测 | clientTs → capture 延迟，Mean / P95 / P99 延迟分布 |
| 隐私合规 | 手机号、身份证、邮箱、GPS、IP、银行卡等明文扫描 |
| 漏斗时序 | 事件顺序校验、完成率统计、断裂点定位 |
| 报告生成 | 自动聚合所有检查结果，输出 Markdown 报告 |

## 管道架构

```
tracking_capture.py（mitmdump 插件，NDJSON 追加写入）
  → split_capture.py（按平台拆分）
    → convert_for_compare.py（事件去重 + 分组）
      → compare_tracking.py（跨平台差异对比）
        → validate_clickhouse.py（ClickHouse 逐字段对账）
          → run_all_checks.py（可靠性 / 实时性 / 隐私 / 时序）
            → generate_report.py（Markdown 报告输出）
```

## 快速开始

### 1. 环境依赖

- Python 3.9+
- mitmproxy（`pip install mitmproxy`）
- sshtunnel（可选，`pip install sshtunnel`，用于自动 SSH 隧道）

### 2. 启动抓包代理

```bash
mitmdump -p 8080 --set listen_host=0.0.0.0 \
  -s .claude/skills/mobile-tracking-validator/scripts/tracking_capture.py \
  --set tracking_domain=appzb.test.4dim.ai,appbak.test.4dim.ai \
  --set tracking_output=capture.ndjson
```

可选过滤参数：

| 参数 | 效果 |
|------|------|
| `--set tracking_platform=android` | 仅采集 Android |
| `--set tracking_report_type=business` | 仅采集业务埋点 |

手机端配置代理：`设置 → Wi-Fi → 代理 → 手动`，填入 Mac 局域网 IP + 端口 8080。

### 3. ClickHouse 对账配置

```bash
export CH_USER=... CH_PASS=...
export CH_TABLE_BUSINESS=kiti.zb_app_event_report_new
export CH_TABLE_TECH=kiti.zb_app_tech_event_report   # 可选
export SSH_HOST=... SSH_USER=... SSH_REMOTE=...
```

支持两种隧道模式：
- **自动模式**：安装 `sshtunnel` 后脚本自动管理隧道
- **手动模式**：先执行 `ssh -L 8123:... -N user@host`，再加 `--no-ssh-tunnel`

### 4. 一键执行完整管道

抓包完成后，通过 Claude Code 对话执行 / 或直接调用脚本：

```bash
python3 .claude/skills/mobile-tracking-validator/scripts/run_pipeline.py \
  capture.ndjson --funnel-config funnel_config.json
```

## 项目结构

```
.
├── CLAUDE.md                           # Claude Code 项目指引
├── .claude/skills/
│   ├── mobile-tracking-validator/      # 主 skill：完整验证管道
│   │   └── scripts/                    # 15 个 Python 脚本
│   └── tracking-report-generator/      # 辅助 skill：独立报告生成
├── captures/                           # 抓包数据（Git 忽略）
├── kiti-ai-tracking-master.md          # 埋点文档（参考）
└── mitmproxy-mcp-manual.md             # 操作手册
```

## 输出示例

最终报告自动聚合以下维度：

- **跨平台差异** — 列出 Android / iOS 参数不一致的事件及字段
- **CH 对账结果** — 上报值 vs 数据库实际值的逐字段对比
- **可靠性** — 请求成功率、重试次数分布
- **实时性** — P50 / P95 / P99 延迟
- **隐私合规** — 检测到的敏感字段及示例值
- **漏斗分析** — 各环节转化率及断裂点

## License

Internal tool — 4Dimension team.
