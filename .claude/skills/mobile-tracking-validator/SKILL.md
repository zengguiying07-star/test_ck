---
name: mobile-tracking-validator
description: >
  通过 mitmproxy 抓取手机 App 端的业务埋点（tracking/analytics）请求，
  对比 Android 和 iOS 的参数一致性，验证埋点内容是否与埋点文档一致，
  并支持 ClickHouse 数据对账，校验上报数据是否准确写入。
  当用户提到手机端抓包、埋点验证、打点对比、Android/iOS 埋点一致性、
  mitmproxy 抓移动端、tracking/analytics event validation、
  数据对账、ClickHouse 验证、抓包分析时使用此 skill。
  Use this skill for mobile app tracking/analytics validation,
  cross-platform event comparison, and ClickHouse data reconciliation.
---

# 移动端埋点验证 Skill

通过 mitmproxy 直接抓取手机 App 埋点请求，对比 Android/iOS 参数差异，验证埋点文档合规性。

## 核心流程

```
阶段零：环境检查 → 阶段一：启动代理 → 阶段二：抓取 → 阶段三：对比分析 → 阶段四：CH 对账 → 阶段4.5：增强检查（自动） → 阶段五：生成报告
```

不使用 MCP 中间层，直接用 `mitmdump` + 自定义 addon 完成抓取和过滤。

### 快速模式：端到端编排

抓包完成后，可用 `run_pipeline.py` 一键完成后续全部阶段（拆分 → 对比 → CH → 检查 → 报告）：

```bash
python3 .claude/skills/mobile-tracking-validator/scripts/run_pipeline.py \
  --input tracking_output.ndjson \
  --platform both \
  [--skip-ch] [--skip-compare] [--skip-checks] \
  [--ch-wait 60] [--ch-retry 2] \
  [--title "埋点验证报告"]
```

单端模式：`--platform ios` 或 `--platform android`（自动跳过跨平台对比）。

### 仅验证不出报告（推荐工作流）

使用 `--no-report` 将验证与报告生成解耦：

```bash
# 验证管道（输出 report_bundle.json + 各阶段 JSON）
python3 .claude/skills/mobile-tracking-validator/scripts/run_pipeline.py \
  --input tracking_output.ndjson --platform ios --no-report

# 稍后生成报告（由 tracking-report-generator skill 接管）
python3 .claude/skills/mobile-tracking-validator/scripts/generate_report.py \
  --bundle captures/<session>/report_bundle.json --preview
```

管道结束后始终输出 `report_bundle.json`，该文件记录所有验证产物路径，供 `/tracking-report-generator` 消费。
`tcp_forwarder.py` 也不需要 — mitmdump 直接监听 `0.0.0.0`，手机直连。

---

## 阶段零：环境检查（Preflight）

**首次触发此 skill 时必须执行预检。** 后续是否重跑根据以下规则判断：

### 0.1 何时执行预检

| 场景 | 是否重跑 | 说明 |
|------|----------|------|
| 当前会话首次触发 skill | **完整跑** | 从未在本会话中跑过预检 |
| 上次预检全部 PASS，且距上次 < 30 分钟 | **跳过** | 环境无变化（如 IP、进程都还在） |
| 上次预检有 WARN 未解决 | **只复检 WARN 项** | 检查用户是否已修复（如设置了 CH_TABLE） |
| 上次预检 > 30 分钟前 | **完整跑** | WiFi IP 可能变更，mitmdump 进程可能已停 |
| 用户说"重新检查"/"重新跑预检" | **完整跑** | 用户主动要求 |
| 用户切换了网络（如换 WiFi） | **完整跑** | LAN IP 可能已变 |

**判断方法**：模型在第一次跑完预检后，在对话中记住结果和时间。后续进入各阶段前，按上表判断是否需要重跑。

### 0.2 执行预检

```bash
python3 .claude/skills/mobile-tracking-validator/scripts/preflight_check.py [--mode capture|compare|full]
```

也支持 `--json` 模式输出结构化结果，方便模型解析：

```bash
python3 .claude/skills/mobile-tracking-validator/scripts/preflight_check.py --json --mode capture
```

**`--mode` 分级说明**：
- `capture`：仅检查抓包必需项（mitmdump、LAN IP、手机），CH 相关项降级为 WARN
- `compare`：检查抓包 + 对比所需项（同 capture），CH 相关项降级为 WARN
- `full`（默认）：全部项目均为阻断性检查

### 0.3 根据结果引导用户

