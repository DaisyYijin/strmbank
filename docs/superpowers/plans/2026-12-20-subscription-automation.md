# 订阅自动检查与「订阅设置」Implementation Plan（第一期）

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 新增全局「订阅设置」，把原「订阅设置」改名「订阅源」，并让订阅定时自动检查新资源并通知（不自动转存）。

**Architecture:** 新增纯函数规则模块 `app/subscription_rules.py`；`AppService` 增加全局设置、每订阅状态和后台检查引擎（复用 `get_subscription_detail` 与 `notify_event`）；前端新增「订阅设置」标签和表单，原来源设置改名。

**Tech Stack:** Python 3.12 `AppService`、`unittest`、原生 JS/CSS。

**Spec:** `docs/superpowers/specs/2026-12-20-subscription-automation-design.md`

## Global Constraints

- 第一期不自动提交 115、不自动解锁/花积分、不做洗版、补集、每订阅单独覆盖。
- 订阅检查只读取已启用来源，不改动 `get_subscription_detail` 和手动转存行为。
- 通知只走现有 `notify_event`（Telegram / 企业微信 / QQ），并受「通知事件」开关控制。
- 「洗版」「补集/完成」「每轮集数/目录/预览」设置先保存，界面注明第二期生效。
- 前端只改 `app/static/app.js`、`app/static/styles.css`，完成后 `node --check app/static/app.js`。
- 不写入任何账号密码到代码、测试或文档。

## Review Focus

- 设置默认值、校验、保存和读取一致；非法值不保存且不破坏已有设置。
- 自动检查只在开启时运行、不并发重叠；按 `next_check_at` 选到期订阅；限额和间隔生效。
- 时间判断：剧集播出后延迟、电影数字发行/院线 45 天/立刻；新/旧间隔符合设置。
- 筛选排序：排除词、中文字幕、大小、优先级、自定义优先级、top N；无大小/未知信息不误删。
- 通知只发一次新资源、长期找不到只发一次；没有自动转存/花积分。
- 重命名后旧 `subscriptionTab: "settings"` 能落到「订阅源」；原来源设置功能不受影响。

---

### Task 1: 规则模块与全局设置

**Files:**
- Create: `app/subscription_rules.py`
- Modify: `app/service.py`、`app/web.py`
- Test: `tests/test_subscription_rules.py`（新建）、`tests/test_transfer.py`

**Interfaces:**
- `subscription_rules.filter_and_rank(items: list[dict], filters: dict) -> list[dict]`
- `subscription_rules.parse_size_gb(text: object) -> float | None`
- `AppService.get_subscription_automation_settings() -> dict`
- `AppService.update_subscription_automation_settings(payload: object) -> dict`
- meta 键 `subscription_automation_settings`；`get_subscriptions` 返回 `automation`。

- [ ] **Step 1: 写规则测试**（`tests/test_subscription_rules.py`）

```python
import unittest
from app import subscription_rules

class SubscriptionRulesTests(unittest.TestCase):
    def test_exclude_words_subs_and_size(self):
        items = [
            {"title": "电影 4K 中字", "url": "magnet:?xt=urn:btih:a", "source": "TG", "type": "magnet", "size": "20 GB"},
            {"title": "电影 CAM 抢先版", "url": "magnet:?xt=urn:btih:b", "source": "TG", "type": "magnet", "size": "2 GB"},
            {"title": "电影 1080p", "url": "https://115.com/s/x", "source": "盘搜", "type": "115", "size": "8 GB"},
        ]
        filters = {"exclude_words": "CAM,抢先版", "chinese_subs": True, "min_size_gb": 1, "max_size_gb": 0, "priority": "basic", "top_n": 0, "custom_priority": ""}
        result = subscription_rules.filter_and_rank(items, filters)
        self.assertEqual([item["url"] for item in result], ["magnet:?xt=urn:btih:a"])

    def test_custom_priority_and_top_n(self):
        items = [
            {"title": "Movie 1080p", "url": "u1", "source": "s", "type": "115", "size": "8 GB"},
            {"title": "Movie 4K 杜比", "url": "u2", "source": "s", "type": "magnet", "size": "20 GB"},
            {"title": "Movie unknown", "url": "u3", "source": "s", "type": "magnet", "size": ""},
        ]
        filters = {"priority": "custom", "custom_priority": "杜比,4K", "min_size_gb": 0, "max_size_gb": 0, "chinese_subs": False, "exclude_words": "", "top_n": 2}
        result = subscription_rules.filter_and_rank(items, filters)
        self.assertEqual([item["url"] for item in result], ["u2", "u1"])
        self.assertEqual(subscription_rules.parse_size_gb("1.5 TB"), 1536.0)
        self.assertIsNone(subscription_rules.parse_size_gb(""))
```

