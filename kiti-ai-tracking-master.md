# Kiti 总埋点文档（全量镜像版）

> 说明：本文件由 `Kiti-总埋点文档.xlsx` 全量抽取生成，作为可检索、可版本化的公共库主文档。
> 生成时间：2026-06-02 17:48:09
> 规则：后续查询优先基于本 MD；新增需求与SPM变更在此文档增量更新，不依赖本地 xlsx。

## 模块索引

- 公共字段
- 技术埋点 - 客户端报活
- 技术埋点-登录流程
- 技术埋点-客户端接口请求
- 支付页面
- 个人页面
- 派对页
- 开播界面
- push
- 资源产销
- 主界面
- 搜索页面
- 游戏列表面板
- 休闲小游戏
- 道具箱
- 支付面板
- 登陆注册
- 账号安全
- 直播间曝光
- 直播间按钮点击
- 邀请码
- 直播间时长
- 游戏原始数据
- PK匹配初始界面
- PK设置面板
- 快捷礼物面板
- 直播间榜单
- 礼物面板
- 工具栏
- 邀请码端内外落地页
- 幸运礼物推广
- 端外观看直播间
- Gold_Rush
- 提现页面
- 我的团队-家族页面
- 家族签到弹窗
- 直播间签到页面
- 我的装扮页面
- 新手任务
- 直播间内展开面板
- 无固定位置弹窗页面
- 充值H5
- 系统消息
- 私聊页面
- 家族榜单
- 家族周榜红包
- 瓜分100K活动页面
- 全站礼物
- 新钱包页面
- 主播日收礼任务

---

## 公共字段

**SPM（识别）**
- 未识别到标准 SPM

**全量行数据（非空行）**

|row|A|B|C|D|E|
|---|---|---|---|---|---|
|2|spm|string|行为事件|spm格式：a.b.c.d|示例：kiti.live.room.room_show|
|3|spm-cnt|string|当前页|a ：业务端，客户端kiti ， web端kiti-web ,服务队kiti-server||
|4|spm-pre1|string|上一个页面的spm|b : 业务模块，如直播live，游戏game，开播streaming，登陆login，技术app，支付pay||
|5|spm-pre2|string|上上一个页面的spm|c ：页面，如主页home，直播间room||
|6|traceId|string|当前日志ID|d : 具体打点，如直播间曝光room_show||
|7|ts|int|1627626387507|||
|8|UA|string|Dalvik/2.1.0 (Linux; U; Android 13; M2101K7BG Build/TP1A.220624.014)|毫秒级，供查询使用，北京时间||
|9|version|string|2.6.0|客户端不传，服务器来写入||
|10|uid|string|当前用户长ID|||
|11|platform|string|Android / iOS|||
|12|lang|string|en/ar|||
|13|deviceId|string|示例：23f7bc1375cca30f5bb6ca273b23c21c6|||
|14|sessionId|string|本次启动APP的唯一ID|||
|15|model|string|iPhone17,2|||
|16|roomId|string||||
|17|country||用户首次安装激活时的国家码|||
|18|net||用户当前网络情况，Wi-Fi/3G/4G/5G……等等|||
|19|ip||当前用户ip|服务端已提供 clientIp||
|20|resolution||客户端分辨率|||
|21|isp||手机卡运营商|||
|22|vendor||手机设备厂商|||
|23|id_num||用户短ID|||

---

## 技术埋点 - 客户端报活

**SPM（识别）**
- `kiti.app.tech.active`

**全量行数据（非空行）**

|row|A|B|C|D|E|F|G|H|I|J|K|L|M|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|2||||||右侧为对应值|action_name对应字段|||||||
|3|打点事件|spm|字段名|字段值|字段含义||first_lauch|lauch_from|launch_from|launch_duration|active_duration|active_spm|active_deeplink|
|4|用户心跳上报事件|kiti.app.tech.active|action_name|1|进入app||1，2|1，2，3，4|1，2，3，4|启动耗时||用户进入页面时的spm|launch_from为3时上报|
|5||||2|定时心跳上报||2||||停留时长|||
|6||||3|用户切后台|||||||用户退出app时的spm||
|7|||字段名|字段值|字段含义||补充说明|||||||
|8|||first_launch|1|本次心跳上报首次启动app|||||||||
|9||||2|本次心跳上报非首次启动app|||||||||
|10|||launch_from|1|点击icon|||||||||
|11||||2|push|||||||||
|12||||3|deeplink||需要记录用户点击deeplink|||||||
|13||||4|后台切前台|||||||||
|14|||launch_duration|数值|启动耗时|||||||||
|15|||active_duration|数值|停留时长|||||||||
|16|||active_spm|spm|当前app页面对应spm|||||||||
|17|||active_deeplink||当launch_from为3时，记录deeplink|||||||||

---

## 技术埋点-登录流程

**SPM（识别）**
- `kiti.app.tech.login`
- `kiti.app.tech.logout`

**全量行数据（非空行）**

|row|A|B|C|D|E|F|G|H|I|
|---|---|---|---|---|---|---|---|---|---|
|2|参考文档：登录登出流程（技术侧）|||||||||
|3||||||action_name对应字段||||
|4|打点事件|spm|字段名|字段值|字段含义|login_type|failure_reason|wating_duration||
|5|登录流程技术埋点|kiti.app.tech.login|action_name|1|登录账号窗口曝光|1，2，4||||
|6||||2|登录账号选择|1，2，4||||
|7||||3|关闭登录账号选择窗口|||||
|8||||4|获取Token成功（包括idToken)|1，2，4||上报从开始获取token到最终结果状态变化对应的耗时||
|9||||5|获取Token失败（包括idToken)|1，2，4|1||上报错误信息和错误码|
|10||||6|密码/验证码登录成功|3||||
|11||||7|登录kiti后台成功|1，2，3，4||上报从开始登录kiti后台到最终结果状态变化对应的耗时||
|12||||8|登录kiti后台失败|1，2，3，4|2，3，4，5||上报错误信息和错误码|
|13||||9|登录腾讯IM成功|1，2，3，4||上报从开始登录腾讯IM到最终结果状态变化对应的耗时||
|14||||10|登录腾讯IM失败|1，2，3，4|||上报错误信息和错误码|
|15||||11|跳转进入首页|1，2，3，4||||
|16||||12|跳转进入注册页面|1，2，3，4||||
|17||||13|登录kiti后台，获取盐值成功|3||||
|18||||14|登录kiti后台，获取盐值失败|3|||上报错误信息和错误码|
|19||||15|登录kiti后台，发送验证码成功|3||||
|20||||16|登录kiti后台，发送验证码失败|3|||上报错误信息和错误码|
|21||||17|登录kiti后台，继续登录成功|1，2，3，4||||
|22||||18|登录kiti后台，继续登录失败|1，2，3，4|||上报错误信息和错误码|
|23||||19|登录kiti后台，token刷新成功|1，2，3，4||||
|24||||20|登录kiti后台，token刷新失败|1，2，3，4|||上报错误信息和错误码|
|25||||21|在app主页登录腾讯IM成功（只有Android有）|1，2，3||上报从开始登录腾讯IM到最终结果状态变化对应的耗时||
|26||||22|在app主页登录腾讯IM失败（只有Android有）|1，2，3|||上报错误信息和错误码|
|27||||23|在进入直播详情页登录腾讯IM成功（只有Android有）|1，2，3||||
|28||||24|在进入直播详情页登录腾讯IM失败（只有Android有）|1，2，3|||上报错误信息和错误码|
|29|||字段名|字段值|字段含义|补充说明||||
|30|||login_type|1|Google登录|登录方式||||
|31||||2|Facebook登录|||||
|32||||3|电话号码登录|||||
|33||||4|Apple登录|||||
|34||||5|VK 登录|||||
|35|||failure_reason|1|网络或google/facebook错误|失败信息记录||||
|36||||2|封禁|||||
|37||||3|登录异常风控|||||
|38||||4|网络问题|||||
|39||||5|服务端错误|||||
|40|||waiting_duration|数值，毫秒|记录成功/失败对应耗时|||||
|41|||errorDesc|具体信息|错误的信息|||||
|42|||errorCode|具体值|错误码|||||
|44||备注：公共字段需要记录基础信息，如OS，device_id，设备型号等||||||||
|49|打点事件|spm|字段名|字段值|字段含义|||||
|50|登出流程技术埋点|kiti.app.tech.logout|action_name|1|正常退出|||||
|51||||2|token身份过期|||||
|52||||3|im被单点登录挤掉|||||
|53||||4|im身份过期|||||
|54||||5|账号注销|||||
|55||||6|腾讯 sdk 退出登录失败|||||

---

## 技术埋点-客户端接口请求

**SPM（识别）**
- `kiti.app.tech.http`

**全量行数据（非空行）**

|row|A|B|C|D|E|
|---|---|---|---|---|---|
|1|打点事件|spm|字段名|字段值|字段含义|
|2|所有接口在客户端的请求|kiti.app.tech.http|url|具体url / "/outer/hot/mixList"（建立监控表时正则查询）|请求的时候上报|
|3|||isSuccess|true/false|成功传true；失败传false|
|4|||errorMsg|错误的信息||
|5|||errorCode|错误码||
|6|||serverTraceId|服务端接口返回的traceId|新服务会返回，旧的服务可能没有|

---

## 支付页面

**SPM（识别）**
- `kiti.payment.recharge.paynow`

**全量行数据（非空行）**

|row|A|B|C|D|E|F|G|H|I|J|
|---|---|---|---|---|---|---|---|---|---|---|
|1|埋点-游戏币（一期）||||||||||
|2|277 - 首充新人礼包优惠|https://www.figma.com/design/qL3TUU8odHQqmq4fohQQRl/yao?node-id=3433-2466&p=f&t=21GOjB4TnY5nIepV-0|||||||||
|3||||||右侧为对应值|action_name对应字段||||
|4|打点事件|spm|字段名|字段值|字段含义||tab|payment_method|suggest_price|first_recharge|
|5|支付页面|kiti.payment.recharge.paynow|action_name|1|界面曝光||1，2|||0，1|
|6||||2|点击/滑动进入金币tab||||||
|7||||3|点击/滑动进入游戏币tab||||||
|8||||4|支付渠道点击|||pay_type的值|||
|9||||5|支付档位点击||||0.99，4.99,9.99等等||
|10||||6|点击PayNow|||pay_type的值|0.99，4.99,9.99等等|0，1|
|11||||7|二次确认弹窗曝光||||||
|12||||8|“恭喜获得新人首充礼包”弹窗曝光||||||
|13||||9|二次确认弹窗 - 点击confirm||||||
|14||||10|二次确认弹窗 - 点击cancel||||||
|15||||11|“恭喜获得新人首充礼包”弹窗 - 点击confirm||||||
|16||||12|游戏币tab - 点击二级tab - 宝箱||||||
|17||||13|游戏币tab - 点击二级tab - record||||||
|18||||14|游戏币tab - 点击提示banner||||||
|19||||15|游戏币tab - 点击提示banner后-规则入口曝光||||||
|20||||16|游戏币tab - 点击go to play||||||
|21||||17|游戏币tab - 点击全部领取||||||
|22||||18|点击亏损大R充值送游戏币活动||||||
|23||||19|点击/滑动进入points tab||||||
|27|附带信息||字段名|字段值|字段含义||||||
|28|||tab|1|金币|action为1发生时对应的tab位置|||||
|29||||2|游戏币||||||
|30|||payment_method|复用现已有pay_type值|上报具体对应支付渠道|action为4，6时上报对应值|||||
|31|||suggest_price|0.99，4.99，9.99等等|上报用户点击具体档位|action为5，6时上报对应值|||||
|32|||first_recharge|0 - 非首充优惠 / 1 - 首充优惠|上报是否符合首充优惠|action为1，6时上报该字段|||||
|33|||is_extra_recharge_show|0 - 不曝光 / 1 - 曝光|是否曝光亏损大R充值送游戏币活动|当action为1/6时，上报|||||

---

## 个人页面

**SPM（识别）**
- `kiti.home.homepage.me`

**全量行数据（非空行）**

|row|A|B|C|D|E|F|
|---|---|---|---|---|---|---|
|2|打点事件|spm|字段名|字段值|字段含义|上报时机|
|3|个人页|kiti.home.homepage.me|action_name|1|界面曝光||
|4||||2|点击充值||
|5||||3|曝光invite&earn|invite入口的曝光|
|6||||4|点击invite&earn|invite入口的点击|
|7||||5|点击我的团队||
|8||||6|曝光礼物包裹||
|9||||7|点击礼物包裹||
|10||||8|点击我的装扮||
|11||||9|新人礼包弹窗曝光||
|12||||10|新人礼包弹窗点击-Join||
|13||||11|家族拉新游戏币弹窗曝光||
|14||||12|家族拉新游戏币弹窗点击||
|15||||13|签到领奖红色气泡-曝光（家族长发红包）||
|16||||14|签到领奖红色气泡-点击（家族长发红包）||
|17||||15|签到领奖黄色气泡-曝光||
|18||||16|签到领奖黄色气泡-点击||
|19||||17|wallet曝光||
|20||||18|wallet点击||
|21||||19|今日收益曝光||
|22||||20|今日收益点击||
|23||||21|coin deaier曝光||
|24||||22|coin deaier点击||
|25||||23|曝光我的团队||
|26|||invite_earn|active|红点出现|当action为3/4时，上报该字段信息|
|27||||inactive|无红点||
|28|||my_team|active|红点出现|当action为1//5/23时，上报该字段信息|
|29||||inactive|无红点||
|30|||gift_package|active|红点出现|当action为6/7时，上报该字段信息|
|31||||inactive|无红点||