| 状态 | 含义 | 行为 |
|------|------|------|
| **FAIL** | 阻断性缺失 | 必须告知用户修复，不修正则不应继续后续阶段 |
| **WARN** | 可选功能受限 | 告知用户影响范围，确认是否需要该功能，不等待即可继续 |
| **TODO** | 需用户手动操作 | 逐条打印操作指引，等待用户确认"手机配置好了" |
| **PASS** | 通过 | 无需提及，直接进入下一步 |

**FAIL 项的应对**：

| 检查项 | 缺失时提示 |
|--------|-----------|
| `mitmdump` | "请先安装 mitmproxy：`pip install mitmproxy` 或 `brew install mitmproxy`" |
| `python` | "需要 Python >= 3.9，当前版本不符合" |
| `lan_ip` | "无法获取局域网 IP，请手动确认：`ifconfig \| grep 'inet ' \| grep -v 127.0.0.1`" |
| `ch_env` | "未设置 ClickHouse 环境变量（CH_USER, CH_PASS, CH_TABLE_BUSINESS），请配置后再继续" |
| `sshtunnel` | 自动安装；若自动安装失败则提示 `pip install sshtunnel` |

**WARN 项的应对**：

| 检查项 | 缺失时提示 |
|--------|-----------|
| `ssh_key` | "未找到 SSH 私钥，请先生成密钥或设置 `SSH_KEY` 环境变量" |

**TODO（手机配置）必须以清晰步骤告知用户**：

```
手机配置步骤：
1. 安装 CA 证书：手机浏览器访问 http://mitm.it，下载并安装 mitmproxy 证书
   - iOS：安装后还需到 设置 → 通用 → 关于本机 → 证书信任设置 中启用
   - Android：设置 → 安全 → 安装证书 → CA 证书
2. 配置 WiFi 代理：设为手动
   - 服务器：<预检脚本输出的 LAN IP>
   - 端口：8080
```

**所有 FAIL 修复、TODO 完成后**，再进入阶段一。

---

## 阶段一：启动代理

阶段零已确认环境就绪（mitmdump 已安装、手机已配置代理）。此阶段直接启动抓包。

### 1.1 启动 mitmdump

使用 `scripts/tracking_capture.py` addon 启动代理。addon 会自动过滤目标域名的埋点请求并写入 JSON 文件。

```bash
mitmdump -p 8080 \
  --set listen_host=0.0.0.0 \
  -s .claude/skills/mobile-tracking-validator/scripts/tracking_capture.py \
  --set tracking_domain=<目标域名> \
  --set tracking_output=<输出文件名>.ndjson
```

**参数说明**：
| 参数 | 说明 |
|------|------|
| `listen_host=0.0.0.0` | 让手机可以直接连接（不需要转发器） |
| `tracking_domain` | 只捕获此域名的请求，支持逗号分隔多域名（如 `appzb.test.4dim.ai,appbak.test.4dim.ai`） |
| `tracking_output` | 输出 NDJSON 文件路径 |
| `tracking_platform` | （可选）只抓单平台：`android` 或 `ios`。不设则两平台都抓 |
| `tracking_report_type` | （可选）只抓某类埋点：`business`（reportV2）或 `tech`（reportTech）。不设则两类都抓 |

addon 自动识别：
- **平台**：从 header `platform` 字段（`1`=Android, `2`=iOS）→ `_platform` 字段
- **埋点类型**：从 URL 路径（`reportV2`→`business`, `reportTech`→`tech`）→ `_report_type` 字段

日志格式：`[tracking-capture] [android] [business] POST /kiti-report/app/reportV2`

**关于 NDJSON 格式**：addon 使用 NDJSON（Newline Delimited JSON，每行一个 JSON 对象）写入数据。每次抓到事件时，直接在文件末尾追加一行（O(1) 操作），无需读取和重写整个文件。无论抓多少事件，写入速度恒定。下游脚本（`convert_for_compare.py`、`validate_clickhouse.py`）已自动兼容此格式。

启动后，终端会显示代理已监听在 `<预检脚本输出的 LAN IP>:8080`。手机代理和 CA 证书已在阶段零完成配置，无需重复操作。

### 1.2 验证连接

告知用户操作手机上的 App，观察终端是否有 `[tracking-capture] captured:` 日志输出。如果有，说明代理已成功拦截流量。

如果终端无输出：检查手机代理 IP 和端口是否正确，CA 证书是否安装并信任。

---