- [ ] **Step 2: 运行规则测试确认失败**：`python -m unittest tests.test_subscription_rules -v` → ModuleNotFoundError。
- [ ] **Step 3: 实现规则模块**

```python
from __future__ import annotations
import re

SIZE_RE = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*(TB|GB|MB|KB)", re.I)
CHINESE_SUBS_RE = re.compile(r"中字|中文字幕|简体|繁体|繁简|简繁|内封|双语|中英|chs|cht", re.I)
QUALITY_ORDER = ("2160p", "4k", "1080p", "720p", "480p")

def parse_size_gb(text):
    match = SIZE_RE.search(str(text or "").replace(",", ""))
    if not match:
        return None
    value = float(match.group(1))
    return value * {"TB": 1024.0, "GB": 1.0, "MB": 1 / 1024.0, "KB": 1 / (1024.0 * 1024.0)}[match.group(2).upper()]

def _quality_rank(item):
    title = str(item.get("title") or "").lower()
    for index, token in enumerate(QUALITY_ORDER):
        if token in title:
            return len(QUALITY_ORDER) - index
    return 0

def _kind_rank(item):
    return {"115": 2, "aliyun": 2, "magnet": 1, "ed2k": 1}.get(str(item.get("type") or ""), 0)

def _custom_rank(title, keywords):
    low = title.lower()
    for index, keyword in enumerate(keywords):
        if keyword and keyword.lower() in low:
            return len(keywords) - index
    return 0

def filter_and_rank(items, filters):
    exclude = [word.strip().lower() for word in str(filters.get("exclude_words") or "").replace("，", ",").split(",") if word.strip()]
    min_size = float(filters.get("min_size_gb") or 0)
    max_size = float(filters.get("max_size_gb") or 0)
    chinese = bool(filters.get("chinese_subs"))
    priority = str(filters.get("priority") or "basic")
    custom = [word.strip() for word in str(filters.get("custom_priority") or "").replace("，", ",").split(",") if word.strip()]
    kept = []
    for item in items:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "")
        low = title.lower()
        if any(word in low for word in exclude):
            continue
        if chinese and not CHINESE_SUBS_RE.search(title):
            continue
        size = parse_size_gb(item.get("size"))
        if size is not None:
            if min_size > 0 and size < min_size:
                continue
            if max_size > 0 and size > max_size:
                continue
        kept.append(item)
    order = {id(item): index for index, item in enumerate(kept)}
    def key(item):
        custom_rank = _custom_rank(str(item.get("title") or ""), custom) if priority == "custom" else 0
        return (-custom_rank, -_quality_rank(item), -_kind_rank(item), order[id(item)])
    kept.sort(key=key)
    top_n = int(filters.get("top_n") or 0)
    return kept[:top_n] if top_n > 0 else kept
```

- [ ] **Step 4: 写设置测试并确认失败**

在 `TransferServiceTests` 新增 `test_subscription_automation_settings_validate_and_save`（见设计文档的默认值）：断言初始 `enabled` 为 False、`cadence` 为 `standard`；保存自定义设置后字段生效；`notify.events` 去重；非法枚举/`min>max`/`new_interval=0` 抛 `ServiceError`；失败后原设置不变。

- [ ] **Step 5: 实现设置**

