---
name: tracking-capture
description: >
  通过 mitmproxy 代理抓取手机 App 端的 HTTP/HTTPS 流量，自动识别埋点请求并保存为 NDJSON。
  负责环境检查、文档分析、启动代理、引导用户操作手机完成数据抓取。
  支持 spec-driven 模式：解析埋点文档后实时反馈抓包覆盖率。
  当用户提到"抓包"、"抓取埋点"、"启动代理"、"配置手机代理"、
  "mitmproxy 抓包"、"开始抓"、"抓数据"时使用此 skill。
  Use this skill for mobile traffic capture via mitmproxy proxy.
---

# 移动端埋点抓包 Skill

通过 mitmproxy 代理抓取手机 App 埋点请求，自动识别平台和埋点类型，输出 NDJSON 文件。

## 核心流程

```
环境检查 → 文档分析 → 生成 capture_spec → 启动代理(按文档过滤) → 操作 → 覆盖率报告 → NDJSON
```

**文档驱动模式（推荐）**：`capture_spec.json` 由埋点文档 + 选定模块动态生成，**不是固定路径**。每次换模块/换文档都重新走 `analyze_doc.py`，`tracking_spec` 指向当次 session 的 spec 即可。

```
埋点文档.md  --analyze_doc-->  captures/<session>/capture_spec.json
                                      |
                                      v
                              mitmdump --set tracking_spec=...
                              (自动按 spec SPM 过滤，只落盘文档内事件)
```

产物为 `captures/<session>/raw/tracking_output.ndjson`，供 `tracking-validator` skill 消费。

---

## 阶段零：环境检查（Preflight）

**首次触发此 skill 时必须执行预检。** 后续是否重跑根据以下规则判断：

### 何时执行预检

| 场景 | 是否重跑 | 说明 |
|------|----------|------|
| 当前会话首次触发 skill | **完整跑** | 从未在本会话中跑过预检 |
| 上次预检全部 PASS，且距上次 < 30 分钟 | **跳过** | 环境无变化 |
| 上次预检有 WARN 未解决 | **只复检 WARN 项** | |
| 上次预检 > 30 分钟前 | **完整跑** | WiFi IP 可能变更 |
| 用户说"重新检查" | **完整跑** | 用户主动要求 |
| 用户切换了网络 | **完整跑** | LAN IP 可能已变 |

### 执行预检

```bash
python3 .agent/skills/tracking-capture/scripts/preflight_check.py --mode capture --json
```

`--mode capture`：仅检查抓包必需项（mitmdump、LAN IP、手机），CH 相关项降级为 WARN。

### 根据结果引导用户

| 状态 | 含义 | 行为 |
|------|------|------|
| **FAIL** | 阻断性缺失 | 必须告知用户修复，不继续 |
| **WARN** | 可选功能受限 | 告知影响，不阻塞 |
| **TODO** | 需用户手动操作 | 打印操作指引，等待确认 |
| **PASS** | 通过 | 直接进入下一步 |

**FAIL 项处理**：

| 检查项 | 缺失时提示 |
|--------|-----------|
| `mitmdump` | "请先安装 mitmproxy：`pip install mitmproxy` 或 `brew install mitmproxy`" |
| `python` | "需要 Python >= 3.9" |
| `lan_ip` | "无法获取局域网 IP，请确认：`ifconfig \| grep 'inet ' \| grep -v 127.0.0.1`" |

**TODO（手机配置）必须告知用户**：

```
手机配置步骤：
1. 安装 CA 证书：手机浏览器访问 http://mitm.it，下载并安装
   - iOS：安装后需到 设置 → 通用 → 关于本机 → 证书信任设置 中启用
   - Android：设置 → 安全 → 安装证书 → CA 证书
2. 配置 WiFi 代理：设为手动
   - 服务器：<预检脚本输出的 LAN IP>
   - 端口：8080
```

---

## 阶段 0.5：文档分析（Spec-Driven 模式 — 有文档时必走）

**当用户提供了埋点文档时必须执行此阶段**；无文档时仅适合探索性全量抓包。

### Session 命名

建议：`YYYY-MM-DD_<需求编号>_<模块简写>`（如 `2026-06-17_T233_user_profile`）。换模块时 **新建 session**，不要复用旧 spec 路径。