## 阶段二：抓取埋点数据

addon 自动从请求 header 识别平台，**一次启动同时支持两台手机**，无需中途重启 mitmdump。

### 2.1 抓取流程

1. 先删除旧的输出文件（如果存在）：
   ```bash
   rm -f tracking_output.ndjson
   ```
2. 可选过滤（按需使用）：
   - `--set tracking_platform=android` — 只抓单平台
   - `--set tracking_report_type=business` — 只抓业务埋点（reportV2）
   - `--set tracking_domain=appzb.test.4dim.ai,appbak.test.4dim.ai` — 多域名
3. 告知用户按顺序操作：
   - 先让 **一台手机**（如 Android）操作触发埋点
   - 确认后再让 **另一台手机**（iOS）执行相同操作
4. 等待用户确认全部完成
5. 停止 mitmdump（Ctrl+C）
6. 检查结果：
   ```bash
   head -5 tracking_output.ndjson | python3 -m json.tool
   ```
   日志中也会显示平台标记：`[tracking-capture] [android] POST ...`、`[tracking-capture] [ios] POST ...`

### 2.2 按平台拆分（后续分析需要）

```bash
python3 -c "
import json
android, ios = [], []
biz_android, biz_ios, tech_android, tech_ios = 0, 0, 0, 0
with open('tracking_output.ndjson') as f:
    for line in f:
        if not line.strip(): continue
        e = json.loads(line)
        p = e.get('_platform')
        r = e.get('_report_type')
        if p == 'android': android.append(e)
        elif p == 'ios': ios.append(e)
        # Count by type
        if r == 'business':
            if p == 'android': biz_android += 1
            elif p == 'ios': biz_ios += 1
        elif r == 'tech':
            if p == 'android': tech_android += 1
            elif p == 'ios': tech_ios += 1
json.dump(android, open('android_tracking.json','w'), ensure_ascii=False, indent=2)
json.dump(ios, open('ios_tracking.json','w'), ensure_ascii=False, indent=2)
print(f'Android: {len(android)} (business={biz_android}, tech={tech_android})')
print(f'iOS:     {len(ios)} (business={biz_ios}, tech={tech_ios})')
"
```

### 2.3 如何手动区分平台（参考）

addon 自动处理，但如果有旧数据或需要手动判断：

| 来源 | Android | iOS |
|------|---------|-----|
| Header `platform` | `1` | `2` |
| Body `platform` | `"Android"` | `"iOS"` |
| Header `user-agent` | `okhttp/...` | `KitiChat/... CFNetwork/...` |
| Header `phonemanufacturer` | 各品牌 | `Apple` |

---

## 阶段三：对比分析

对比分析分三步走：**格式转换 → 自动对比 → 手动深挖**。自动对比负责快速发现差异，手动分析负责解释差异根因。

### 3.1 格式转换（必须）

从 2.2 拆分后的 JSON 文件（或直接用 NDJSON，脚本自动检测格式），转为 `compare_tracking.py` 需要的 `{event_name: params}` 映射：

```bash
python3 .claude/skills/mobile-tracking-validator/scripts/convert_for_compare.py \
  android_tracking.json > android_events.json

python3 .claude/skills/mobile-tracking-validator/scripts/convert_for_compare.py \
  ios_tracking.json > ios_events.json
```

转换时，事件名按优先级取：`spm` → `action_name` → URL 路径末段。自动添加 `[business]` / `[tech]` 前缀区分埋点类型，避免两个 report 的同名事件混淆。

### 3.2 自动对比

```bash
python3 .claude/skills/mobile-tracking-validator/scripts/compare_tracking.py \
  android_events.json ios_events.json [doc.json] > compare_output.json
```

脚本输出 JSON 格式的完整 diff（stdout），**务必重定向到文件**（`> compare_output.json`），供阶段五报告生成使用。

### 3.3 手动深挖（按需）

自动对比告诉你「哪里不同」，手动深挖告诉你「为什么不同」。仅对自动对比标记为有差异的事件执行手动分析。

事件匹配优先级：
1. **事件名相同**（如 `action_name` 字段值一致）
2. **URL 路径相同**（如 `/kiti-report/app/reportV2`）
3. **参数结构相似**（字段重合度 > 50%）

无法匹配的请求单独列出，标记为「仅 Android」或「仅 iOS」。

对于匹配的事件，逐参数比较：

