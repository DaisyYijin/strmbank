# 订阅自动检查与「订阅设置」设计（第一期）

## 意图

用户要求：

1. 把「影视订阅」页里现有的「订阅设置」（资源来源配置）改名为「订阅源」。
2. 新增一个全局「订阅设置」，控制订阅检查的节奏、资源筛选、洗版、通知和节流与限额。
3. 优化订阅功能：现在订阅只是收藏列表，需要定时检查订阅并通知新资源。

## 现状

- 订阅存在 meta `media_subscriptions`，只有 TMDB 信息；`get_subscription_detail` 按需查询已启用的资源来源，`submit_subscription_resource` 手动转存。
- 没有定时检查、没有每订阅状态、没有按规则筛选或去重通知；洗版策略目前只在媒体整理中使用。
- 通知通过 `notify_event` 发到现有 Telegram / 企业微信 / QQ。
- 影视订阅页有两个标签：「影视订阅」（发现 + 我的订阅）和「订阅设置」（资源来源）。

## 范围（第一期）

**做：**

- 标签页改为「影视订阅 / 订阅设置 / 订阅源」；原「订阅设置」内容改名「订阅源」。
- 新增全局「订阅设置」（meta `subscription_automation_settings`），五组控件全部展示并保存：检查计划、资源筛选、洗版、通知、节流与限额。
- 自动检查引擎：定时检查开关和节奏、播出/发行时间判断、按已启用来源搜索、按规则筛选排序、节流、写每订阅状态、日志和通知。
- 通知事件：发现新资源、新订阅、提交了资源（手动转存）、长期找不到；「补上了缺集」「订阅完成」以及洗版、补集、自动提交 115 放到第二期。
- 订阅卡片显示上次检查时间和结果。

**不做（第二期）：** 自动转存 115、自动花积分/解锁、洗版/换更好资源、补集与「订阅完成」判断、每订阅单独覆盖设置（修改订阅 → 高级）、列分享目录/预览文件与中文字幕文件级判断。

## 全局设置

meta 键 `subscription_automation_settings`，结构：

```json
{
  "check": {
    "enabled": false,
    "cadence": "standard",
    "new_interval_minutes": 60,
    "old_interval_minutes": 720,
    "after_air_hours": 3,
    "movie_start": "digital"
  },
  "filters": {
    "priority": "basic",
    "top_n": 0,
    "chinese_subs": false,
    "min_size_gb": 0,
    "max_size_gb": 0,
    "exclude_words": "CAM,TS,TC,HDTC,枪版,抢先版",
    "custom_priority": ""
  },
  "upgrade": {"default_upgrade": true, "upgrade_days": 30},
  "notify": {"events": ["new_resources", "new_subscription", "manual_transfer", "long_not_found"]},
  "limits": {
    "max_subscriptions": 10,
    "max_episodes": 50,
    "max_resources": 50,
    "resource_delay_seconds": 5,
    "max_dirs": 30,
    "preview_files": 8
  }
}
```

- 检查节奏预设：积极 `new 30 分钟 / old 4 小时`，标准 `60 / 720`，省着用 `360 / 1440`；`custom` 时用
  `new_interval_minutes` / `old_interval_minutes`（5–10080 分钟）。
- 校验：节奏/电影开始方式/优先级/通知事件必须是允许值；数字在范围内；`min_size_gb <= max_size_gb`。
- 「洗版」「补集/完成」「每轮集数/目录/预览」第一期保存但引擎不使用，界面注明第二期生效。

## 订阅状态

meta 键 `subscription_check_states`，按订阅 id：

```json
{
  "last_check_at": "ISO",
  "next_check_at": "ISO",
  "last_result": "ok|empty|waiting|error",
  "last_message": "...",
  "seen_urls": ["..."],
  "missing_since": "ISO 或空",
  "notified_missing": false
}
```

- `seen_urls` 最多保留 200 条，用于新资源去重。
- `missing_since` 记录开始没找到资源的时间；连续 7 天没找到后通知一次「长期找不到」，找到资源后重置。

## 检查引擎