### 通用四步（每次换模块重复）

**Step 1 — 列出模块**

```bash
python3 .agent/skills/tracking-capture/scripts/analyze_doc.py \
  --doc <埋点文档路径> --list-modules
```

**Step 2 — 生成当次 capture_spec.json**

```bash
python3 .agent/skills/tracking-capture/scripts/analyze_doc.py \
  --doc <埋点文档路径> \
  --module "<模块A>" --module "<模块B>" \
  --output captures/<session>/capture_spec.json \
  --guide
```

**Step 3 — 启动抓包（只需指向当次 spec，无需手写 filter）**

```bash
mitmdump -p 8080 \
  --set listen_host=0.0.0.0 \
  -s .agent/skills/tracking-capture/scripts/tracking_capture.py \
  --set tracking_output=tracking_output.ndjson \
  --set tracking_session=<session> \
  --set tracking_spec=captures/<session>/capture_spec.json
```

加载 `tracking_spec` 后 **自动开启** `tracking_spec_filter`：只写入 spec 内 SPM 事件；批量请求内会 **事件级裁剪**，去掉同批中的首页/活跃等噪音。

**Step 4 — 验证**（validator 会再次按同 session 的 `capture_spec.json` 过滤，与抓包口径一致）

```bash
python3 .agent/skills/tracking-validator/scripts/run_pipeline.py \
  --input captures/<session>/raw/tracking_output.ndjson \
  --platform android
```

### 何时触发（阶段 0.5）

- 用户提供了埋点文档路径（MD / Excel / JSON）
- 用户指定了要验证的模块名

### 执行文档分析（详细）

**Step 1：列出可用模块**（如用户未明确指定模块）

```bash
python3 .agent/skills/tracking-capture/scripts/analyze_doc.py \
  --doc <埋点文档路径> --list-modules
```

输出模块列表、SPM 数和事件数，引导用户选择目标模块。

**Step 2：生成 capture_spec.json**

```bash
python3 .agent/skills/tracking-capture/scripts/analyze_doc.py \
  --doc <埋点文档路径> \
  --module "<目标模块>" \
  --output captures/<session>/capture_spec.json \
  --guide
```

`--guide` 会在终端输出人可读的操作指引（按事件类别分组：曝光/点击/结果）。

**Step 3：向用户展示操作指引**

根据 spec 中的事件分类，告知用户需要执行哪些操作：
- **曝光事件**：进入对应页面即触发
- **点击事件**：需手动点击特定按钮
- **结果事件**：需完成完整流程（如登录成功/失败）

### analyze_doc.py 参数

| 参数 | 说明 |
|------|------|
| `--doc <path>` | 埋点文档路径（必需） |
| `--module <name>` | 目标模块名（可重复指定多个） |
| `--output <path>` | spec 输出路径 |
| `--list-modules` | 仅列出模块清单 |
| `--guide` | 输出人可读操作指引 |
| `--compat-output <path>` | 同时输出 compare_tracking.py 兼容格式 |
| `--parser <type>` | 强制指定解析器：markdown / excel / json |

### capture_spec.json 结构

```json
{
  "version": "1.0",
  "source_doc": "kiti-ai-tracking-master.md",
  "generated_at": "2026-06-04T20:46:27",
  "target_modules": ["主界面"],
  "events": [
    {
      "spm": "kiti.homepage.home.main",
      "action_name": "display",
      "action_num": "1",
      "action_label": "display",
      "description": "进入界面并展示",
      "category": "exposure",
      "trigger_hint": "进入相关页面触发: 进入界面并展示",
      "fields": {
        "tab": {"type": "string"},
        "sub_tab": {"type": "string"},
        "room_id": {"type": "string"}
      }
    }
  ],
  "include_tech": false,
  "summary": {"total_events": 35, "by_category": {"exposure": 9, "click": 20, "other": 6}},
  "common_fields": ["spm", "traceId", "uid", "platform", "action_name"]
}
```