| 维度 | 检查内容 |
|------|----------|
| **参数存在性** | iOS 有的参数 Android 是否也有？反之亦然 |
| **参数名** | 相同含义的参数是否用了不同的 key？（如 `userId` vs `user_id`） |
| **参数值格式** | 类型是否一致？（如一个是 string，另一个是 number） |
| **必填参数** | 如果文档标注了必填，两个平台是否都上报了 |
| **参数值内容** | 同一操作场景下，值是否合理且一致（排除自然不同的值如 timestamp） |

### 3.4 文档合规性检查（如果用户提供了埋点文档）

如果用户提供了 Markdown 格式的埋点文档，执行以下检查：

1. **事件存在性**：文档中列出的每个事件，两个平台是否都有上报
2. **参数完整性**：文档中定义的参数，实际请求中是否都包含
3. **参数类型**：实际上报的参数类型是否与文档定义一致
4. **多余参数**：实际请求中是否有多出文档未定义的参数

---

## 阶段四：ClickHouse 数据对账

验证抓包数据与 ClickHouse 中实际写入的数据是否一致。

### 4.1 前置条件

- ClickHouse 表存储了埋点事件（通常通过后端转发写入）
- 抓包 JSON 文件已完成（单端即可）
- 确认 ClickHouse 表名和匹配键字段

### 4.2 凭证配置（环境变量）

敏感信息（密码、密钥）通过环境变量传入，不写入命令行：

```bash
export CH_USER=ck_user_test
export CH_PASS='your-password'

# 业务埋点表（reportV2）
export CH_TABLE_BUSINESS=kiti.zb_app_event_report_new
# 技术埋点表（reportTech，可选，默认回退到 CH_TABLE_BUSINESS）
export CH_TABLE_TECH=kiti.zb_app_tech_event_report

export SSH_HOST=18.185.9.137
export SSH_USER=ec2-user
export SSH_REMOTE=172.29.14.23
```

脚本按 URL 路径自动路由到对应表（`reportV2`→business 表, `reportTech`→tech 表）。也可用旧的 `CH_TABLE` 作为默认值。

SSH 私钥默认使用 `~/.ssh/id_rsa`，也可通过 `SSH_KEY` 指定。

### 4.3 运行验证

**方式一：脚本自动建立隧道**

需要 `pip install sshtunnel`：

```bash
python3 .claude/skills/mobile-tracking-validator/scripts/validate_clickhouse.py \
  --input ios_tracking.ndjson
```

**方式二：手动建立隧道（推荐，无需额外依赖）**

```bash
# 终端 1：建立 SSH 隧道
ssh -f -N -L 8123:172.29.14.23:8123 ec2-user@18.185.9.137 -i ~/.ssh/id_rsa

# 终端 2：运行验证脚本
python3 .claude/skills/mobile-tracking-validator/scripts/validate_clickhouse.py \
  --input ios_tracking.ndjson --no-ssh-tunnel
```

### 4.4 匹配与对比逻辑

1. **批量精确匹配**：用所有 `traceId` 做 `WHERE traceId IN (...)`，每批 100 个，1-3 次请求覆盖全部事件
2. **回退匹配**：精确匹配失败时，用 `(uid, action_name, clientTs ± 10s)` 做时间窗口匹配
3. **字段对比**：逐字段展开，标记 `mismatch` / `missing_in_ch` / `missing_in_capture`

天然差异字段（`signature`、`roomId` 等）自动忽略，可通过 `--ignore-fields` 调整。

### 4.5 高级参数

```bash
python3 validate_clickhouse.py --input capture.ndjson \
  --wait-before-query 30         # 查询前等 30s，让写入管道完成
  --retry-not-found 3            # 未匹配事件重试 3 轮（间隔 5s→10s→15s）
  --exclude-events kiti.app.tech.http   # 排除不入库的事件类型
```

| 参数 | 说明 |
|------|------|
| `--wait-before-query <sec>` | 查询前等待秒数，解决抓包后立即对账时的写入延迟问题 |
| `--retry-not-found <N>` | 首轮未匹配事件重试 N 轮，每轮间隔递增 5s |
| `--exclude-events <pattern...>` | 排除不写入 CH 的事件（如纯客户端监控事件） |

### 4.6 常见问题