---

## 派对页

**SPM（识别）**
- `kiti.home.homepage.party`

**全量行数据（非空行）**

|row|A|B|C|D|E|F|G|
|---|---|---|---|---|---|---|---|
|3|打点事件|spm|字段名|字段值|字段含义||party_tab|
|4|派对页|kiti.home.homepage.party|action|1|派对主页面曝光|右侧为对应值|1，2，3|
|5||||2|点击进入直播间||1，2，3|
|6||||3|点击“去热门看看吧”||1|
|7||||4|页面向上滑动（手指往下）（停止滑动时上报）|||
|8||||5|页面向下滑动（手机往上）（停止滑动时上报）|||
|9||||6|点击follow tab|||
|10||||7|点击all tab|||
|11||||8|点击搜索（放大镜）|||
|12||||9|下拉刷新（刷新加载完成时上报）||2|
|13||||10|搜索结果展示||3|
|15|附带信息||party_tab|1|关注列表页|||
|16||||2|all列表页|||
|17||||3|搜索页|||

---

## 开播界面

**SPM（识别）**
- `kiti.live.golive.setting`

**全量行数据（非空行）**

|row|A|B|C|D|E|F|G|H|
|---|---|---|---|---|---|---|---|---|
|3|打点事件|spm|字段名|字段值|字段含义||live_type|room_seats|
|4|开播界面|kiti.live.golive.setting|action_name|1|进入开播界面|右侧为对应值|||
|5||||2|点击“add a title to live”||||
|6||||3|点击beauty区域||||
|7||||4|点击flip区域||||
|8||||5|点击“同意用户开播协议”勾选按钮||||
|9||||6|点击go live||1，2，3|live_type为2/3时上报|
|10||||7|点击“单人房”||||
|11||||8|点击“多人视频房”||||
|12||||9|点击“多人语音房”||||
|13||||10|点击右上角或者左滑关闭退出||||
|15|附带信息||live_type|1|单人房|点击go live按钮时上报|||
|16||||2|多人视频房||||
|17||||3|多人语音房||||
|18|||room_seats|数值|房间设置人数|当live_type为2/3时上报|||

---

## push

**SPM（识别）**
- `kiti.app.push.dispatch`
- `kiti.app.push.arrive`
- `kiti.app.push.click`
- `kiti.app.floating.popular_anchor_recommend`

**全量行数据（非空行）**

