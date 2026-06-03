# 代理设置详细步骤

## 启动 mitmdump（无需转发器）

mitmdump 直接监听 `0.0.0.0:8080`，手机可以直接连接，不需要 TCP 转发器。

### 启动命令

```bash
mitmdump -p 8080 \
  --set listen_host=0.0.0.0 \
  -s .claude/skills/mobile-tracking-validator/scripts/tracking_capture.py \
  --set tracking_domain=<目标域名> \
  --set tracking_output=<输出文件名>.ndjson
```

### 后台运行

```bash
nohup mitmdump -p 8080 \
  --set listen_host=0.0.0.0 \
  -s .claude/skills/mobile-tracking-validator/scripts/tracking_capture.py \
  --set tracking_domain=<目标域名> \
  --set tracking_output=<输出文件名>.ndjson \
  > mitmdump.log 2>&1 &
```

### 停止所有代理组件

```bash
# 停止 mitmdump
kill $(pgrep -f mitmdump) 2>/dev/null

# 如果有残留的转发器也停掉
kill $(lsof -ti :18080) 2>/dev/null
```

## 获取本机局域网 IP

```bash
ifconfig | grep "inet " | grep -v 127.0.0.1 | awk '{print $2}' | head -1
```

## 手机配置

1. **安装 CA 证书**：手机浏览器访问 `http://mitm.it`，下载并安装 mitmproxy 证书
   - iOS：安装后还需到 **设置 → 通用 → 关于本机 → 证书信任设置** 中启用信任
   - Android：设置 → 安全 → 安装证书 → CA 证书
2. **配置 WiFi 代理**：将手机 WiFi 代理设为 **手动**
   - 服务器：电脑的局域网 IP
   - 端口：**8080**

## addon 筛选逻辑

`tracking_capture.py` 自动筛选埋点请求，判断依据：

1. **域名匹配**：只捕获 `tracking_domain` 指定的域名
2. **URL 关键词**：路径包含 `report`、`track`、`event`、`log`、`analytics`、`buried`、`bury`、`maidian`、`beacon`
3. **请求体关键词**：JSON body 中包含 `event`、`eventName`、`event_name`、`event_type`、`type`、`action`、`tracking`

## 常用域名参考

- KitiChat: `appzb.test.4dim.ai`
- 通用埋点域名通常在 `api`、`report`、`log`、`track` 等子域名下

## 故障排查

| 问题 | 可能原因 | 解决 |
|------|----------|------|
| 手机上不了网 | 代理 IP 或端口不对 | 确认代理端口是 8080，IP 是电脑局域网地址 |
| 手机看不到流量 | CA 未安装/未信任 | 重新安装证书并启用信任 |
| HTTPS 请求内容无法查看 | 证书信任链不完整 | iOS: 设置→通用→关于本机→证书信任设置 启用 |
| 终端无 `captured:` 日志 | addon 未加载或域名不匹配 | 检查 `-s` 路径和 `tracking_domain` 参数 |
| 输出 JSON 为空 | 没有匹配到埋点请求 | 去掉 `tracking_domain` 先抓全量，再手动筛选 |