| 现象 | 可能原因 | 解决方案 |
|------|----------|----------|
| 全部 `not_found_in_ch` | 写入延迟（等 1-2 分钟）或表名不对 | 加 `--wait-before-query 60` |
| 技术事件 `not_found` | 未配 `CH_TABLE_TECH` 或事件不入库 | 设置 `CH_TABLE_TECH` 或 `--exclude-events` |
| `traceId` 查不到但时间窗口能查到 | CH 中 `traceId` 字段名不同（如 `trace_id`） | 检查 CH schema |
| 某些字段 `missing_in_ch` | 后端 ETL 丢弃或做了字段映射 | 用 `--ignore-fields` 排除 |
| 数值/布尔字段 `mismatch` | CH 存储类型与抓包类型不同 | 无需处理，已知差异 |

---

## 阶段 4.5：增强验证检查（自动执行）

在 CH 对账完成后、生成报告前，**自动执行**所有增强验证检查。使用编排脚本一键完成：

```bash
python3 .claude/skills/mobile-tracking-validator/scripts/run_all_checks.py \
  captures/<session>/raw/tracking_output.ndjson \
  [--funnel-config funnel_config.json] \
  [--timeliness-threshold 30]
```

或直接传入 session 目录：

```bash
python3 .claude/skills/mobile-tracking-validator/scripts/run_all_checks.py \
  captures/<session>/
```

### 自动执行的检查项

| 检查 | 脚本 | 输出文件 | 说明 |
|------|------|----------|------|
| 上报可靠性 | `check_reliability.py` | `reports/reliability_report.json` | HTTP 状态码分布、重试行为、数据丢失风险 |
| 上报实时性 | `check_timeliness.py` | `reports/timeliness_report.json` | 事件触发到上报的延迟 Mean/P95/P99 |
| 隐私合规 | `check_privacy.py` | `reports/privacy_report.json` | 手机号/身份证/邮箱/GPS/IP/银行卡扫描 |
| 漏斗时序 | `check_event_sequence.py` | `reports/sequence_report.json` | 事件时序校验、漏斗完成率（需配置文件） |

**注意**：
- 可靠性、实时性、隐私合规三项**无需额外配置**，总是自动执行
- 漏斗时序：无配置时 **自动调用 `suggest_funnels.py` 基于抓包数据推断漏斗**，不再跳过
- 实时性：现已支持 `reportTime` 日期字符串格式（如 "2026-06-03 23:45:47"），不再遗漏事件
- 所有结果写入 `captures/<session>/reports/`，并生成 `checks_manifest.json` 索引
- 可通过 `--skip reliability,privacy` 跳过特定检查

### 漏斗配置文件格式

两种方式获得 `funnel_config.json`：

**方式一**：自动推断（无需手动配置）
```bash
python3 suggest_funnels.py <capture.ndjson> [--output funnel_config.json]
```
`run_all_checks.py` 在未发现手动配置时会自动调用此脚本。

**方式二**：手动编写（精确控制）
在 session 目录或项目根目录放置 `funnel_config.json`：

```json
{
  "funnels": [
    {"name": "购买漏斗", "steps": ["goods_show", "click_buy", "pay_success"]},
    {"name": "直播间", "steps": ["room_cover_show", "room_enter", "room_leave"]}
  ]
}
```

---

## 阶段五：生成报告

报告生成由独立的 `tracking-report-generator` skill 负责，通过 `generate_report.py` 脚本程序化聚合各阶段产物。

**`generate_report.py` 会自动探测** `reports/` 目录下的增强检查结果文件（通过 `checks_manifest.json` 或扫描已知文件名），无需手动传入参数：

```bash
python3 .claude/skills/mobile-tracking-validator/scripts/generate_report.py \
  --android android_tracking.json \
  --ios ios_tracking.json \
  --compare compare_output.json \
  --ch-report validation_report.json \
  --output report.md
```

如需显式指定（覆盖自动探测）：

```bash
python3 .claude/skills/mobile-tracking-validator/scripts/generate_report.py \
  --android android_tracking.json \
  --ios ios_tracking.json \
  --compare compare_output.json \
  --ch-report validation_report.json \
  --reliability reports/reliability_report.json \
  --timeliness reports/timeliness_report.json \
  --privacy reports/privacy_report.json \
  --sequence reports/sequence_report.json \
  --output report.md
```

**前置条件**：
- 阶段二的平台拆分 JSON 文件（`android_tracking.json`、`ios_tracking.json`）
- 阶段三的 compare_tracking.py 输出（需重定向到文件：`compare_tracking.py ... > compare_output.json`）
- 阶段四的 ClickHouse 对账报告（`validation_report.json`）
- 阶段 4.5 的增强检查报告（自动探测，无需手动传入）
- 可选：埋点文档（`--doc tracking_doc.md`）