|row|A|B|C|D|E|F|G|
|---|---|---|---|---|---|---|---|
|1|PUSH服务端表无公共字段|||||||
|3|打点事件|spm|字段名|字段值|字段含义|备注||
|4|push下发事件（服务端）|kiti.app.push.dispatch|uid_list|[100100100,2222,333]|push下发对应的uid|||
|5|||action||点击后对应跳转deeplink|||
|6|||page||跳转页面类型|||
|7|||seq_id||每条push下发唯一id|||
|8|||push_id||业务push对应id|||
|9|||push_type|1|苹果推送|||
|10||||2|google fcm推送|||
|11||||3|极光推送|||
|12||||4|后续新增小米/oppo/华为等等|||
|13|||show_type|1|带图片|||
|14||||2|不带图片|||
|15|||msg_type(产品定义的push类型）|1|定时用户push|||
|16||||2|分享直播间push|||
|17||||3|运营后台配置push|||
|18||||4|能陪我聊聊天吗|新用户推荐push1-第一天晚上22点|拉取本区域当前热门且非关注的异性top10 / 主播随机挑选1位（top10根据首页直播广场推荐逻辑计算）|
|19||||5|距离你近的主播|新用户推荐push2-第一天晚上22点|拉取距离用户距离30km内的非关注的异性top10主播随机挑选1位（top10根据首页直播广场推 / 一第二天中午12点— 荐逻辑计算），兜底是本区域当前热门且非关注的top10主播随机挑选1位|
|20||||6|区域主播正在直播中|新用户推荐push3-第二天晚上22点|拉取异国且非关注的异性top10主播随机挑选1位（top10根据首页直播广场推荐逻辑计算）|
|21||||7|知道吗我在等你|新用户召回push|针对注册7天内的用户，如用户在对应主播直播间送过礼，则主播开播时系统会以主播名义给新用户发送召回push|
|22||||8|给你发送了连麦申请|热门主播推荐push1||
|23||||9|等你很久了|强行为主播推荐push||
|24||||10|真人粉丝|真人粉丝通知||
|25||||11|签约主播召回|||
|26||||12|低活用户召回|||
|27||||13|付费流失用户召回|||
|28||||14|系统消息|||
|29||||15|金币领取提醒|||
|30||||16|Gold_Rush活动通知|||
|31||||17|团队金库-成员收到家族长分配奖励消息|||
|32||||18|团队金库-队长定时收到消息|||
|33||||19|麦上返利开始|||
|34||||20|赏金任务|||
|35||||21|新用户任务push|||
|36||||22|家族红包|||
|37||||23|签到提醒|||
|38||||24|家族周榜红包结束提醒|||
|39||||25|家族周榜红包领取提醒|||
|42|下列 PUSH客户端打点均放在extra字段中|||||||
|44|打点事件|spm|字段名|字段值|字段含义|||
|45|push到达事件（客户端）|kiti.app.push.arrive|action||点击后对应跳转deeplink|服务端下发||
|46|||page||跳转页面类型|服务端下发|统一路由定义|
|47|||seq_id||每条push下发唯一id|服务端下发||
|48|||push_id||业务push对应id|服务端下发||
|49|||jpush_id||极光消息ID|||
|50|||push_type|1|苹果推送|服务端下发||
|51||||2|google fcm推送|||
|52||||3|极光推送|||
|53||||4|后续新增小米/oppo/华为等等|||
|54|||show_type|1|带图片|服务端下发||
|55||||2|不带图片|||
|56|||active_type|1|前台报活状态时push到达|||
|57||||2|非前台报活状态时push到达|||
|58|||current_spm|xxx.xxx.xxx.xxx|active_type为1时用户停留页面|待实现||
|59|||msg_type(产品定义的push类型）|1|定时用户push|服务端下发||
|60||||2|分享直播间push|||
|61||||3|运营后台配置push|||
|62||||4|能陪我聊聊天吗|新用户推荐push1-第一天晚上22点|拉取本区域当前热门且非关注的异性top10 / 主播随机挑选1位（top10根据首页直播广场推荐逻辑计算）|
|63||||5|距离你近的主播|新用户推荐push2-第一天晚上22点|拉取距离用户距离30km内的非关注的异性top10主播随机挑选1位（top10根据首页直播广场推 / 一第二天中午12点— 荐逻辑计算），兜底是本区域当前热门且非关注的top10主播随机挑选1位|
|64||||6|区域主播正在直播中|新用户推荐push3-第二天晚上22点|拉取异国且非关注的异性top10主播随机挑选1位（top10根据首页直播广场推荐逻辑计算）|
|65||||7|知道吗我在等你|新用户召回push|针对注册7天内的用户，如用户在对应主播直播间送过礼，则主播开播时系统会以主播名义给新用户发送召回push|
|66||||8|给你发送了连麦申请|热门主播推荐push1||
|67||||9|等你很久了|强行为主播推荐push||
|68||||10|真人粉丝|真人粉丝通知||
|69||||11|签约主播召回|||
|70||||12|低活用户召回|||
|71||||13|付费流失用户召回|||
|72||||14|系统消息|||
|73||||15|金币领取提醒|||
|74||||16|Gold_Rush活动通知|||
|75||||17|团队金库-成员收到家族长分配奖励消息|||
|76||||18|团队金库-队长定时收到消息|||
|77||||19|麦上返利开始|||
|78||||20|赏金任务|||
|79||||21|新用户任务push|||
|80||||22|家族红包|||
|81||||23|签到提醒|||
|82||||24|家族周榜红包结束提醒|||
|83||||25|家族周榜红包领取提醒|||
|85|打点事件|spm|字段名|字段值|字段含义|||
|86|push点击事件（客户端）|kiti.app.push.click|action||点击后对应跳转deeplink|||
|87|||page||跳转页面类型|||
|88|||seq_id||每条push下发唯一id|||
|89|||push_id||业务push对应id|||
|90|||push_type|1|苹果推送|||
|91||||2|google fcm推送|||
|92||||3|极光推送|||
|93||||4|后续新增小米/oppo/华为等等|||
|94|||show_type|1|带图片|||
|95||||2|不带图片|||
|96|||active_type|1|前台报活状态时push到达|||
|97||||2|非前台报活状态时push到达|||
|98|||current_spm|xxx.xxx.xxx.xxx|active_type为1时用户停留页面|||
|99|||msg_type(产品定义的push类型）|1|定时用户push|||
|100||||2|分享直播间push|||
|101||||3|运营后台配置push|||
|102||||4|能陪我聊聊天吗|新用户推荐push1-第一天晚上22点|拉取本区域当前热门且非关注的异性top10 / 主播随机挑选1位（top10根据首页直播广场推荐逻辑计算）|
|103||||5|距离你近的主播|新用户推荐push2-第一天晚上22点|拉取距离用户距离30km内的非关注的异性top10主播随机挑选1位（top10根据首页直播广场推 / 一第二天中午12点— 荐逻辑计算），兜底是本区域当前热门且非关注的top10主播随机挑选1位|
|104||||6|区域主播正在直播中|新用户推荐push3-第二天晚上22点|拉取异国且非关注的异性top10主播随机挑选1位（top10根据首页直播广场推荐逻辑计算）|
|105||||7|知道吗我在等你|新用户召回push|针对注册7天内的用户，如用户在对应主播直播间送过礼，则主播开播时系统会以主播名义给新用户发送召回push|
|106||||8|给你发送了连麦申请|热门主播推荐push1||
|107||||9|等你很久了|强行为主播推荐push||
|108||||10|真人粉丝|真人粉丝通知||
|109||||11|签约主播召回|||
|110||||12|低活用户召回|||
|111||||13|付费流失用户召回|||
|112||||14|系统消息|||
|113||||15|金币领取提醒|||
|114||||16|Gold_Rush活动通知|||
|115||||17|团队金库-成员收到家族长分配奖励消息|||
|116||||18|团队金库-队长定时收到消息|||
|117||||19|麦上返利开始|||
|118||||20|赏金任务|||
|119||||21|新用户任务push|||
|120||||22|家族红包|||
|121||||23|签到提醒|||
|122||||24|家族周榜红包结束提醒|||
|123||||25|家族周榜红包领取提醒|||
|126|打点事件|spm|字段名|字段含义及枚举|具体页面|补充||
|127|热门非关注主播推荐悬浮窗|kiti.app.floating.popular_anchor_recommend|action_name|'click' - 点击悬浮窗内容||||
|128||||'show' - 悬浮窗曝光||||
|129||||'getSuccess' - 数据获取成功||||

---

## 资源产销

**SPM（识别）**
- `kiti.app.resource.change`

**全量行数据（非空行）**

|row|A|B|C|D|E|F|G|H|I|J|K|L|M|N|O|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|3|||打点事件|spm|字段名|字段含义及枚举|sub_resource_type|change_type|reason|room_id|game_id|before_resource_amt|change_resource_amt|after_resource_amt|business_id|
|4|||资源产销相关事件|kiti.app.resource.change|resource_type|1-货币|1|1，2|1,2,3,4,5,6,7,8,9|||||||
|5|||||||2|1，2|6,7,8,9|||||||
|6|||||sub_resource_type|1- 金币||||||||||
|7||||||2- 游戏币||||||||||
|8|||||change_type|1- add(增加) / 2- subtract(减少)||||||||||
|9|||||reason|1- 直播间送礼 / 2- 直播间充值 / 3- me页面充值 / 4- 聊天页面充值 / 5- 聊天页面送礼 / 6- 游戏内充值 / 7- 游戏内使用 / 8- 游戏内获得 / 9- 活动获得||||||||||
|10|||||room_id|直播间ID(当reason为1，2时上报)||||||||||
|11|||||game_id|游戏ID(当reason为6，7，8时上报)||||||||||
|12|||||before_resource_amt|变化前物品数量||||||||||
|13|||||change_resource_amt|当前变化数量||||||||||
|14|||||after_resource_amt|变化后物品数量||||||||||
|15|||||business_id|业务ID(充值，送礼，使用)||||||||||

---

## 主界面

**SPM（识别）**
- `kiti.homepage.home.main`

**全量行数据（非空行）**

|row|A|B|C|D|E|
|---|---|---|---|---|---|
|1||打点时间|需求产品|具体需求|打点人|
|2|1.0.2|20250701|李一航|【策略PRD】直播广场推荐 & 封面热力值计算|Barton|
|3||20250923|Alicia|http://18.166.53.89/zentao/story-view-254.html|Barton|
|4||20251104|alicia|T288 邀请码增加触发 & 调整奖励发放方式||
|5|打点事件|spm|字段名|字段含义及枚举|具体页面|
|6|用户进入主界面后，曝光/点击行为|kiti.homepage.home.main|tab|当前页面所有打点，都需要上报是在对应哪个tab下 / 1. popular / 2. follow||
|7|||sub_tab|当前页面所有打点，都需要上报是在对应哪个子tab下 / 值为en, ar,tr||
|8|||languag_selection|pupular下，用户当前选择语言码对应的UI界面：en, ar,tr||
|9|||action_name|1. display（进入界面并展示）||
|10||||2. sub_tab_click（子tab点击）sub_tab 需要填id，值为：en, ar,tr||
|11||||4. banner_show （banner展示）||
|12||||5. banner_slide （手动滑动banner）||
|13||||6. banner_auto_slide （banner自动滑动时上报）||
|14||||7. banner_click（点击banner）||
|15||||8. search （点击搜索按钮）||
|16||||9 room_cover_show（直播间封面展示，首次进入，用户停止滑动，刷新下发时上报）||
|17||||10. room_cover_click（直播间封面点击）||
|18||||11. live （点击底部左下角按钮live）||
|19||||12. match （点击左下角第二个按钮match）||
|20||||13. golive（点击底部中间开播按钮）||
|21||||14. message（点击右下角第二个按钮message）||
|22||||15.me（点击右下角按钮me）||
|23||||16. swipe_up （向上滑动）||
|24||||17. swipe_down （向下滑动）||
|25||||18.tab_click (点击顶部tab按钮)，为tabId，值为follow，popular||
|26||||19. refresh（下拉刷新）||
|27||||以下为数值类型||
|28||||20 - 游戏币弹窗曝光 - 游戏引导||
|29||||21 - 点击弹窗跳转 - 游戏引导||
|30||||22 - 点击关闭弹窗- 游戏引导||
|31||||23 - 游戏币弹窗曝光 - 充值引导||
|32||||24 - 点击弹窗跳转 - 充值引导||
|33||||25 - 点击关闭弹窗- 充值引导||
|34||||26- invite&earn 弹窗曝光||
|35||||27 -点击go now - invite&earn弹窗||
|36||||28 -点击弹窗关闭 - invite&earn弹窗||
|37||||29 - “您的首充礼包装扮已失效，开通svip享更多特殊装扮与尊贵特权”弹窗曝光||
|38||||30 - “您的首充礼包装扮已失效，开通svip享更多特殊装扮与尊贵特权”弹窗 - 点击GotoSVIP||
|39||||31 - “您的首充礼包装扮已失效，开通svip享更多特殊装扮与尊贵特权”弹窗 - 点击cancel||
|40|||游戏大奖横幅放&红包雨埋点|32- 横幅曝光||
|41||||33- 横幅点击||
|42|||新游戏币发放弹窗需求|34 - 宝箱提示弹窗||
|43||||35 - 新游戏币发放弹窗曝光，同步上报弹窗类型||
|44||||36 - 新游戏币发放弹窗点击，同步上报弹窗类型||
|45|||game_coin_type|游戏币发放弹窗类型，值为lock/unlock||
|46|||noti_banner_game|当action为32/33时，上报对应的游戏，greedyking/yummypro/fishingstar……||
|47|||noti_banner_id|当action为32/33时，每条横幅对应一个id，如A横幅下发给100个人，则这100个人收到的横幅id相同||
|48|||position|当action为10-room_cover_click时，上报点击封面绝对位置：1，2，3，4……||
|49|||room_id|||
|50|||room_type|当action为10-room_cover_click时，用户点击的直播间对应的类型 / 1. NORMAL / 2. PK / 3. AUDIO||
|51|||online_users_num|当action为10-room_cover_click时，上面点击直播间的在线人数||
|52|||message_reddot|上报具体数值，0，1，2，3||
|53|||me_reddot|上报具体数值，0，1，2，3||

---

## 搜索页面

**SPM（识别）**
- `kiti.homepage.home.search`

**全量行数据（非空行）**

|row|A|B|C|D|
|---|---|---|---|---|
|4|打点事件|spm|字段名|字段含义及枚举|
|5|用户进入搜索面后，曝光/点击行为|kiti.homepage.home.search|is_result|当action为4时，上报页面是否有搜索结果内容 / 0. 无结果 / 1. 有结果|
|6|||action_uid|当action为5，6，7，8时，上报用户操作对应结果的uid|
|7|||search_entrance|当有任何action时，上报用户进入搜索页面的入口 / 1. main / 2. party|
|8|||action_name|1. display（进入默认界面并展示）|
|9||||2. 提交搜索关键词|
|10||||3. 空白输入结果展示（please enter friend nickname)|
|11||||4. 搜索结果页展示|
|12||||5. 搜索结果点击关注按钮|
|13||||6. 搜索结果点击头像并进入直播间|
|14||||7. 搜索结果点击头像并进入profilt页|
|15||||8. 搜索结果点击message按钮|
|16||||9. 点击cancel按钮|
|17||||10. 点击“see more”|
|18||||11. 点击清楚历史记录icon|
|19||||12. 确认清除弹窗曝光|
|20||||13. 确认清除弹窗点击-comfirm|
|21||||14. 确认清除弹窗点击-cancel|

---

## 游戏列表面板

**SPM（识别）**
- `kiti.game.entrance.action`

**全量行数据（非空行）**

|row|A|B|C|D|E|
|---|---|---|---|---|---|
|1|0|||||
|4|打点事件|spm|字段名|字段含义及枚举|具体页面|
|5|游戏列表曝光/点击/互动相关事件|kiti.game.entrance.action|action_name|/ 1- panel_show (游戏入口面板曝光） / 2- game_icon_click（点击进入游戏） / 3- game_exit（关闭/退出游戏，回到面板/主界面） / 4- game_start（完成加载，进入游戏） / 5- loading_fail（游戏加载失败） / 6. game_loading_start/game_loding_start（开始加载游戏） / 7. game_close（用户加载完成前提前退出游戏） / 8. gambling_click（用户点击娱乐游戏子tab） / 9. casual_click（用户点击休闲游戏子tab） / 10. game_apply_request_show（嘉宾侧用户申请开启游戏弹窗曝光） / 11. game_apply_request（嘉宾侧用户申请开启游戏弹窗-点击确认） / 12. game_apply_received（房主/队长侧收到开启游戏申请弹窗曝光） / 13. game_apply_reject（房主/队长侧收到开启游戏申请弹窗-点击拒绝） / 14. 家族入口点击 （上报14这个数值，同步上报family_banner_type） / 15. 瓜分100K入口点击 / 16.banner点击||
|6|||global_banner_type|/ 在action为1时，上报所有banner的类型如： aaa,bbb,ccc,ddd / 在action为16时，上报点击的banner对应的类型||
|7|||family_entrance|当action为1时，上报以下值 / 0. 无家族入口 / 1. 有家族入口||
|8|||family_banner_type|当action为14时，上报具体的banner类型 / / 1. 通用 - common / 2. 未加入家族 - unjoined family / 3. 加入家族且有效 joined family valid / 4. 加入家族且成员无效 joined family unvalid count||
|9|||game_type|当action为1/2/3/4/5/6/7 时上报以下值 / 1. gambling 概率游戏 / 2. casual 休闲游戏||
|10|||entrance_type|/ 当action_name为1时，上报以下值 / 1. liveroom （直播间） / 2. me（me页面） /||
|11|||user_type|当action_name为1/2/3/4/5/6/7/8/9时上报 / 1 - 房主 / 2 - 队长 / 3 - 其他||
|12|||gaming_status|当action_name为3/4/5/6/7用户游戏状态 / 0 - 参与用户（玩家） / 1 - 观众（游客） / 2 - 房主/队长（主持人）||
|13|||start_type|action为2/4/6判断用户是否首次打开游戏 / 1. is_first / 2. not_first||
|14|||room_type|与直播间埋点一致，上报具体room_type字符串 / 1- normal（普通直播房） / 2- voice_room（语音房） / 3- pk （普通） / 4 - team_pk( 团战pk） / 5. party_voice - 多人语音房 / 6. party_video - 多人视频房 / 7 - family_video (永续房)||
|15|||loading_type|action为2/3/4/5/6时，上报以下对应信息 / 1. 没有命中离线包 / 2. 离线包版本不对 / 3. 命中离线包且加载||
|16|||game_id|当action_name为2/3/4/5/6/10/11/12/13时，上报具体的game_id||
|17|||game_name|当action_name为2/3/4/5/6/10/11/12/13时，上报具体的game_name||
|18|||game_duration|当action_name为3时，上报游戏时长||
|19|||loading_duration|当action_name为4/5时，上报对应action跟action_name为2的时间间隔，单位ms||

---

## 休闲小游戏

**SPM（识别）**
- `kiti.game.casual.setting`
- `kiti.game.casual.playing`

**全量行数据（非空行）**

|row|A|B|C|D|
|---|---|---|---|---|
|1|所有休闲小游戏相关打点均在此sheet提供||||
|5|休闲小游戏招募页面|kiti.game.casual.setting|game_id|上报休闲游戏id|
|6|||game_name|上报休闲游戏名称|
|7|||room_type|与直播间埋点一致，上报具体room_type字符串 / 1- normal（普通直播房） / 2- voice_room（语音房） / 3- pk （普通） / 4 - team_pk( 团战pk） / 5. party_voice - 多人语音房 / 6. party_video - 多人视频房 / 7 - family_video (永续房)|
|10|||action_name|/ 1 - 邀请页面曝光 / 2 - 规则按钮点击 / 3 - 缩小按钮点击 / 4-8仅队长/房主具有 / 4 - 设置按钮点击 / 5 - 关闭按钮点击并确认 / 6 - 开始游戏按钮点击 / 7 - 踢人按钮点击并确认 / 8 - 邀请更多按钮点击 / 9 - 放大按钮点击 / 10/11仅参与用户具有 / 10 - 加入按钮点击 / 11 - 退出按钮点击|
|17|||user_type|1 - 房主 / 2 - 队长 / 3 - 其他|
|18|||game_player_uid|当action=6时，上报全部参与用户短id，格式为[1,2,3]，队长/房主短id放在第一位|
|19|||kicked_user_id|当action=7时，上报被踢用户短id|
|23|休闲小游戏游戏中页面|kiti.game.casual.playing|game_id|上报休闲游戏id|
|24|||game_name|上报休闲游戏名称|
|25|||room_type|与直播间埋点一致，上报具体room_type字符串 / 1- normal（普通直播房） / 2- voice_room（语音房） / 3- pk （普通） / 4 - team_pk( 团战pk） / 5. party_voice - 多人语音房 / 6. party_video - 多人视频房 / 7 - family_video (永续房)|
|28|||action_name|1 - 游戏页面曝光 / 2 - 缩小按钮点击 / 3 - 音量按钮点击 / 4/5仅在参与用户中可用 / 4 - 关闭游戏按钮点击并确认 / 5 - 规则按钮点击 / 6 - 小窗放大按钮点击 / 7 - 游戏对局开始 / 8 - 游戏对局结束（不记录房主主动结束） / 9 - back按钮点击|
|35|||gaming_status|用户游戏状态 / 0 - 参与用户（玩家） / 1 - 观众（游客） / 2 - 房主/队长（主持人）|
|36|||game_duration|当action_name=8时，上报本局游戏时长|

---

## 道具箱

**SPM（识别）**
- `kiti.game.gambling.toolbox`
- `kiti.game.gambling.card`
- `kiti.game.gambling.game_coin_task`

**全量行数据（非空行）**

|row|A|B|C|D|E|
|---|---|---|---|---|---|
|3|打点事件|spm|字段名|字段含义及枚举|具体页面|
|4|概率游戏道具箱|kiti.game.gambling.toolbox|game_id|当action为4时，上报对应游戏id||
|5|||game_name|当action为4时，上报对应游戏名称||
|6|||card_type|action为4/5/6时，上报用户使用的卡类型 / / 1 - 破产卡 / 2 - 膨胀卡 / 3- 保底卡/好运卡 / 4- 召唤大鱼卡 / 5- 冻结卡 / /||
|9|||action_name|/ 1 - 道具箱入口点击（左上角） / 2 - 点击“规则” 按钮 / 3 - 点击顶部go文案 / 4 - 顶部各个卡tab点击（同步上报card_type信息） / 5 - 点击“使用”按钮（同步上报card_type信息） / 6- 点击”获取“按钮（同步上报card_type信息） /||
|19|打点事件|spm|字段名|字段含义及枚举|具体页面|
|20|概率游戏道具卡|kiti.game.gambling.card|card_type|action为1/2/3/4/5/6/7/8时，上报用户使用的卡类型 / / 1 - 破产卡 / 2 - 膨胀卡 / 3- 保底卡//好运卡 / 4- 召唤大鱼卡 / 5- 冻结卡 / /||
|23|||pre_ask_type|action为道具卡询问使用前置弹窗类型5/6时，上报对应询问类型 / / 1. big_win / 2. mega_win / 3.super_win / 4. tips||
|24|||win_amount|当action为5/6且pre_ask_type为1/2/3时，上报具体数值||
|25|||action_name|/ 1 - 道具卡弹窗曝光 / 2 - 道具卡弹窗点击“使用” 按钮 / 3 - 道具卡弹窗点击“取消” 按钮 / 4 - 道具卡弹窗点击“获取”按钮 / 5 - 道具卡询问使用前置弹窗曝光 / 6 - 道具卡询问使用前置弹窗点击“use”按钮 / 7 - 大鱼卡/冻结卡 - 曝光 / 8 - 大鱼卡/冻结卡 - 点击||
|37|打点事件|spm|字段名|字段含义及枚举|具体页面|
|38|游戏币流水任务|kiti.game.gambling.game_coin_task|action_name|1. 宝箱点击 / 2. 宝箱弹窗曝光 / 3. 宝箱弹窗-点击领取 / 4. 关闭宝箱弹窗||
|39|||game_id|action_name上报时，上报对应的游戏id||

---

## 支付面板

**SPM（识别）**
- `kiti.pay.entrance.action`

**全量行数据（非空行）**

|row|A|B|C|D|E|F|
|---|---|---|---|---|---|---|
|4|打点事件|spm|字段名|字段含义及枚举|上报时机/备注|具体页面|
|5|支付入口曝光点击相关事件|kiti.pay.entrance.action|action_name|1- panel_show (支付入口面板曝光） / 2- confrim_recharge（点击充值） / 3- panel_close（关闭/退出充值面板，回到上一个界面） / 4- payment_channel_click（点击选择支付渠道） / 5 - extra_recharge_click_go （点击亏损大R充值送游戏币活动）|||
|6|||entrance_type|/ 当action_name为1时，上报以下值 / 1. liveroom_gift （直播间普通送礼入口） / 2. liveroom_quick_gift（直播间快速送礼入口） / 3. me_recharge（me页面点击recharge入口） / 4. im（im入口点击送礼icon触发） / 5. game（小游戏入口） / 6. bind_invite（新人邀请码绑定页面） / 7. game_coin_alert（游戏币活动弹窗） / 8.svip(svip活动页)|||
|7|||channel_type|当action_name为2/4时，上报点击的具体渠道（确定下是否用渠道枚举值）|||
|8|||amount_selection|当action为2时，上报用户选择的充值金额|||
|9|||icon_selection|当action为2时，上报用户选择的充值金币数量|||
|10|||balance|当action_name为1时，上报用户当前展示余额|||
|11|||first_recharge|当action_name为1，3时，上报以下数据 / 0 - 非首充优惠 / 1 - 首充优惠|上报是否符合首充优惠||
|12|||is_extra_recharge_show|当action_name为1/2时，上报是否曝光亏损大R充值送游戏币活动 / 0 - 不曝光 / 1 - 曝光|||

---

## 登陆注册

**SPM（识别）**
- `kiti.login.register.type`

**全量行数据（非空行）**

|row|A|B|C|D|
|---|---|---|---|---|
|3|打点事件|行为id|字段名|字段含义及枚举|
|4|用户登陆/注册渠道选择|kiti.login.register.type|action_name|有曝光/点击行为时，上报以下数据 / / 1 - register_type_show（注册渠道选择野页面曝光） / 2 - register_type_click（点击具体渠道） / 3 - privacy_policy_select (勾选隐私政策） / 4 - privacy_policy_cancel（取消勾选隐私政策） / 5 - language_select（点击左上角语言下拉弹窗） / 6 - login_show（登陆页面曝光） / 7 - continue_loging( 点击continue_login） / 8 - other_login（点击other_login） / 9 - UA_PP_show（用户协议与隐私政策弹窗曝光） / 10- UA_PP_confrim（确认勾选用户隐私政策） / 11 - UA_PP_cancel（点击用户协议隐私弹窗的取消按钮） / 12 - basic_info_show（基础信息设置页面曝光） / 13 - basic_info_confirm （基础信息页面点击确认） / 14 - 登录成功（包含腾讯im，自动登录等） / 15 - 登录失败（包含腾讯im，自动登录等） / 16 - 用户行为登录成功 / 17 - 用户行为登录失败|
|6|||language|action为2/7时，上报用户左上角选择语言码 / / 1 - en / 2 - ar / 3. - tr / 4. - ru|
|7|||register_type|当action为2/7/12/13/16/17时，上报用户选择的具体渠道 / / / 1 - phone（普通直播房） / 2 - facebook（语音房） / 3 - google （im） / 4 - apple / 5 - vk|
|8|||invitation_code|当action为2/7时，上报具体邀请码|
|9|||userSig|用户身份凭证|
|10|||scene|登录场景；当action_name为14/15时，上报该数据|
|11|||errorCode|错误码；当action_name为15时，上报该数据|
|12|||errorDesc|错误描述；当action_name为15时，上报该数据|
|13|||loginCostTime|登录耗时；当action为14时，上报该数据|

---

## 账号安全

**SPM（识别）**
- `kiti.login.account.info_setting`

**全量行数据（非空行）**

|row|A|B|C|D|
|---|---|---|---|---|
|3|打点事件|行为id|字段名|字段含义及枚举|
|4|||setting_page_type|1. account_security / 2. password_set / 3. phone_verifi / 4. basic_info|
|5|用户账号安全/设置选择|kiti.login.account.info_setting|action_name|有曝光/点击行为时，上报以下数据 / / 1 - info_show（页面曝光，无论从哪个上级页面进入当前页面就上报一次） / / 以下action 2-9，为setting_page_type为1对应的action / 2 - info_click（点击具体按钮/绑定渠道） / 3 - change_confirm（确认更改弹窗展示） / 4 - cancel_change （点击更改弹窗cancel） / 5 - release_connect（点击更改弹窗解绑） / 6 - release_successful（解绑成功toast） / 7 - release_fail (解绑失败：你指绑定了一种xxxxx） / 8 - connect_successful( 绑定成功） / 9 - connect_fail（绑定失败） / / 在setting_page_type为2时 / 10 - finish（点击完成设置密码） / / 在setting_page_type为3时 / 11 - verifi_send（点击发送验证码） / 12 - phone_confirm（点击确认验证码）|
|7|||connection_type|当action为2/3/4/5/6/7/8时，上报用户点击的（或者关联的）具体按钮/渠道 / / 1- password / 2- delete_account / 3 - phone / 4- email / 5 - google / 6- facebook / 7 - instagram / 8 - snapchat / 9 - apple /|

---

## 直播间曝光

**SPM（识别）**
- `kiti.live.room.room_show`

**全量行数据（非空行）**

|row|A|B|C|D|E|F|
|---|---|---|---|---|---|---|
|1|版本记录|打点时间|需求产品|具体需求||打点人|
|2|1.0.1|20250617|Laura|154直播间优化埋点需求||Barton|
|3|1.0.2|20250923|Alicia|http://18.166.53.89/zentao/story-view-254.html||Barton|
|4||20251104|Alicia|T288 邀请码增加触发 & 调整奖励发放方式||Barton|
|5|打点事件|spm|字段名|字段含义及枚举||具体页面|
|6|用户在直播间内曝光按钮|kiti.live.room.room_show|entrance_type|"preview" ///从预览页进入 / "popular" /// 热门tab / "follow" /// 关注 / "swipe_up" /// 直播间内上下滑动 - 前一个 / "swipe_down" /// 直播间内上下滑动 - 下一个 / "jump" /// 跳转到指定房间 / "6"/"other" /// 路由进入 / "party_popular" /// party热门tab / "party_follow" /// party关注 / "miniPush" /// 小窗前跳 / "miniPop" /// 小窗后跳|||
|7|||user_type|1 - anchor 主播 / 2 - audience 观众|||
|8|||room_type|1- normal_live（普通直播房） / 2- voice_room（语音房） / 3- pk （im） / 4 - team_pk(团战pk)|||
|9||||5. party_voice - 多人语音房|||
|10||||6. party_video - 多人视频房|||
|11||||7 - family_video (永续房)|||
|12|||action_name|有以下组件/按钮/事件曝光触发时，上报对应值 / / 1- anchor_avatar（主播头像） / 2- follow_btn（关注按钮） / 3- top3_audience（TOP3观众头像） / 4- audience_list（观众列表） / 5- daily_rank（主播日榜入口） / 6- user_avatar（公屏用户头像） / 7- user_nickname（公屏用户昵称） / 8- speak_btn（发言按钮） / 9- mic_btn（上麦按钮） / 10- more_btn（更多按钮） / 11- game_entrance（游戏入口） / 12- quick_gift_btn（快速送礼按钮） / 13- gift_btn（礼物按钮） / 14- pk_btn（PK按钮） / 15- room_type_switch（房间类型切换） / 16. pk_start（pk界面启动） / 18.teammate_join(我方有队友加入） / 19. enemy_join( 对方有队友加入） / 20. invite_teammate_join panel（邀请队友面板曝光） / 21. kick_out_panel (踢出团战窗口） / 22. end_pk_panel（结束pk弹窗曝光） / 23. team_pk_again（再次发起团战窗口） / 24. follow_icon_highlight （未关注主播-关注按钮高亮） / 25. anchor_follow_guide （主播引导关注弹窗曝光） / 26. anchor_poke_（主播戳-弹窗曝光） / 27. anchor_follow_card（底部关注卡片曝光） / 28. gift_send_guide（新用户送礼引导弹窗卡片曝光） / 29. swipe_guide（直播间上下滑引导） / 30. new_user_welcome（公屏欢迎曝光） / 31. quick_speech（快速发言曝光） / 32. quick_speech_disappear_after speech (发言后快速发言消失） / 33. quick_speech_disappear_after re-entry (进入直播间后快速发言消失） /|||
|13||||1. 曝光（新曝光打点，进入页面时上报）|同时上报room_type||
|14||||2. 邀请上麦弹窗引导曝光|||
|15||||3. 关播弹窗曝光|||
|16||||4. 用户上麦曝光（任意一个麦位有用户上麦位）||同时上报mic_location，mic_user_id字段|
|17||||5. 用户下麦曝光（任意一个麦位有用户下麦位）|||
|18||||6. 主播界面/用户界面 - 等待人数列表曝光|||
|19||||7. 主播界面 - 选择上麦样式列表曝光|||
|20||||8. 用户界面 - 已被主播移出上麦等待列表弹窗曝光|||
|21||||9. 主播侧 - 控制麦位功能弹窗曝光|||
|22||||10. 邀请用户 - 锁麦/解锁麦位 弹窗曝光|||
|23||||11. 邀请用户上麦弹窗曝光|||
|24||||12. 用户被邀请上麦弹窗曝光|||
|25||||13. 确认要和用户断开链接弹窗曝光|||
|26||||14. 用户界面嘉宾侧 - 被主播选中提示文案曝光|||
|27||||15. 用户界面 嘉宾侧 - 确认断开连麦弹窗曝光|||
|28||||16- invite&earn 弹窗曝光|||
|29||||17 -点击go now - invite&earn弹窗|||
|30||||18 -点击弹窗关闭 - invite&earn弹窗|||
|31||||19 - 首充弹窗曝光|||
|32||||20 - 礼包内容曝光 （首充弹窗曝光时上报第一次，后续切换礼包tab后再上报）|该action发生的同时上报gift_package_type||
|33||||21 - 二次确认弹窗曝光|||
|34||||22 - “恭喜获得新人首充礼包” 弹窗曝光|||
|35||||23 - “开通svip享更多特殊装扮与尊贵特权” 弹窗曝光|||
|36||||24 - 游戏横幅曝光|||
|37||||25 - 红包雨效果曝光|||
|38||||26 - 红包游戏币领取弹窗曝光|||
|39||||27 - 永续房团队资料卡曝光|||
|40||||28 - combo按钮曝光|||
|41||||29 - 签到按钮曝光|||
|42||||30 - 返利按钮曝光|||
|43||||31 - 小喇叭播报文案曝光|||
|44||||32 - 返利横幅-GO按钮曝光|||
|45||||33.返利气泡曝光|||
|46||||34.新手任务按钮曝光|||
|47||||35.新手引导完成曝光|||
|48||||36.麦位邀请弹窗曝光|||
|49||||37.返利开始弹窗曝光|||
|50||||38.团队资料卡麦上返利加成比例曝光|||
|51||||39.通用公屏消息曝光|||
|52||||40.踢人下麦按钮曝光|||
|53||||41.加入家族按钮曝光|||
|54||||42.百万/十万游戏币中奖横幅曝光；同时上报prizeCode字段|||
|55||||43. 签到领奖 - 游戏入口红色气泡曝光-家族长发了红包|||
|56||||44. 签到领奖 - 游戏入口黄色气泡曝光-家族长没有发红包|||
|57||||45. 主播拉新引导弹窗|||
|58||||46.单条翻译按钮曝光|||
|59||||47. 瓜分100K横幅曝光|||
|60||||48.全站礼物横幅曝光|||
|61||||49.全站礼物红包曝光|||
|62||||50.主播日收礼任务入口曝光|||
|69|||prizeCode|十万/百万中奖横幅具体类型，值为millionaire/hundred_k|||
|70|||horn_id|播报文案ID action_name = 31时上报|||
|71|||noti_banner_game|当action为24时，上报对应的游戏，greedyking/yummypro/fishingstar……|||
|72|||noti_banner_id|当action为24时，每条横幅对应一个id，如A横幅下发给100个人，则这100个人收到的横幅id相同|||
|73|||game_coin_package_type|当action为25时，上报用户获取的游戏币数量，100/200/……/等等|||
|74|||game_coin_amount||暂时无法在打开红包前知道游戏币数量(12.30)||
|75|||room_level|永续房上报 / 3 - 金 / 2 - 银 / 1 - 铜|||
|76|||gift_package_type|action_name为20时上报 - 1/2/3. 对应礼包1/2/3|||
|77|||pk_battle_id|pk唯一id，当action为16/17/18/19/20/21/22时，上报该id|||
|78|||is_followed|用户进入直播间时，主播头像按钮曝的同时，进行判断；0-没关注，1-已关注|||
|79|||room_type_switch_before|当直播间切换类型，即action_name为15时，上报切换前的具体房间类型 / 1. normal / 2. voice_room / 3. pk|||
|80|||public_screen_avatar|用户公屏区域曝光按钮6时，上报对应公屏用户头像；|||
|81|||public_screen_nickname|用户公屏区域曝光按钮7时，上报对应公屏用户昵称；|||
|82|||public_screen_uid|用户公屏区域曝光按钮7时，上报对应公屏用户uid|||
|83|||pk_user_id|action_name为16.pk_starts时，上报pk对方数据|||
|84|||pk_kiti_id|action_name为16.pk_starts时，上报pk对方数据|||
|85|||pk_user_name|action_name为16.pk_starts时，上报pk对方数据|||
|86|||teammate_user_id|action_name为18时，上报pk队友数据|||
|87|||teammate_kiti_id|action_name为18时，上报pk队友数据|||
|88|||teammate_user_name|action_name为18时，上报pk队友数据|||
|89|||enemy_user_id|action_name为19时，上报pk敌方数据|||
|90|||enemy_kiti_id|action_name为19时，上报pk敌方数据|||
|91|||enemy_user_name|action_name为19时，上报pk敌方数据|||
|92|||mic_user_id|action_name的值为4/5，即用户上下麦曝光时，上报对应行为的user_id|||
|93|||avatar_frame_id|头像框id|我的装扮埋点||
|94|||badge_id|勋章id; "aaa,bbb,ccc,ddd"|||
|95|||vehicle_id|座驾id|||
|96|||chat_bubble_id|聊天框id|||
|97|||entrance_banner_id|进场横幅id|||
|98|||room_backdrop_id|房间背景id|||
|99|||video_border|视频边框id|||
|100|||routing_type|路由进入类型，如：新人任务，团队页面等|||
|101|||general_screen_content|通用公屏点击的内容 action_name = 39时上报内容类型 / 麦上返利-seat_rebate_need_seat_count_notify / 新人任务-new_user_task_reminder|||

---

## 直播间按钮点击

**SPM（识别）**
- `kiti.live.room.room_click`

**全量行数据（非空行）**

|row|A|B|C|D|E|
|---|---|---|---|---|---|
|1|版本记录|打点时间|需求产品|具体需求|打点人|
|2|1.0.1|20250617|Laura|154直播间优化埋点需求|@Botton|
|3|打点事件|spm|字段名|字段含义及枚举|具体页面|
|4|用户在直播间内点击按钮|kiti.live.room.room_click|room_ID|直播间id||
|5|||user_type|1 - anchor 主播 / 2 - audience 观众||
|6|||room_type|1- normal（普通直播房） / 2- voice_room（语音房） / 3- pk （普通） / 4 - team_pk( 团战pk） / 5. party_voice - 多人语音房 / 6. party_video - 多人视频房 / 7 - family_video (永续房)||
|9|||entrance_type|"preview" ///从预览页进入 / "popular" /// 热门tab / "follow" /// 关注 / "swipe_up" /// 直播间内上下滑动 - 前一个 / "swipe_down" /// 直播间内上下滑动 - 下一个 / "jump" /// 跳转到指定房间 / "6"/"other" /// 路由进入 / "party_popular" /// party热门tab / "party_follow" /// party关注 / "miniPush" /// 小窗前跳 / "miniPop" /// 小窗后跳||
|10|||room_owner_uid|直播间房主uid||
|11|||action_name|有点击/滑动行为时，上报以下对应值 / / 1- anchor_avatar（主播头像） / 2 - follow_btn（关注按钮） / 3 - top3_audience（TOP3观众头像） / 4 - audience_list（观众列表） / 5 - daily_rank（主播日榜入口） / 6 - user_avatar（公屏用户头像） / 7- user_nickname（公屏用户昵称） / 8 - speak_btn（发言按钮） / 9 - mic_btn（上麦按钮） / 10 - more_btn（更多按钮） / 11- game_entrance（游戏入口） / 12- quick_gift_btn（快速送礼按钮） / 13 - gift_btn（礼物按钮） / 14 - pk_btn（PK按钮） / 15 - report_btn(举报按钮) / 16 - share_btn(分享按钮) / 17 - swipe_up （向上滑动，右图上箭头） / 18 - swipe_down （向下滑动，右图下箭头） / 19 - swipe_left（向左滑动，进入清屏播放模式） / 20 - swipe_right（向右滑动，退出清屏播放模式） / 21 - close （关闭直播间，右上角按钮） / 22 - os_close （android左/右边缘滑动返回上级菜单，iOS左边缘滑动，返回上级菜单） / / 23. pk_seat_avatar（点击座位头像） / 24. one_more_pk(点击再来一场） / 25. mic_close（主播点击对方主播闭麦） / 26. pk_user_profile_show(点击展示pk对方主播资料卡） / 27. pk_user_follow（点击关注pk对方主播） / / 28. invite_pk_teammate（邀请pk队员） / 29. kick_out_confirm（踢人） / 30. kick_out_cancel (取消踢人） / 34. end_PK（点击结束pk） / 35. cancel_end_PK（点击取消结束） / 36. one_more_team_pk_invite_confirm (邀请再次团战） / 37. one_more_team_pk_invite_cancel （取消再次团战） / update: / 38. cancel_invitation；用户点击取消邀请按钮 / 39. accept_invitation；用户点击接受邀请按钮 / 40. reject_invitation；用户点击拒绝邀请按钮 / / 43.time_out_invitation; 邀请弹窗超时||
|12||||44. 新人首充礼包弹窗 - 点击充值|同步上报gift_package_type|
|13||||45. 新人首充礼包弹窗 - 点击关闭||
|14||||46. 二次确认弹窗 - 点击confirm||
|15||||47. 二次确认弹窗 - 点击cancel||
|16||||48. “恭喜获得新人首充礼包” 弹窗 - 点击confirm||
|17||||49 - “开通svip享更多特殊装扮与尊贵特权” 弹窗 - 点击GotoSVIP||
|18||||50 - “开通svip享更多特殊装扮与尊贵特权” - 点击cancel||
|19||||51- 游戏横幅曝光-更正，应该叫“游戏横幅点击”||
|20||||52 - 红包雨效果点击||
|21||||53 - 红包游戏币领取弹窗点击||
|22||||54 - 房主半屏头像点击||
|23||||55 - 我的团队入口点击||
|24||||56 - combo按钮曝光||
|25||||57 - banned_voice_confirm禁止发言||
|26||||58 - banned_voice_cancel取消禁止发言||
|27||||59 - 签到按钮点击||
|28||||60 - 返利按钮点击||
|29||||61 - 小喇叭播报文案点击||
|30||||62 - 返利横幅-GO按钮点击||
|31||||63. 返利气泡点击||
|32||||64.通用公屏按钮点击||
|33||||65.直播间点赞||
|34||||66.麦位邀请弹窗-邀请用户点击||
|35||||67.麦位邀请弹窗-切换麦位点击||
|36||||68.返利开始弹窗-GO按钮点击||
|37||||69.团队资料卡麦上返利加成比例点击||
|38||||70.非返利状态公屏消息点击||
|39||||70.踢人下麦按钮点击并确认||
|40||||71.加入家族按钮点击||
|41||||72.用户侧滑清屏操作打点||
|42||||73.用户手动清屏操作打点||
|43||||74.用户侧滑恢复打点||
|44||||75.用户点击手动恢复打点||
|45||||76.百万/十万游戏币中奖横幅点击，同时上报prizeCode字段||
|46||||77. 签到领奖 - 游戏入口红色气泡曝光-家族长发了红包||
|47||||78. 签到领奖 - 游戏入口黄色气泡曝光-家族长没有发红包||
|48||||79. 主播拉新引导弹窗 - 点击分享（share now )||
|49||||80. 主播拉新引导弹窗 - 点击关闭||
|50||||81. 主播拉新引导弹窗 - 勾选“不再提醒”||
|51||||82. 主播拉新引导弹窗 - 反选“不再提醒”||
|52||||83. 单条翻译按钮点击||
|53||||84. 瓜分100K横幅点击||
|54||||85.全站礼物横幅点击||
|55||||86.全站礼物红包点击||
|56||||87.主播日收礼任务入口点击||
|63|||prizeCode|十万/百万中奖横幅具体类型，值为millionaire/hundred_k||
|64|||pk_battle_id|pk唯一id，当room_type为3时，上报该id||
|65|||public_screen_avatar|用户点击公屏区域按钮6时，上报对应公屏用户头像||
|66|||public_screen_nickname|用户点击公屏区域按钮6或者7时，上报对应公屏用户昵称||
|67|||public_screen_uid|用户公屏区域点击按钮6或者7时，上报对应公屏用户uid||
|68|||teammate_user_id|action_name为28/29时，上报pk队友数据||
|69|||teammate_kiti_id|action_name为28/29时，上报pk队友数据||
|70|||teammate_user_name|action_name为28/29时，上报pk队友数据||
|71|||team_pk_again_time|再次团战邀请时，上报对应时间选项：5/10/20||
|72|||team_pk_user_id|action_name为36时，上报pk队友数据||
|73|||team_pk_kiti_id|action_name为36时，上报pk队友数据||
|74|||team_pk_user_name|action_name为36时，上报pk队友数据||
|75|||panel_name|当action为38到42时，上报该字段与对应弹窗名称 / / 1. pk_invitation 1v1发起邀请弹窗 / 2. pk_team_invitation 团战发起邀请弹窗 / 3. pk_team_start_apply 团战开始弹窗 / 4.pk_team_member_invite 邀请队员弹窗||
|76|||inviter_user_name|action为39/40时，上报用户点击邀请pk的用户对应的kiti 用户名||
|77|||end_reason|34时，上报结束原因||
|78|||inviter_user_id|action为39/40时，上报用户点击邀请pk的用户对应的kiti id||
|79|||gift_package_type|action_name为44时上报 - 1/2/3. 对应礼包1/2/3||
|80|||general_screen_content|通用公屏点击的内容 action_name = 64时上报内容类型 / 麦上返利-seat_rebate_need_seat_count_notify / 新人任务-new_user_task_reminder||
|81|||kicked_mic_user_id|当action为70时上报被踢用户的长id||
|82|||message|当actiion为83时上报具体文本内容||
|83|||translation_text|当actiion为83时上报翻译后文本内容，翻译失败上报"failed"||

---

## 邀请码

**SPM（识别）**
- `kiti.invite.activity.entry`

**全量行数据（非空行）**

|row|A|B|C|D|E|F|
|---|---|---|---|---|---|---|
|1|打点事件|spm|字段名|字段值|字段含义|上报时机|
|2|邀请码入口|kiti.invite.activity.entry|action_name|1|邀请码悬浮礼物入口曝光|前端打|
|3||||2|邀请码悬浮礼物入口点击|前端打|
|4||||3|邀请码悬浮礼物入口关闭|客户端打|
|5|||invite_earn|active|红点出现|当action为1/2时，上报该字段信息|
|6||||inactive_default|无红点-默认页面||
|7||||inactive_flow|无红点-有返利流水||
|8|||src|home|home页|当action为1/2/3时，上报该字段信息|
|9||||live|直播间||

---

## 直播间时长

**SPM（识别）**
- 未识别到标准 SPM

**全量行数据（非空行）**

|row|A|B|C|D|
|---|---|---|---|---|
|1|服务端直接上报数据||||
|2|以下数据均在用户退出直播间时上报||||
|3|公共字段|字段值|说明|备注|
|4|event_id|10001|服务端上报直播间停留时长事件id||
|5|ctime||服务端记录中国时间||
|6|ts||时间戳||
|7|uid||用户uid，短id||
|8|country||用户国家码||
|10|extra_info||||
|11|room_id||直播间id||
|12|room_owner_uid||直播间房主uid（如果是房主本人在房，则等同于uid字段数据）||
|13|user_type|1.主播|||
|14||2.观众|||
|15||3.嘉宾|用户在在除了普通直播之外，其他房间作为嘉宾参与直播||
|16|room_type|1. 普通直播|房间类型||
|17||2.连麦|||
|18||3.pk|||
|19||4.团战pk|||
|20||5.多人语音房|||
|21||6.多人视频房|||
|22|room_country||直播间房主国家码||
|23|entrance_time||用户进入直播间时间，格式为yyyy-mm-dd hh:mm:ss||
|24|exit_time||用户退出直播间时间，格式为yyyy-mm-dd hh:mm:ss||
|25|duration||用户在直播间停留时长，单位为秒||
|26|pk_battle_id||如果room_type为3/4，上报对应PK唯一id，否则为空||
|27|partner_uid||如果room_type为2，5，6，上报其他参与者uid，格式为[1,2,3]，否则为空|只需上报退出房间时，房间当时的id|
|28|teammate_uid||如果room_type为4，上报与房主同一队的pk队友uid，格式为[1,2,3]，否则为空||
|29|competitor_uid||如果room_type为4，上报与房主对抗的主播uid||
|30|enemy_uid||如果room_type为4，上报与房主对抗队的pk队友uid，格式为[1,2,3]，否则为空||

---

## 游戏原始数据

**SPM（识别）**
- 未识别到标准 SPM

**全量行数据（非空行）**

|row|A|B|C|
|---|---|---|---|
|1|服务端直接上报数据|||
|2|以下数据均在用户退出直播间时上报|||
|3|公共字段|字段值|说明|
|4|event_id|10201|服务端上报游戏数据|
|5|ctime||服务端记录中国时间|
|6|ts||时间戳|
|7|uid||用户uid，长id|
|8|country||用户国家码|
|10|游戏业务字段|||
|11|order_id|||
|12|app_id|||
|13|ss_token|||
|14|action_event|||
|15|amount|||
|16|game_channel|||
|17|currency_diff|||
|18|diff_msg|||
|19|game_id|||
|20|liver_id|||
|21|game_round_id|||
|22|room_id|||
|23|app_channel|||
|24|change_time_at|||
|25|msg_type|||
|26|msg_record|||
|27|currency_type|||
|28|cur_balance|||
|29|extend|||

---

## PK匹配初始界面

**SPM（识别）**
- `kiti.live.room.pk_panel`

**全量行数据（非空行）**

|row|A|B|C|D|
|---|---|---|---|---|
|4|打点事件|spm|字段名|字段含义及枚举|
|5|PK匹配设置面板互动行为|kiti.live.room.pk_panel|action_name|1.display (PK面板曝光）|
|6||||2.area_click（点击所属区域按钮）|
|7||||3.following_click（点击 Following按钮）|
|8||||4.question_click（点击问号按钮）|
|9||||5.random_pk_click（点击随机PK按钮）|
|10||||6.list_invite_click（点击区域/following列表下的invite pk按钮）|
|11||||7. search（点击搜索icon）|
|12||||8. search_invite_pk（点击搜索结果界面下的invite pk按钮）|
|13||||9. search_cancel (点击cancel区域，停止搜索功能回到主界面）|
|14||||10. pk_setting（点击pk设置）|
|15||||11. 1v1_pk( 点击选中1v1 pk）|
|16||||12. team_pk（点击选中团战pk）|
|17|||pk_list|area/following/list； / 用户点击random_pk_click，list_invite_click，search_invite_pk时，上报用户对应选中的pk tab|
|18|||pk_area|global/ar/tr ； / 用户点击random_pk_click，list_invite_click时，上报对应区域数据 / 客户端（通过服务端返回字段判断：EN代表global，AR代表ar，TR代表tr）|
|19|||pk_user_name|用户点击list_invite_click，search_invite_pk时，上报用户点击邀请pk的用户对应的kiti 用户名|
|20|||pk_user_id|用户点击list_invite_click，search_invite_pk时，上报用户点击邀请pk的用户对应的kiti id|
|21|||pk_type|用户点击list_invite_click，search_invite_pk时，上报pk类型选择 / 1.1v1 / 2. team|

---

## PK设置面板

**SPM（识别）**
- `kiti.live.room.pk_setting_panel`

**全量行数据（非空行）**

|row|A|B|C|D|
|---|---|---|---|---|
|3|打点事件|spm|字段名|字段含义及枚举|
|4|PK面板设置界面|kiti.live.room.pk_setting_panel|action_name|1. 1v1|
|5||||2. team|
|6||||3.select_time|
|9||||6. confirm|
|10||||7. cancel|
|11|||time_type|当点击3的时候传递选择时间的type 的int值,后台返回的数值， 2->5min， 3->10min 4->20min, 5->1min|

---

## 快捷礼物面板

**SPM（识别）**
- `kiti.live.room.room_quick_panel`

**全量行数据（非空行）**

|row|A|B|C|D|E|
|---|---|---|---|---|---|
|1|版本记录|打点时间|需求产品|具体需求|打点人|
|2|1.0.1|20250617|Laura|154直播间优化埋点需求|@Botton|
|3|打点事件|行为id|字段名|字段含义及枚举|具体页面|
|4|用户在直播间内曝光/点击快捷面板|kiti.live.room.room_quick_panel|room_ID|直播间id||
|5|||user_type|1 - anchor 主播 / 2 - audience 观众|快捷礼物仅 观众 有的功能|
|6|||room_type|1- normal_live（普通直播房） / 2- voice_room（语音房） / 3- pk （im） / 4. team_pk（团战PK）|视频/语音 是不同的房间类型 / PK 连线 等等是玩法 两者不是一个纬度 / 目前此次打点|
|7||||5. 多人语音||
|8||||6. 多人视频房||
|9|||first_recharge_type|0 - 没有新人首充标志； / 1 - 有新人首充限时优惠||
|10|||action_name|有曝光/点击行为时，上报以下数据 / / 1 - quick_gift_show（提示面板曝光） / 2 - no_remind（点击不再提醒） / 3 - send_gift（点击赠送） / 4 - click_to_close（点击非面板区域，关闭面板）||

---

## 直播间榜单

**SPM（识别）**
- `kiti.live.room.room_ranking`

**全量行数据（非空行）**

|row|A|B|C|D|E|
|---|---|---|---|---|---|
|1|版本记录|打点时间|需求产品|具体需求|打点人|
|2|1.0.1|20250617|Laura|154直播间优化埋点需求|@Botton|
|3|打点事件|spm|字段名|字段含义及枚举|具体页面实例|
|4|直播间榜单|kiti.live.room.room_ranking|room_ID|直播间id||
|5|||user_type|1 - anchor 主播 / 2 - audience 观众||
|6|||room_type|1- normal_live（普通直播房） / 2- voice_room（语音房） / 3- pk （im） / 4. team_pk（团战PK）||
|7||||5. party_voice - 多人语音房||
|8||||6. party_video - 多人视频房||
|9|||rank_type|1 - viewers / 2 - leaderboard||
|10|||action_name|1 - show（曝光） / 2 - click（点击） / 3- close （关闭） / 4 - click_to_close（点击非面板区域，关闭面板）||

---

## 礼物面板

**SPM（识别）**
- `kiti.live.room.room_gift_panel`

**全量行数据（非空行）**

|row|A|B|C|D|E|
|---|---|---|---|---|---|
|1|版本记录|打点时间|需求产品|具体需求|打点人|
|2|1.0.1|20250617|Laura|154直播间优化埋点需求|@Botton|
|3|打点事件|spm|字段名|字段含义及枚举|具体页面实例|
|4|直播间礼物面板|kiti.live.room.room_gift_panel|room_ID|直播间id||
|5|||user_type|1 - anchor 主播 / 2 - audience 观众||
|6|||room_type|1- normal_live（普通直播房） / 2- voice_room（语音房） / 3- pk （im） / 4. team_pk（团战PK） / 5. party_voice - 多人语音房 / 6. party_video - 多人视频房||
|9|||action_name|1 - show （曝光） / 2 - click （点击） / 3 - roll （滑动） / 4 - click_to_close（点击非面板区域，关闭面板）||
|10|||roll_location|当action_name为3时，上报最低部停留在第几行礼物 / 如1，2，3||
|11|||click_area|用户点击面板区域时，即action_name为2，上报对应按钮 / 1 - gift / 2 - send / 3 - 1 / 4 - 10 / 5 - 99 / 6 - 199 / 7 - 999 / 8 - balance（左下角余额icon） / 9 - 礼物包裹记录按钮 / 10- 全麦按钮||
|12|||gift_id|click_area为1/2，即点击面板礼物区域或者send按钮时，上报对应id||
|13|||number_of_gifts_send|click_area为1/2，即点击send按钮时，上报具体数量||
|14|||gift_send_side|当room_type为pk时，上报该字段信息 / 1.same（给直播间本方送礼） / 2. opposite （给对面送礼）||
|15|||pk_user_id|click_area为2.send时，上报pk对方数据||
|16|||pk_kiti_id|click_area为2.send时，上报pk对方数据||
|17|||pk_user_name|click_area为2.send时，上报pk对方数据||
|18|||gift_package_type|当action_name为1/2时，且面板有礼物包裹入口时，上报以下数据 / 1 - 有红点 / 2 - 无红点||

---

## 工具栏

**SPM（识别）**
- `kiti.live.room.room_tool_bar`

**全量行数据（非空行）**

|row|A|B|C|D|E|
|---|---|---|---|---|---|
|1|版本记录|打点时间|需求产品|具体需求|打点人|
|2|1.0.1|20250617|Laura|154直播间优化埋点需求|@Botton|
|3|打点事件|spm|字段名|字段含义及枚举|具体页面|
|4|用户在直播间内点击按钮|kiti.live.room.room_tool_bar|room_ID|直播间id||
|5|||user_type|1 - anchor 主播 / 2 - audience 观众||
|6|||room_type|1- normal_live（普通直播房） / 2- voice_room（语音房） / 3- pk （im） / 4- team_pk（团战PK）||
|7||||5. party_voice - 多人语音房||
|8||||6. party_video - 多人视频房||
|9||||7. family_video (永续房)||
|10|||action_name|1 - show （曝光） / 2 - click （点击）||
|11|||action_button|action_name为 2，有点击行为时，上报以下对应值 / / 1 - flip / 2 - microphone / 3 - camera / 4 - mangenment / 5 - quality / 6 - share / 7 - beauty / 8 - report / 9 - homepage ( 点击主界面） / 10 -click_to_close（点击非面板区域，关闭面板） / 11 - translation（暂不上线） /||

---

## 邀请码端内外落地页

**SPM（识别）**
- `kiti.web.invite.invite_friends_page`
- `kiti.web.invite.download_landing_page`

**全量行数据（非空行）**

|row|A|B|C|D|
|---|---|---|---|---|
|1|日期|需求|需求产品|打点设计|
|2|45965|T288|Alicia|barton|
|5||spm|字段名|字段含义及枚举|
|6|邀请码端内落地页|kiti.web.invite.invite_friends_page|action_name|1 . 进入活动页面曝光 / 2 . 点击continue inviting/inite_now&earn / 3 . 点击复制邀请码 / 4 . 点击check_the_details / 5 . 点击领取奖励 / 6. 领取提醒弹窗曝光 / 7 . 领取提醒弹窗确认 / 8 . 奖励记录按钮点击 / 9 . 奖励记录子页面曝光 / 10 . 规则Rules按钮点击 / 11 . 规则Rules页面曝光|
|7||||12 . 海报页面与分享面板曝光|
|8||||13 . 海报页面分享面板点击copy按钮（同步上报poster_type信息）|
|9||||14 . 海报页面分享面板点击下载（同步上报poster_type信息）|
|10||||15 . 海报页面分享面板点击渠道分享拉起app / （同步上报poster_type信息，share_channel信息）|
|11|||show_type|full_screen / half_screen / 上报web页面的展示是半屏或者全屏|
|12|||poster_type|action为13/14/15时上报 / 1. 招募页 / 2. 福利页 / 3. 家族页|
|13|||share_channel|action为15时上报 / 1. whatsapp / 2. tiktok / 3. X / 4. instagram / 5. facebook / 6. youtube / 7. telegram / 8. more按钮 / 9. vk / 10. ok|
|14|||button|action为2时，上报具体的按钮名称|
|15|||Today_rewards|上报对应值|
|16|||Total_rewards|上报对应值|
|17|||url|上报用户访问的页面url|
|37||spm|字段名|字段含义及枚举|
|38|邀请码端外复制落地页|kiti.web.invite.download_landing_page|action_name|1 . 进入页面曝光 / 2 . 点击复制邀请码 / 3 . 点击claim now / 4 . 点击start streaming&earn / 5. 点击 join it （家族页）|
|39|||page_type|1 . 福利页 / 2 . 招募页 / 3. 家族页|
|40|||url|上报用户访问的页面url|

---

## 幸运礼物推广

**SPM（识别）**
- `kiti.web.gift.lucky_gift_promotion`

**全量行数据（非空行）**

|row|A|B|C|D|E|
|---|---|---|---|---|---|
|3|打点事件|spm|字段名|字段含义及枚举|具体页面实例|
|4|幸运推广活动|kiti.web.gift.lucky_gift_promotion|action_name|1 - show（进入活动页面曝光） / 2 - click_lottoly（点击立即抽奖） / 3- close （点击关闭） / 4- win（抽奖成功曝光） / 5 -lose（抽奖失败曝光） / 6. rule （点击规则入口） / 7- record （点击记录） / 8- lottoly_button_gray （抽奖按钮变灰）||
|5|||rest_number_of_draw|用户当天剩余几次抽奖，上报数字||
|6|||result|上报用户中奖结果，sorry/1 coin/10coin/100coin等等||

---

## 端外观看直播间

**SPM（识别）**
- `kiti.web.live.share`

**全量行数据（非空行）**

|row|A|B|C|D|E|
|---|---|---|---|---|---|
|4||打点事件|spm|字段名|字段含义及枚举|
|5||端外观看直播间|kiti.web.live.share|h5_scene|1 - 普通直播页面曝光 / 2 - PK直播页面曝光 / 3 - 直播结束页面曝光 / 4 - 礼包弹窗曝光 / 5 - 连麦弹窗曝光 / 6 - 5分钟观看界面曝光(可以上报ation_name = 5或者null) / 7 - 网络异常场景曝光（能报action 5）|
|6||||action_name|1 - 发言按钮点击 / 2 - 头像点击 / 3 - 礼包点击 / 4 - 关注按钮点击 / 5 - “在Kiti中打开”点击 / 6 - 结束页房间跳转点击 / 7 - “前去围观”点击 / 8 - 礼包弹窗“马上领取”点击 / 9 - 礼包弹窗“关闭”点击 / 10 - 连麦弹窗“接受”点击 / 11 - 连麦弹窗“拒绝”点击 / 12 - 超时关闭 / 13 - 直播开始按钮点击|

---

## Gold_Rush

**SPM（识别）**
- `kiti.web.gold_rush.home`

**全量行数据（非空行）**

|row|A|B|C|D|
|---|---|---|---|---|
|2|打点事件|spm|字段名|字段含义及枚举|
|3|gold_rush活动主页面|kiti.web.gold_rush.home|action_name|1 - 进入活动页面曝光（同时上报page_type，user_type信息） / 2 - 点击左上角退出页面or主动侧滑退出页面 / 3- 点击规则页面问号 / 4- 点击游戏icon跳转（同时上报game_id） / 5 -点击团队报名|
|4|||page_type|当action_name为1时，上报该字段，判断页面状态 / 1. 活动未开始 / 2. 活动进行中 / 3. 活动结束|
|5|||game_id|当action_name为4时，上报对应游戏id|
|6|||user_type|当action_name为1时，上报该字段，判断用户身份 / 1. 家族成员 / 2. 非家族成员|

---

## 提现页面

**SPM（识别）**
- `kiti.home.recharge.main`
- `kiti.home.recharge.withdrawal_inquiry`
- `kiti.home.recharge.anchor_withdrawal_management`

**全量行数据（非空行）**

|row|A|B|C|D|E|F|
|---|---|---|---|---|---|---|
|4|打点事件|spm|字段名|字段含义及枚举|具体页面|上报时机|
|5|用户在积分余额页面 / 内点击按钮|kiti.home.recharge.main|user_type|1 - 普通用户||产生下述任意行为时上报|
|6||||2 - 普通主播||产生下述任意行为时上报|
|7||||3 - 签约主播||产生下述任意行为时上报|
|8||||4 - 币商||产生下述任意行为时上报|
|9|||is_union_leader|0 - 非工会长||产生下述任意行为时上报|
|10||||1 - 工会长||产生下述任意行为时上报|
|11|||is_coin_merchant|0 - 非币商|||
|12||||1 - 币商|||
|13|||action_name|1 - 提现页面曝光|||
|14||||2 - 兑换金币按钮点击|||
|15||||3 - 提现按钮点击|||
|16||||4 - 提现查询按钮点击|||
|17||||5 - 数据中心按钮点击|||
|18||||6 - 主播提现管理与记录按钮点击|||
|19|||points_balance|该用户积分余额具体值|||
|25|用户在提现记录页面 / 内点击按钮|kiti.home.recharge.withdrawal_inquiry|action_name|1 - 提现记录详情页面曝光|||
|26||||2 - 撤销按钮点击|||
|27|||serial_number|订单号||当action_name=2时上报|
|28|||withdrawn_points|提现积分数额||当action_name=2时上报|
|29|||withdrawal_status|订单状态||当action_name=2时上报|
|32|用户在主播提现管理 / 与记录页面点击按钮|kiti.home.recharge.anchor_withdrawal_management|action_name|1 - 主播提现管理与记录页面曝光|||
|33||||2 - 确认收款按钮点击-是|||
|34||||3 - 确认收款按钮点击-否|||
|35|||serial_number|订单号||当action_name=2/3时上报|
|36|||withdrawn_points|提现积分数额||当action_name=2/3时上报|

---

## 我的团队-家族页面

**SPM（识别）**
- 未识别到标准 SPM

**全量行数据（非空行）**

|row|A|B|C|D|E|
|---|---|---|---|---|---|
|1|数据-家族拉新|||||
|3|打点事件|spm|字段注释|字段名|字段含义及枚举|
|4|我的团队界面|/ kiti.web.team.team_setting_panel|操作入口|source|1 - me界面 / 2 - 直播间|
|5|||用户类型|user_type|1 - 队长 / 2 - 队员|
|6|||子场景|sub_type|1 - 团队成员 / 2 - 团队金库 / 3 - 活动列表|
|7|||房间等级|room_level|3 - 金 / 2 - 银 / 1 - 铜|
|8||||award_type|button_click为24/25时上报 / 1. 道具卡 / 2. 游戏币 / 3. 百万卡 / 4. 十万卡|
|9||||share_channel|button_click为32时上报 / 1. whatsapp / 2. tiktok / 3. X / 4. instagram / 5. facebook / 6. youtube / 7. telegram / 8. more按钮 / 9. vk / 10. ok|
|10|||按钮点击/曝光|button_click|0 - 团队名称修改 (user_type = 1 上报) / 1 - 今日房间信息 / 2 - 团队规则页面 / 3 - 进房 (source = 1上报) / 16 - 修改团队头像 (user_type = 1 上报) / --sub_type = 1 / 4 - 我的返利 / 5 - 邀请好友 / 6 - 累计返利 / 7 - 今日返利 / 8 - 申请列表 (user_type = 1 上报) / 17 - 签到任务 / / --sub_type = 2 / 9 - 奖励明细 / 10 - 分配明细 / 11 - 我的奖励 / 12 - 团队金库说明 / 13 - 游戏币分配 (user_type = 1 上报) / 14 - 金币分配 (user_type = 1 上报) / / --sub_type = 3 / 15 - 活动点击|
|11|||||16. 页面曝光|
|12|||||17. invite_好友tab 曝光|
|13|||||18. invite_好友tab 点击|
|14|||||19. invite_新用户tab 曝光|
|15|||||20. invite_新用户tab 点击|
|16|||||21 invita_好友tab -“invite”按钮 点击|
|17|||||22. invite_新用户tab - “invite now & earn” 按钮点击|
|18|||||23. invite_新用户tab - “立即抽奖” 按钮点击|
|19|||||24. 抽中奖励弹窗曝光 （同步上报奖励类型award_type）|
|20|||||25. 点击“go to play”（同步上报奖励类型award_type）|
|21|||||26. 邀请码跳转入口点击|
|22|||||27. 规则入口点击|
|23|||||28. 规则详情页曝光|
|24|||||29. 邀请海报曝光|
|25|||||30. 邀请海报点击copy|
|26|||||31. 邀请海报点击download|
|27|||||32. 邀请海报点击渠道分享（同步上报分享渠道share_channel）|
|28|||||33. 100万按钮点击|
|29|||||34. 100万游戏币页面曝光|
|30|||||35. 100万游戏币页面 - 去抽卡按钮点击|
|31|||||36. 100万游戏币页面 - 分享按钮点击|
|32|||||37. 更多按钮点击|
|33|||||38. 十万游戏币页面 - 分享按钮点击|

---

## 家族签到弹窗

**SPM（识别）**
- `kiti.web.family.sign`
- `kiti.home.family.bonus`

**全量行数据（非空行）**

|row|A|B|C|D|E|
|---|---|---|---|---|---|
|5|打点事件|spm|字段注释|字段名|字段含义及枚举|
|6|家族签到弹窗|kiti.web.family.sign|按钮曝光/点击|action_name|1.页面曝光 / 2. 点击个人tab / 3. 点击家族tab / 4. 点击铃铛 / 5. 点击“以后首次进游戏都不提醒” / 6. 点击问号 / 7. 点击兑换 / 8. 点击发送 / 9. 确认发送曝光 / 10. 确认发送点击 / 11.加入日历曝光 / 12. 加入日历点击 /|
|7|||页面类型|web_type|1 - 家族长 / 2 - 家族成员|
|21|打点事件|spm|字段注释|字段名|字段含义及枚举|
|22|家族红包弹窗|kiti.home.family.bonus|曝光/点击|action_name|1. 红包曝光 / 2. 红包点击 - 开 / 3. 红包关闭 /|
|23|||红包位置|location|当前红包页面对应的spm|
|24|||红包金币数量|red_packet_amount|当前红包金币数量|

---

## 直播间签到页面

**SPM（识别）**
- `kiti.live.room.sign_in_h5`

**全量行数据（非空行）**

|row|A|B|C|D|E|F|G|H|I|
|---|---|---|---|---|---|---|---|---|---|
|5||||打点事件|spm|字段注释|字段名|字段含义及枚举||
|6||||直播间任务签到界面|kiti.live.room.sign_in_h5|按钮曝光|button_exposure|1 - go按钮曝光 / 2 - 领取按钮曝光|2026.4.8以后改为自动领取|
|7||||||按钮点击|button_click|1 - go按钮点击 / 2 - 领取按钮点击||

---

## 我的装扮页面

**SPM（识别）**
- `kiti.home.homepage.my_cosmetics`

**全量行数据（非空行）**

|row|A|B|C|D|E|F|
|---|---|---|---|---|---|---|
|5|||打点事件|spm|字段名|字段含义及枚举|
|6|||我的装扮|kiti.home.homepage.my_cosmetics|scene|4 - 头像框 / 3 - 勋章 / 1 - 座驾 / 2 - 聊天框 / 5 - 进场横幅 / 6 - 房间背景 / 7 - 直播间边框 / 8 - 视频边框|
|14|||||setting_cosmetics_id|设置装扮ID|
|15|||||unequip_cosmetic_id|卸下装扮ID|
|16|||||before_cosmetics_id|上一个装扮ID|
|17|||||exposure_cosmetics_id|曝光装扮ID(xxxx,xxxx,xxxx)字符串上报|

---

## 新手任务

**SPM（识别）**
- 未识别到标准 SPM

**全量行数据（非空行）**

|row|A|B|C|D|E|F|G|H|I|
|---|---|---|---|---|---|---|---|---|---|
|7||||||打点事件|spm|字段名|字段含义及枚举|
|8||||||新人任务页|kiti.new.user_task|action_name|1 - 奖励明细按钮点击 / 2 - 抽奖按钮点击 / 3 - 去观看按钮点击 / 4 - 查看明细按钮点击 / 5 - 任务按钮点击 / ----------------------------- / --抽奖后h5界面 / 6 - 抽奖去看看按钮点击 / 7 - 抽奖好的按钮点击 / --首页h5界面 / 8 - 首页抽奖按钮点击 / 9 - 首页直播间领取按钮点击 / 10 - 首页关闭按钮点击 / ----------------------------- / 11 - 任务领取奖励 / 12 - 累计观看直播进度条领取 / / 13 - 首页抽奖页面曝光 / 14 - 新手任务页面成功抽奖|
|9||||||||task_id|任务ID（action_name = 5/11时上报）|
|10||||||||res_type|物品类型（action_name = 6/7时上报）|
|11||||||||code|进度条档位（action_name=12时上报）|
|12||||||||source|产生上述任意行为时上报 / 进入页面（广场home/直播间live）|
|13||||||||source_type|进入方式（进入页面source是live时上报） / 1-直播间右上方活动入口 / 2-公屏气泡(在直播间点击中)|

---

## 直播间内展开面板

**SPM（识别）**
- `kiti.live.room.room_share`
- `kiti.live.room.trans_setting`

**全量行数据（非空行）**

|row|A|B|C|D|
|---|---|---|---|---|
|3|打点事件|spm|字段名|字段含义及枚举|
|4|直播间分享面板|kiti.live.room.room_share|action_name|1 - 页面曝光 / 2 - Tab按钮点击 / 3 - 邀请按钮点击|
|5|||tab|当actiion为1/2/3时上报 / 1 - Friends / 2 - Fans / 3 - Family|
|6|||invite_user_id|当action=3时，上报全部被邀请用户长id，格式为[1,2,3]|
|7|||room_type|与直播间埋点一致，上报具体room_type字符串 / 1- normal（普通直播房） / 2- voice_room（语音房） / 3- pk （普通） / 4 - team_pk( 团战pk） / 5. party_voice - 多人语音房 / 6. party_video - 多人视频房 / 7 - family_video (永续房)|
|16|直播间翻译设置面板 / （暂不上线）|kiti.live.room.trans_setting|action_name|1 - 页面曝光 / 2 - 设置开启 / 3 - 设置关闭 / 4 - 切换语言|
|17|||tab|当actiion为2/3时上报 / 1 - 公屏翻译 / 2 - 字幕翻译（预留）|
|18|||language|当action为1/4时 / 上报选择的语言|
|19|||room_type|与直播间埋点一致，上报具体room_type字符串 / 1- normal（普通直播房） / 2- voice_room（语音房） / 3- pk （普通） / 4 - team_pk( 团战pk） / 5. party_voice - 多人语音房 / 6. party_video - 多人视频房 / 7 - family_video (永续房)|

---

## 无固定位置弹窗页面

**SPM（识别）**
- `kiti.game.activity.red_packet_rain`
- `kiti.game.activity.loss_compensation_crazy_wheel`
- `kiti.web.team.family_redpack_claim`
- `kiti.game.activity.share_hundred_K`

**全量行数据（非空行）**

|row|A|B|C|D|
|---|---|---|---|---|
|3|打点事件|spm|字段名|字段含义及枚举|
|4|红包雨2.0页面|kiti.game.activity.red_packet_rain|action_name|1 - 红包雨效果曝光 / 2 - 红包游戏币领取弹窗曝光 / 3 - 红包雨效果点击 / 4 - 红包游戏币领取弹窗点击|
|5|||game_coin_package_type|当action为1/2/3/4时，上报该数据，用以区分红包雨命中用户 / 1 - 游戏流失用户 / 2 - 游戏新用户 / 3 - 预流失亏损大R|
|6|||game_coin_amount|当action为2/4时，上报用户获取的游戏币数量（整数），100/200/……/等等|
|10|||is_in_room|1 - 在直播间内触发 / 0 - 在直播间外触发|
|19|亏损大R补偿活动抽奖转盘页面弹窗|kiti.game.activity.loss_compensation_crazy_wheel|action_name|1 - 抽奖转盘曝光 / 2 - 立即抽奖点击 / 3 - 点击关闭页面 / 4 - 开心收下点击 / 5 - 倒计时结束自动抽奖|
|20|||recharge_rate|当action为3/4时，上报获得的额外充值比例|
|21|||is_in_room|1 - 在直播间内触发 / 0 - 在直播间外触发|
|27|家族周榜红包领取页面|kiti.web.team.family_redpack_claim|action_name|1 - 页面曝光|
|28|||split_reward_amount|瓜分到游戏币数量|
|29|||rank|瓜分榜单名次|
|37|打点事件|spm|字段名|字段含义及枚举|
|38|瓜分100K|kiti.game.activity.share_hundred_K|action_name|1 - 弹窗曝光 / 2 - 点击“去参加” / 3 - 点击关闭|
|39|||spm_location|上报弹窗曝光对应的spm|

---

## 充值H5

**SPM（识别）**
- `kiti.payment.entrance.pay_in_h5`

**全量行数据（非空行）**

|row|A|B|C|D|E|F|
|---|---|---|---|---|---|---|
|8|||打点事件|spm|字段名|字段含义及枚举|
|9|||充值页面H5曝光点击相关事件|kiti.payment.entrance.pay_in_h5|action_name|1- panel_show (支付入口面板曝光） / 2- confrim_recharge（点击充值） / 3- payment_channel_click（点击选择支付渠道） / 4 - 点击添加到桌面按钮|
|10|||||channel_type|当action_name为2/3时，上报点击的具体渠道（包括币商）|
|11|||||amount_selection|当action为2时，上报用户选择的充值金额|
|12|||||icon_selection|当action为2时，上报用户选择的充值金币数量|
|13|||||uid_selection|当action为2时，上报充值的用户kiti id|
|14|||||pay_country|当action为2时，上报用户选择的国家|

---

## 系统消息

**SPM（识别）**
- `kiti.im.system.message`

**全量行数据（非空行）**

|row|A|B|C|D|E|F|
|---|---|---|---|---|---|---|
|2|打点事件|spm|字段名|字段值|字段含义|上报时机|
|3|系统消息界面|kiti.im.system.message|action_name|1|界面曝光|进入页面|
|4||||2|点击具体某一条系统消息||
|5||||3|下拉刷新||
|6||||4|向下滑动-加载更多信息||
|7||||5|长按系统消息-展示删除弹窗||
|8||||6|删除确认弹窗- 点击确认（confirm）||
|9||||7|删除确认弹窗- 点击取消（cancel）||
|10||||8|回退到上一级界面||
|11|||msg_id|push_id值|系统消息push id|当action为2/5/6/7/8时，上报该字段信息|
|12|||msg_title|系统消息标题|||
|13|||msg_txt|文字|系统消息具体文字信息||
|14|||msg_time|yyyy-mm-dd hh:mm:ss|系统消息展示时间||
|15|||msg_sender|data center等等|系统消息发送账号信息||

---

## 私聊页面

**SPM（识别）**
- `kiti.live.chat.chat_page`

**全量行数据（非空行）**

|row|A|B|C|D|
|---|---|---|---|---|
|3|打点事件|spm|字段名|字段含义及枚举|
|4|私聊页面内功能|kiti.live.chat.chat_page|action_name|1 - 页面曝光 / 2 - 翻译按钮曝光 / 3 - 翻译按钮点击|
|5|||message|当actiion为2/3时上报具体文本内容|
|6|||translation_text|当actiion为3时上报翻译后文本内容，翻译失败上报"failed"|

---

## 家族榜单

**SPM（识别）**
- `kiti.web.team.family_weekly_rank`

**全量行数据（非空行）**

|row|A|B|C|D|
|---|---|---|---|---|
|2|打点事件|spm|字段名|字段含义及枚举|
|3|家族周榜页面相关曝光点击|kiti.web.team.family_weekly_rank|action_name|1 - 页面曝光 / 2 - 红包选择信息曝光 / 3 - 红包选择弹窗曝光 / 4 - 红包选择弹窗-选择按钮点击并确认 / 5 - 未瓜分状态，问号按钮点击 / 6 - 未瓜分状态，Go按钮点击 / 7 - 已瓜分状态，瓜分详情页曝光 / 8 - 已瓜分状态，问号按钮点击|
|4|||room_level|家族等级 / 3 - 金 / 2 - 银 / 1 - 铜|
|5|||team_id|家族ID|
|6|||team_name|家族名称|
|7|||team_gold_bet|家族金币下注|
|8|||team_gamecoin_bet|家族游戏币下注|
|9|||large_redpack_reward_amount|当action为2/3/4时上报，大红包奖励|
|10|||large_redpack_threshold_amount|当action为2/3/4时上报，大红包门槛|
|11|||small_redpack_reward_amount|当action为2/3/4时上报，小红包奖励|
|12|||small_redpack_threshold_amount|当action为2/3/4时上报，小红包门槛|
|13|||redpack_status|上报此时红包状态 / 1.不展示 / 2.未选择 / 3.未瓜分 / 4.已瓜分|
|14|||choice_redpack|当action为4时，和redpack_status为3/4上报选择的红包类别|
|15|||choice_redpack_reward_amount|当redpack_status为3时上报选择的红包奖励|
|16|||choice_redpack_threshold_amount|当redpack_status为3时上报选择的红包门槛|
|17|||earned_reward_amount|当redpack_status为4时上报已获得的游戏币奖励|

---

## 家族周榜红包

**SPM（识别）**
- `kiti.web.team.family_redpack_popup`

**全量行数据（非空行）**

|row|A|B|C|D|
|---|---|---|---|---|
|2|打点事件|spm|字段名|字段含义及枚举|
|3|家族周榜红包弹窗上曝光与点击事件|kiti.web.team.family_redpack_popup|action_name|1 - 页面曝光 / 2 - GO按钮点击|
|4|||countdown_status|此时倒计时状态 / 1 - 大于等于一天 / 2 - 小于一天|
|5|||choice_redpack|选择的红包类别|
|6|||redpack_reward_amount|红包奖励游戏币数量|
|7|||redpack_threshold_amount|红包门槛|
|8|||amount_to_threshold|当countdown_remaining_time为2时上报到达门槛相差的下注数|

---

## 瓜分100K活动页面

**SPM（识别）**
- `kiti.web.activity.one_hundred_k`

**全量行数据（非空行）**

|row|A|B|C|D|
|---|---|---|---|---|
|2|打点事件|spm|字段名|字段含义及枚举|
|3|瓜分100K活动页面|kiti.web.activity.one_hundred_k|action_name|1. 页面曝光 / 2. Past_Records点击 / 3. 游戏区域点击 / 4. MyCode点击 / 5. 查看开奖详情弹窗曝光 / 6. 点击查看开奖详情按钮 / 7. 点击关闭开奖详情弹窗|
|4|||game_id|action为3时，上报对应的游戏id|

---

## 全站礼物

**SPM（识别）**
- `kiti.web.activity.platform_gift_red_envelope`

**全量行数据（非空行）**

|row|A|B|C|D|E|
|---|---|---|---|---|---|
|4||打点事件|spm|字段名|字段含义及枚举|
|5||全站礼物活动页面|kiti.web.activity.platform_gift_red_envelope|red_envelope_id|红包id|
|6||||action_name|1.领取红包页面曝光 / 2.点击领取红包 / 3.领取后页面曝光 / 4.点击发言感谢老板按钮 / 5.主播全站礼物收益页面曝光|
|7||||gold|action_name = 3时上报，显示领取金额，没领到上报0|
|8||||point|action_name = 5时上报，显示新增礼物积分，没有上报0|

---

## 新钱包页面

**SPM（识别）**
- 未识别到标准 SPM

**全量行数据（非空行）**

|row|A|B|C|D|E|
|---|---|---|---|---|---|
|12||打点事件|spm|字段名|字段含义及枚举|
|13||新钱包页面|kiti.web.wallet_page|action_name|1.页面曝光 / 2.问号按钮点击 / 3.day按钮点击 / 4.week按钮点击 / 5.month按钮点击 / 6.邀请拉新点击 / 7.家族收益点击 / 8.直播/礼物点击 / 9.其他/活动点击|

---

## 主播日收礼任务

**SPM（识别）**
- `kiti.live.room.anchor_daily_gift_task`

**全量行数据（非空行）**

|row|A|B|C|D|
|---|---|---|---|---|
|3|打点事件|spm|字段名|字段含义及枚举|
|4|主播日收礼任务相关弹窗|kiti.live.room.anchor_daily_gift_task|user_type|1 - anchor 主播 / 2 - audience 观众|
|5|||pop_type|1 - 每日任务页面 / 2 - 规则页面 / 3 - 主播达成任务领奖弹窗 / 4 - 观众抽奖弹窗 / 5 - 观众抽奖结果弹窗|
|6|||task_level|上报具体的任务等级|
|7|||action_name|1 - 曝光 / 当pop_type为1时，上报： / 2 - 助力按钮点击 / 3 - 规则按钮点击 / 当pop_type为3时，上报： / 4 - 去玩按钮点击 / 当pop_type为4时，上报： / 5 - 抽奖按钮点击 / 当pop_type为5时，上报： / 6 - OK按钮点击|
|8|||reward_result|当pop_type为5时，上报具体抽奖结果 / 未中奖设置为0|

---


## 合并修订区（当前生效口径）

### SPM：`kiti.live.room.lucky_bag_rain`（T9999 + T8888）

- 最近修改需求：T8888
- 首次建立需求：T9999
- 最近修改时间：2026-06-02 18:15:00

| 字段名 | 字段含义及枚举 | 上报时机 |
|---|---|---|
| user_type | 1 - anchor 主播 / 2 - audience 观众 | action_name = 1/2 时上报 |
| room_type | 1 - normal / 2 - voice_room / 3 - pk | action_name = 1 时上报 |
| entry_position | 1 - 礼物面板 / 2 - 右侧悬浮 | action_name = 2 时上报 |
| popup_type | 1 - 活动主弹窗 / 2 - 中奖结果 / 3 - 未中奖结果 | action_name = 3/5/6 时上报 |
| join_attempt_no | 当日参与次数 | action_name = 4 时上报 |
| prize_type | 1 - 金币 / 2 - 礼物 / 3 - 积分 | action_name = 5/7 时上报 |
| prize_amount | 奖励数值 | action_name = 5/7 时上报 |
| reward_id | 奖励流水ID | action_name = 7 时上报 |
| lose_reason | 1 - 库存不足 / 2 - 超时 | action_name = 6 时上报 |
| close_from | 1 - 关闭按钮 / 2 - 蒙层 / 3 - 返回 | action_name = 9 时上报 |
| error_code | 失败错误码 | action_name = 8 时上报 |
| error_msg | 失败错误信息 | action_name = 8 时上报 |
| share_channel | 1 - IM / 2 - 链接 / 3 - 海报 | action_name = 10/11 时上报（T8888） |
| share_target | 1 - 好友 / 2 - 群 / 3 - 复制链接 | action_name = 11 时上报（T8888） |
| rule_version | 规则版本号 | action_name = 12/13 时上报（T8888） |
| action_name | 1-活动入口曝光 / 2-入口点击 / 3-弹窗曝光 / 4-参与点击 / 5-中奖曝光 / 6-未中奖曝光 / 7-奖励成功 / 8-奖励失败 / 9-关闭点击 / 10-分享曝光 / 11-分享点击 / 12-规则曝光 / 13-规则确认 | 对应行为触发时上报（值必须为数字） |


### SPM：`kiti.live.room.milestone_task_hub`（T7777）

- 最近修改需求：T7777
- 首次建立需求：T7777

| 字段名 | 字段含义及枚举 | 上报时机 |
|---|---|---|
| user_type | 1 - anchor 主播 / 2 - audience 观众 | action_name = 1 时上报 |
| page_type | 1 - 全屏任务中心 / 2 - 半屏任务中心 | action_name = 1 时上报 |
| entry_source | 1 - 直播间悬浮入口 / 2 - 工具栏入口 / 3 - deeplink入口 | action_name = 1 时上报 |
| tab_id | Tab标识（如 daily_tab） | action_name = 2 时上报 |
| tab_name | Tab名称 | action_name = 2 时上报 |
| from_tab_id | 切换前Tab；首次进入可空 | action_name = 2 时上报 |
| to_tab_index | 切换后Tab序号（从0开始） | action_name = 2 时上报 |
| module_id | 任务模块ID | action_name = 3 时上报 |
| module_type | daily / weekly / special | action_name = 3 时上报 |
| visible_task_cnt | 模块可见任务数 | action_name = 3 时上报 |
| task_id | 任务ID | action_name = 4/5/6/7/8 时上报 |
| task_type | watch_live / send_gift / share | action_name = 4/5 时上报 |
| task_status | 0未解锁 / 1进行中 / 2可领取 / 3已领取 | action_name = 4/5 时上报 |
| task_progress | 任务进度0-100 | action_name = 4 时上报 |
| button_type | 1去完成 / 2去领取 / 3查看详情 | action_name = 5 时上报 |
| reward_type | 1金币 / 2礼物 / 3积分 | action_name = 6/7/8 时上报 |
| reward_amount_preview | 预览奖励值 | action_name = 6 时上报 |
| claim_channel | 1弹窗领取 / 2自动领取 | action_name = 7 时上报 |
| result_status | 1成功 / 2失败 | action_name = 8 时上报 |
| reward_amount | 实际奖励值 | action_name = 8 且 result_status = 1 |
| error_code | 失败错误码 | action_name = 8 且 result_status = 2 |
| error_msg | 失败错误信息 | action_name = 8 且 result_status = 2 |
| action_name | 1-任务中心页曝光 / 2-Tab切换 / 3-任务模块曝光 / 4-任务卡片曝光 / 5-任务CTA点击 / 6-领奖弹窗曝光 / 7-领奖按钮点击 / 8-领奖结果 | 对应行为触发时上报（值必须为数字） |