**字段说明**：
- `action_name`：App 实际发送的值（有英文标签时用标签如 `display`，否则用数字如 `"20"`）
- `action_num`：文档中的原始编号（仅作参考）
- `fields`：从模块级提取的字段定义，同一模块下所有事件共享
- `category`：自动推断的事件类别（`exposure` / `click` / `slide` / `result` / `other`）
- `include_tech`：自动检测文档中是否含技术 SPM（`*.tech.*`），用于下游自动开启技术埋点抓取

---

## 阶段一：启动代理

### 确定目标域名

启动前必须确认 `tracking_domain`，按以下优先级：

1. **`config/.env`**：检查是否已配置 `TRACKING_DOMAIN`。如已配置，启动命令中可省略 `--set tracking_domain=`，addon 会通过 `lib/env_config` 自动读取
2. **用户明确指定**：用户提供了域名则直接使用
3. **询问用户**：以上都没有时，**必须询问用户**，不要猜测域名

常用域名参考：

| 环境 | 域名 |
|------|------|
| 测试环境 | `appzb.test.4dim.ai,appbak.test.4dim.ai` |
| 生产环境 | `api-us.kaniugate.com,api.kaniugate.com` |

### 启动 mitmdump

**无 spec 模式（基础）**：

```bash
mitmdump -p 8080 \
  --set listen_host=0.0.0.0 \
  -s .agent/skills/tracking-capture/scripts/tracking_capture.py \
  --set tracking_domain=<目标域名或省略以使用env> \
  --set tracking_output=tracking_output.ndjson
```

**有 spec 模式（推荐 — 文档驱动，过滤自动开启）**：

```bash
mitmdump -p 8080 \
  --set listen_host=0.0.0.0 \
  -s .agent/skills/tracking-capture/scripts/tracking_capture.py \
  --set tracking_domain=<目标域名或省略以使用env> \
  --set tracking_output=tracking_output.ndjson \
  --set tracking_session=<session> \
  --set tracking_spec=captures/<session>/capture_spec.json
```

**全量抓包 + 仅看覆盖率（不过滤落盘）**：

```bash
  --set tracking_spec=captures/<session>/capture_spec.json \
  --set tracking_spec_filter=false
```

**严格模式（仅保留 spec 中精确的 spm+action，默认按 SPM 级保留）**：

```bash
  --set tracking_spec_filter_strict=true
```

**参数说明**：

| 参数 | 说明 |
|------|------|
| `listen_host=0.0.0.0` | 手机直连，无需转发器 |
| `tracking_domain` | 只捕获此域名，逗号分隔多域名。未设置时自动从 `TRACKING_DOMAIN` 环境变量读取 |
| `tracking_output` | 输出 NDJSON 文件名（自动存入 `captures/<session>/raw/`） |
| `tracking_platform` | （可选）只抓单平台：`android` 或 `ios` |
| `tracking_report_type` | （可选）只抓某类：`business`（reportV2）或 `tech`（reportTech） |
| `tracking_include_tech` | （可选）抓取技术埋点。加载含 tech SPM 的 spec 时自动开启 |
| `tracking_session` | （可选）指定 session 名，默认自动生成 `YYYY-MM-DD_HHMM` |
| `tracking_spec` | capture_spec.json 路径；**决定抓哪些 SPM**（每次从文档生成，非固定） |
| `tracking_spec_filter` | 默认随 `tracking_spec` **自动 true**；`false` = 全量落盘 + 覆盖率 |
| `tracking_spec_filter_strict` | `true` = 精确匹配 spm+action；默认 false = SPM 级 |

**自动目录组织**：当 `tracking_output` 为简单文件名时，addon 自动创建 `captures/<session>/raw/` 并将文件输出到该位置。

> **默认行为**：
> - 加载 `tracking_spec` → 自动 `tracking_spec_filter=true`（文档范围内抓包 + 批量内事件级裁剪）
> - 技术埋点默认不抓取；spec 含 tech SPM 或 `--set tracking_include_tech=true` 时开启

addon 自动识别：
- **平台**：header `platform` 字段（`1`=Android, `2`=iOS）→ `_platform` 字段
- **埋点类型**：URL 路径（`reportV2`→`business`, `reportTech`→`tech`）→ `_report_type` 字段

### 实时覆盖率反馈

加载 spec 后，终端会显示：