**可选标题**：通过 `--title` 自定义报告标题（默认：埋点验证报告）。

**禁用自动探测**：`--no-auto-detect` 可关闭自动发现检查结果的行为。

> 如需独立生成报告（已有各阶段产物），直接使用 `tracking-report-generator` skill，无需重跑完整流程。

---

## 注意事项

- **平台自动识别**：addon 按 header `platform` 字段自动标记（`1`=Android, `2`=iOS），日志中以 `[android]`/`[ios]` 显示
- **可同时或先后操作两台手机**：addon 自动区分，但建议先后操作避免用户混淆
- **自然的差异不是 bug**：timestamp、device_id、session_id 等因设备和时间不同而不同是正常的
- **参数缺失可能是功能差异**：先确认两个平台是否都有该功能，再判断是否为埋点遗漏
- **嵌套 JSON 需要展开对比**：不要只比较顶层 key，递归展开嵌套对象
- **数组参数的顺序**：如果参数是数组，关注元素内容而非顺序
- **CA 证书过期**：mitmproxy 重新启动后 CA 可能变化，如果手机无法上网需要重新安装证书
- **抓取不够精准**：如果 addon 漏抓或误抓太多，可以调整 `scripts/tracking_capture.py` 中的 `TRACKING_URL_KEYWORDS` 和 `TRACKING_BODY_KEYS` 列表

---

## 中断与恢复

流程中可能出现各种意外，以下为常见场景的处理方式。核心原则：**已写入 JSON 的数据不会丢失，不要因为一个错误就从头开始**。

### mitmdump 崩溃或意外退出

**症状**：终端报错退出，或 `[tracking-capture] captured:` 日志不再出现。

**恢复**：
1. 检查错误原因（端口被占用？）：`lsof -ti :8080`
2. 杀掉残留进程：`kill $(pgrep -f mitmdump) 2>/dev/null`
3. 重新启动 mitmdump（相同命令），已抓取的 JSON 数据是 append 模式写入的，不会丢失
4. 让用户继续操作手机，无需重做已完成的操作

### 手机网络断开

**症状**：手机上不了网，或终端突然无新日志。

**恢复**：
1. 检查 WiFi 代理设置是否被重置（有些手机会在断连后清掉代理）
2. 检查电脑 LAN IP 是否变更（`preflight_check.py` 重跑即可）
3. 已抓取的数据保留在 JSON 文件中，网络恢复后继续操作即可

### CA 证书过期 / 不信任

**症状**：手机上不了 HTTPS 网站，或 mitmdump 日志显示证书错误。

**恢复**：
1. 重启 mitmdump 后 CA 会重新生成
2. 手机重新访问 `http://mitm.it` 下载安装新证书
3. iOS 用户务必确认「证书信任设置」中已启用

### 切换平台时忘记改输出文件名

**不再需要担心**：addon 自动在 `_platform` 字段标记平台，无需手动切换文件名。即使两台手机同时抓，数据也不会混淆。如需拆分已有混合文件，使用阶段二 2.2 的拆分脚本。

### 抓取中用户想更换验证目标

**症状**：用户说"不对，我应该先验证另一个功能"。

**恢复**：
1. 停止 mitmdump
2. 当前 NDJSON 文件保存为阶段性备份（如 `ios_partial.ndjson`）
3. 使用新的 `tracking_output` 文件名重新启动
4. 之后可选择性合并或单独分析

### ClickHouse 查询超时或连接断开

**症状**：阶段四 `validate_clickhouse.py` 报 query error。

**恢复**：
1. 检查 SSH 隧道：`lsof -ti :8123`
2. 如果隧道断开，重新建立：`ssh -f -N -L 8123:<CH内网IP>:8123 <user>@<跳板机> -i ~/.ssh/id_rsa`
3. 重跑 `validate_clickhouse.py`，脚本是幂等的，可安全重试
4. 如果持续超时，调大 `--time-window-sec` 或减少批量大小（修改脚本中 `BATCH_SIZE`）

### 整个流程被打断（用户关闭了终端或重启了电脑）

**恢复**：
1. 检查哪些文件还在：`ls -la *_tracking.ndjson`
2. 重新运行 `preflight_check.py`（环境可能已变）
3. 根据已有文件判断从哪个阶段继续
   - 有完整的两端 JSON → 从阶段三开始
   - 只有一端 JSON → 从阶段二继续抓另一端
   - 没有任何 JSON → 从阶段一开始