`app/service.py`：
- 导入 `subscription_rules`。
- 默认值按设计文档（`DEFAULT_SUBSCRIPTION_AUTOMATION`）。
- `get_subscription_automation_settings()` 深合并 meta `subscription_automation_settings` 与默认值。
- `update_subscription_automation_settings(payload)`：当前设置 + payload 深合并，校验：
  - `check.enabled` bool；`cadence` ∈ {active, standard, saver, custom}；`new/old_interval_minutes` 5–10080；`after_air_hours` 0–72；`movie_start` ∈ {digital, theater45, now}。
  - `filters.priority` ∈ {basic, wash, custom}；`top_n` 0–100；`chinese_subs` bool；`min/max_size_gb` 0–1000 且 min≤max；`exclude_words`/`custom_priority` 字符串 ≤500。
  - `upgrade.default_upgrade` bool；`upgrade_days` 0–365。
  - `notify.events` 列表，只允许 `new_resources/new_subscription/manual_transfer/long_not_found/missing_episodes/completed`，去重。
  - `limits.max_subscriptions` 1–100；`max_episodes` 0–1000；`max_resources` 1–500；`resource_delay_seconds` 0–60；`max_dirs` 0–200；`preview_files` 0–50。
  - 失败抛 `ServiceError`，不写库；成功 `_set_meta` 并返回设置。
- `get_subscriptions` 返回 `automation`。
- `app/web.py`：GET/POST `/api/subscriptions/automation` 调用上述方法。

- [ ] **Step 6: 测试通过并提交**

`python -m unittest tests.test_subscription_rules tests.test_transfer -v` → OK。
Commit: `feat: add subscription automation settings`。

---

### Task 2: 每订阅状态与自动检查引擎

**Files:**
- Modify: `app/service.py`
- Test: `tests/test_subscription_automation.py`（新建）

**Interfaces:**
- meta `subscription_check_states`；`AppService._subscription_check_lock`。
- `_subscription_check_tick()`、`_subscription_check_round(settings)`、`_subscription_check_once(subscription, state, settings, now)`。
- `_subscription_tmdb_detail(subscription, settings)`、`_subscription_gate_time(subscription, detail, settings, now)`、`_subscription_interval_minutes(subscription, detail, settings, now)`。
- `get_subscriptions` 每项合并 `last_check_at/last_check_result/last_check_message`。

- [ ] **Step 1: 写测试**

`tests/test_subscription_automation.py` 建 `SubscriptionAutomationTests`（用 `AppService` 临时目录，参考 `tests/test_subscription_sources.py`/`tests/test_transfer.py` 的初始化）：

- `test_round_limits_and_state`：设置 `check.enabled=True`、`limits.max_subscriptions=1`；两个订阅；patch `_subscription_tmdb_detail` 返回 `{}`、`get_subscription_detail` 返回空来源、`time.sleep`；调用 `_subscription_check_round(settings)`；断言只检查一个、状态写入 `next_check_at`。
- `test_tv_after_air_gate`：`last_episode_to_air.air_date` 为今天，`after_air_hours=3`，固定 `now` 为本地凌晨 01:00；调用 `_subscription_check_once`；断言不调用 `get_subscription_detail`、`last_result="waiting"`、`next_check_at` 为当天 03:00（UTC 表示）。
- `test_movie_start_modes`：`_subscription_gate_time` 对 `now/theater45/digital` + `release_dates` 的判断。
- `test_new_resources_notify_once`：来源返回一条有效 + 一条排除词；首次通知并记录 `seen_urls`；第二次无新通知。
- `test_long_not_found_notifies_once`：`missing_since` 8 天前、空结果、事件开启 → 通知一次；再次不通知。
- `test_new_old_intervals`：剧集最新集 7 天内用新间隔；超过用旧间隔；`cadence="custom"` 用自定义字段。
- `test_tick_does_nothing_when_disabled`：未开启 check 时 `_subscription_check_tick` 不创建线程/不检查。

- [ ] **Step 2: 运行确认失败**：`python -m unittest tests.test_subscription_automation -v`。
- [ ] **Step 3: 实现**

`__init__` 加 `self._subscription_check_lock = threading.Lock()`。`_scheduler_loop` 的 try 块加：

```python
                try:
                    self._subscription_check_tick()
                except Exception:  # noqa: BLE001
                    logger.exception("订阅自动检查异常")
```