```
[tracking-capture] Spec loaded: 17 expected events
[tracking-capture] [coverage] HIT kiti.login.register.type action=1 (register_type_show)  [1/17]
[tracking-capture] [coverage] HIT kiti.login.register.type action=2 (register_type_click) [2/17]
[tracking-capture] [coverage] NEW kiti.app.tech.login action=7 (not in spec)
[tracking-capture] [coverage] === Progress: 8/17 (47%) | Missing: 9 | Extra: 2 ===
```

每 30 秒自动输出一次进度摘要。

### 验证连接

告知用户操作 App，观察终端是否有 `[tracking-capture]` 日志。如果有，代理工作正常。

---

## 阶段二：抓取埋点数据

addon 自动从请求 header 识别平台，**一次启动同时支持两台手机**。

### 抓取流程

1. 告知用户按顺序操作（参考 spec 操作指引）：
   - 先完成曝光事件（进入页面）
   - 再执行点击事件（按钮操作）
   - 最后触发结果事件（完成流程如登录）
2. 观察覆盖率进度，引导用户补充遗漏
3. 等待用户确认全部完成
4. 停止 mitmdump：**必须使用 Ctrl+C（SIGINT）**，不要用 `kill -9`，否则覆盖率报告可能无法生成

### 停止时的覆盖率报告

Ctrl+C 后，addon 自动输出覆盖率摘要：

```
═══════════════════════════════════════
  抓包覆盖率报告
  模块: 登录注册
  覆盖: 14/17 (82.4%)

  未捕获事件:
  x action=15 登录失败 → 请故意输入错误密码
  x action=16 用户行为登录成功
  x action=17 用户行为登录失败

  文档外事件: 2 种
═══════════════════════════════════════
```

同时生成 `captures/<session>/capture_coverage.json`。

### NDJSON 格式说明

每行一个 JSON 对象（O(1) 追加），包含字段：
- `url`、`method`、`request_headers`、`request_body`、`status_code`、`timestamp`
- `_platform`（android/ios）、`_report_type`（business/tech）

### 手动区分平台（参考）

| 来源 | Android | iOS |
|------|---------|-----|
| Header `platform` | `1` | `2` |
| Header `user-agent` | `okhttp/...` | `KitiChat/... CFNetwork/...` |
| Header `phonemanufacturer` | 各品牌 | `Apple` |

---

## 中断与恢复

核心原则：**已写入的数据不会丢失，不要从头开始**。

### mitmdump 崩溃

1. 检查端口：`lsof -ti :8080`
2. 杀残留：`kill $(pgrep -f mitmdump) 2>/dev/null`
3. 重新启动（加相同 spec 参数），数据是 append 模式，已有数据保留
4. 用户继续操作即可，覆盖率会从零重新计算但 NDJSON 数据不丢

### 手机网络断开

1. 检查 WiFi 代理是否被重置
2. 检查 LAN IP 是否变更（重跑 preflight）
3. 网络恢复后继续操作

### CA 证书问题

1. 重启 mitmdump 后 CA 重新生成
2. 手机重新访问 `http://mitm.it` 安装
3. iOS 确认「证书信任设置」已启用

### 用户想更换验证目标

1. 停止 mitmdump
2. 备份当前 session（可选）
3. **新 session**：重新 `analyze_doc.py` 选模块 → 生成新 `capture_spec.json` → 用新 `tracking_session` 启动

---

## 产物说明

抓包完成后产出：

```
captures/<session>/
├── raw/tracking_output.ndjson     # 原始抓包数据
├── capture_spec.json              # 文档解析产物（如有）
└── capture_coverage.json          # 覆盖率报告（如有 spec）
```

**下一步**：使用 `/tracking-validator` 对抓包数据进行验证分析：

```bash
python3 .agent/skills/tracking-validator/scripts/run_pipeline.py \
  --input captures/<session>/raw/tracking_output.ndjson \
  --platform ios|android|both
```

`run_pipeline.py` 会自动检测 session 目录中的 `capture_spec.json`，**默认按 spec SPM 二次过滤** NDJSON（产出 `raw/tracking_output_spec_scoped.ndjson`），与抓包侧口径一致。跳过过滤：`--no-spec-filter`。