- 调度器每 4 秒调用 `_subscription_check_tick`；未开启定时检查或上一轮未结束时跳过。每轮在后台线程执行。
- 每轮从 `subscriptions` 中按 `next_check_at` 选到期订阅（无状态视为到期），最多 `max_subscriptions` 个。
- 单个订阅：
  1. 用 TMDB 详情做时间判断（失败则跳过时间判断并继续检查，记录警告）：
     - 剧集：若最新一集 `last_episode_to_air.air_date` 是今天，则等到当天 00:00 + `after_air_hours`
       再检查；否则立即检查。第一期不阻止在下一集播出前检查老集。
     - 电影：`now` 立即；`theater45` 等院线日期 + 45 天；`digital` 等数字/实体发行日期，
       没有则用主发行日期；日期在 00:00 本地时间生效。
  2. 调 `get_subscription_detail({"id": ...})` 查询已启用来源（复用现有来源搜索、日志、浏览器逻辑）。
    只有状态为 `ok`/`empty` 的来源算真正查过；没有任何来源成功查询（都未启用、报错或不可用）时，
    记为 `error`，不推进 `missing_since`、不发「长期找不到」。
  3. 过滤和排序（`app/subscription_rules.py`）：
     - 排除词：标题包含任意词（不区分大小写）丢弃。
     - 中文字幕：第一期按标题关键词 `中字|中文字幕|简体|繁体|简繁|内封|双语|中英|CHS|CHT` 判断。
     - 大小：能解析出 GB/MB 且设置了上下限时过滤；无法解析的不丢弃。
     - 优先级：`basic` 按清晰度（4K/2160p > 1080p > 720p > 480p）再按类型（115/阿里 > 磁力/ED2K > 其他）；
       `custom` 按 `custom_priority` 关键词顺序优先；`wash` 第一期等同 `basic`。
     - 取前 `top_n` 条（0 不限）。
  4. 单轮资源上限 `max_resources`：先对完整过滤结果去重，再取最多预算条新资源；已见 URL 不占预算，
     预算用完只停止本轮，不会永久跳过后续新资源。
  5. 通知：新 URL（不在 `seen_urls`）且开启「发现新资源」→ `notify_event`；有来源可查询但无资源时更新
     `missing_since`，满 7 天且开启「长期找不到」→ 通知一次。
  6. 更新状态和 `next_check_at`：按 TMDB 判断新/旧（剧集最新一集 7 天内为新；电影按生效日——`theater45`
     用院线日期 + 45 天，其余用数字/主发行日期——30 天内为新；没有日期或 TMDB 失败按旧）。
     设置节奏的新/旧间隔。
  7. 每订阅之间按 `resource_delay_seconds` 休眠（第一期用作检查间隔，自动提交在第二期）。
- 另两个通知点：`add_subscription` 新增成功时按「新订阅」事件通知；`submit_subscription_resource`
  收到 `subscription_id` 时按「提交了资源」事件通知。
- 所有通知事件都只在设置里勾选时发送；日志来源 `subscription`。

## 前端

- 标签页 `影视订阅 / 订阅设置 / 订阅源`；旧的 `subscriptionTab == "settings"` 映射到 `sources`。
- 「订阅设置」采用与「订阅源」相同的左侧标签布局：左侧五个设置项（检查计划 / 资源筛选 / 洗版 / 通知 /
  节流与限额），右侧只显示当前一项；切换标签不丢失未保存输入，保存时提交全部字段。
- 表单控件：开关、单选段（节奏、电影开始方式、优先级）、数字输入、文本框、通知事件多选；
  保存按钮 POST `/api/subscriptions/automation`，成功后更新 `state.subscriptions.automation` 并重渲染。
- 「订阅源」沿用原内容，只改标题。
- 订阅卡片显示“上次检查 … · 结果”；转存请求带上当前订阅 id。
- 保存按钮和 `get_subscriptions` 响应都返回设置；GET `/api/subscriptions/automation` 也可用。

## 验证

- 规则单测（排除词、中文字幕、大小、优先级、自定义排序、top N）。
- 设置默认值/校验单测；API 服务层单测。
- 引擎单测：到期选择、时间判断（剧集/电影）、新/旧间隔、过滤、去重通知、长期找不到、限额、状态。
- 前端 `node --check`。
- 真实/手动验证：开启定时检查后观察日志与订阅卡片状态（不自动转存、不花积分）。