- 状态读/存：`_load_subscription_states()`、`_save_subscription_state(id, state)`；`remove_subscription` 同时删除状态。
- `get_subscriptions` 合并状态字段。
- TMDB 详情用 `organizer._tmdb_request`：
  - TV：`/tv/{id}`，`params={"language": ...}`；
  - 电影：`/movie/{id}`，`params={"language": ..., "append_to_response": "release_dates"}`。
  - 无 TMDB Key/失败返回 `{}`（记 warning），不阻断检查。
- 时间判断（本地日期）：
  - TV：`last_episode_to_air.air_date` 是今天且 `after_air_hours>0` → gate = 当天 00:00 本地 + after_air_hours；否则 None。
  - 电影：`now` None；`digital` 用最早数字/实体发行日期，否则主发行日期；`theater45` 用最早院线日期，否则主发行日期，+45 天；gate = 该日期 00:00 本地。日期在本地；返回 UTC aware。
- 间隔：积极 (30/240)、标准 (60/720)、省着用 (360/1440)、custom 用设置值。
  - 新：TV 最新集 7 天内；电影相关发行日期 30 天内；否则旧；无日期/TMDB 失败按旧。
- `_subscription_check_once`：
  - 调 TMDB 详情；gate 未到 → `last_result="waiting"`、`last_message="等待播出/发行"`、`next_check_at=gate`，保存返回。
  - 调 `get_subscription_detail({"id": ...})`，合并所有来源 `items`，用 `subscription_rules.filter_and_rank(items, settings["filters"])`。
  - 新 URL = 过滤结果中不在 `seen_urls` 的；`seen_urls` 追加并截到 200；`new_resources` 事件开启且有新 URL → `notify_event("订阅有新资源：...", "...")` + `add_log`。
  - 有结果 → `last_result="ok"`，重置 `missing_since`/`notified_missing`，`last_message=f"找到 {n} 条资源"`；无结果 → `last_result="empty"`，设置/延续 `missing_since`，满 7 天且 `long_not_found` 开启且未通知 → `notify_event("长期找不到：...", ...)`，`notified_missing=True`。
  - `next_check_at = now_utc + interval`；保存。
  - 异常时 `last_result="error"`、`last_message`、`next_check_at = now + old_interval`（或 1 小时），不抛出。
- `_subscription_check_round(settings)`：
  - `now = datetime.now(timezone.utc)`；取订阅；按状态 `next_check_at` 为空或 `<= now` 选到期，按 `next_check_at` 升序，最多 `max_subscriptions`。
  - 本轮资源预算 `max_resources`；逐个调 `_subscription_check_once`，扣减返回的条数，预算用完停止；每个订阅之间 `time.sleep(resource_delay_seconds)`（>0 时）；异常记日志继续。
- `_subscription_check_tick`：设置未开启 check → 直接返回；锁已被占用 → 返回；启动后台线程执行 `_subscription_check_round(settings)`；round 开头非阻塞拿锁、finally 释放。调度循环调用。
- 所有通知经 `_notify_subscription(settings, event, title, content)`：仅当 `event in settings["notify"]["events"]` 时 `self.notify_event`。

- [ ] **Step 4: 测试通过并提交**：`python -m unittest tests.test_subscription_automation tests.test_transfer -v`；commit `feat: auto-check subscriptions on schedule`。

---

### Task 3: 通知挂钩（新订阅、手动转存）

**Files:**
- Modify: `app/service.py`（`add_subscription`、`submit_subscription_resource`）
- Modify: `app/static/app.js`（转存请求带 `subscription_id`）
- Test: `tests/test_subscription_automation.py`

- [ ] **Step 1: 写测试**
  - 打开 `new_subscription` 事件，patch `notify_event`，调用 `add_subscription`（新条目）→ 通知一次；重复订阅不通知。
  - 打开 `manual_transfer` 事件，patch `p115_cookies`（返回真）、`submit_transfer_link`、`notify_event`；调用 `submit_subscription_resource({"url": "magnet:?xt=urn:btih:abc", "title": "测试", "subscription_id": "movie-1"})` → 通知一次；不传 `subscription_id` 不通知。
