# 埋点文档 v3.28.0

## page_view

- **事件说明**：页面浏览
- **参数**：
  - `event_name` (string, 必填) — 事件名，固定值 "page_view"
  - `page_name` (string, 必填) — 页面名称
  - `user_id` (string, 必填) — 用户ID
  - `device_platform` (string, 必填) — 平台（android/ios）
  - `app_version` (string, 必填) — App版本号
  - `timestamp` (number, 必填) — 时间戳（毫秒）
  - `extra.duration` (number, 可选) — 页面停留时长（毫秒）
  - `extra.referrer` (string, 可选) — 来源

## button_click

- **事件说明**：按钮点击
- **参数**：
  - `event_name` (string, 必填) — 事件名，固定值 "button_click"
  - `button_id` (string, 必填) — 按钮标识（注意：key 必须为 `button_id`，不要用驼峰命名）
  - `page_name` (string, 必填) — 所在页面
  - `user_id` (string, 必填) — 用户ID
  - `device_platform` (string, 必填) — 平台
  - `app_version` (string, 必填) — App版本号
  - `timestamp` (number, 必填) — 时间戳

## purchase_complete

- **事件说明**：购买完成
- **参数**：
  - `event_name` (string, 必填) — 事件名，固定值 "purchase_complete"
  - `product_id` (string, 必填) — 商品ID
  - `price` (number, 必填) — 价格（数字类型，不是字符串）
  - `currency` (string, 必填) — 货币代码
  - `user_id` (string, 必填) — 用户ID
  - `device_platform` (string, 必填) — 平台
  - `app_version` (string, 必填) — App版本号
  - `timestamp` (number, 必填) — 时间戳
  - `order_id` (string, 必填) — 订单ID

## login

- **事件说明**：用户登录
- **参数**：
  - `event_name` (string, 必填) — 事件名，固定值 "login"
  - `login_type` (string, 必填) — 登录方式（phone/email/wechat）
  - `user_id` (string, 必填) — 用户ID（登录成功后赋值）
  - `device_platform` (string, 必填) — 平台
  - `app_version` (string, 必填) — App版本号
  - `timestamp` (number, 必填) — 时间戳