- [ ] **Step 2: 运行确认失败**。
- [ ] **Step 3: 实现**
  - `add_subscription`：仅当本次新增（`not already`）且事件开启 → `notify_event("新订阅：...", ...)`。
  - `submit_subscription_resource`：读 `subscription_id`，成功转存后若该 id 存在且事件开启 → `notify_event("已提交资源：...", ...)`。
  - 前端 `transferSubscriptionResource` 请求体加 `subscription_id: state.modal?.type === "subscription-detail" ? (state.modal.id || "") : ""`。
- [ ] **Step 4: 测试通过并提交**：commit `feat: notify subscription events`。

---

### Task 4: 前端标签、设置页与订阅状态

**Files:**
- Modify: `app/static/app.js`、`app/static/styles.css`
- 测试：`node --check app/static/app.js`

- [ ] **Step 1: 标签与旧偏好迁移**
  - `subscriptionTab` 偏好：`settings` → `sources`；只接受 `subscriptions/automation/sources`，否则 `subscriptions`。
  - `subscriptionsViewHtml`：`tab` 校验三值；标签数组改为：
    ```js
    [["subscriptions","sparkles","影视订阅"], ["automation","sliders","订阅设置"], ["sources","settings","订阅源"]]
    ```
    content：`sources` → `subscriptionSettingsViewHtml()`、`automation` → `subscriptionAutomationViewHtml(data)`、否则 `subscriptionDiscoverViewHtml(data)`。
  - `switch-subscription-tab` 允许三值。
  - 浏览器轮询 render 条件 `settings` → `sources`。
  - `subscriptionSettingsViewHtml` 的 `<h2>订阅设置</h2>` → `<h2>订阅源</h2>`。
- [ ] **Step 2: 新设置页**
  - 新增 `subscriptionAutomationViewHtml(data)`：五组面板（检查计划、资源筛选、洗版、通知、节流与限额），表单 id `subscription-automation-form`，保存按钮 `data-action="save-subscription-automation"`。
  - 控件：开关用 checkbox + `.switch`；节奏/电影开始/优先级用 radio + `.automation-segments`；数字用 `<input type="number">`；排除词/自定义优先级用文本；通知事件用 checkbox chips（phase 2 事件加 `disabled` 和“第二期”标记）；洗版与第二期限额加“第二期生效”说明。
  - `saveSubscriptionAutomation(button)`：用 `FormData` 读表单，构造与后端一致的对象；POST `/api/subscriptions/automation`；成功后 `state.subscriptions.automation = data`，再拉一次 `/api/subscriptions`（或直接重渲染用返回值），`showToast`，`render`。
    - 简化：POST 返回设置，更新 `state.subscriptions.automation = data.automation`，`render()`。
  - 点击处理 `case "save-subscription-automation": await saveSubscriptionAutomation(actionEl); break;`。
- [ ] **Step 3: 订阅卡片状态**
  - 在 `subscription-card-subscribed` 的 `subscription-card-actions` 前加一行（有 `last_check_at` 时）：
    `上次检查 {formatDateTime(last_check_at, true)} · {last_check_message || last_check_result}`。
- [ ] **Step 4: 样式**
  - `.subscription-automation-form`、`.automation-panel`、`.automation-row`、`.automation-segments`、`.automation-switch`、`.automation-chips`、`.automation-chip`、`.automation-note` 等，适配亮/暗主题和窄屏。
- [ ] **Step 5: 检查**
  - `node --check app/static/app.js` 通过；提交 `feat: add subscription automation settings page`。

---

### Task 5: 全量检查、评审与推送

- [ ] `python -m unittest discover -s tests`：仅剩宿主机 Python 3.11 的 `test_browser_runtime` 环境错误（项目镜像 3.12 通过）。
- [ ] `node --check app/static/app.js`。
- [ ] 提交文档（spec/plan）、推送 main、确认 Actions test/docker 成功、镜像更新。
- [ ] 真实/手动验证：开启「定时检查」后观察订阅日志和卡片状态；确认没有自动转存/扣积分。
