# Subscription Automation Optimization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把订阅检查改为全局 Cron，删除没有执行逻辑的订阅设置，并让资源筛选支持优先/排除关键词和媒体整理的洗版策略。

**Architecture:** 设置归一化继续集中在 `AppService`；调度器只负责判断 Cron 到点、每轮检查全部订阅并按上次检查时间轮转。资源筛选保留纯函数 `subscription_rules.filter_and_rank`，新增可选的洗版策略入参；服务在检查时读取媒体整理 `wash.yaml` 并为当前订阅选择一条策略。

**Tech Stack:** Python 3、SQLite 元数据、现有 `app.cron` 5 字段 Cron 解析、前端原生 JavaScript。

**Spec:** `docs/superpowers/specs/2026-12-20-subscription-automation-optimization-design.md`

## Global Constraints

- 只使用项目现有的 `app.cron` 解析器，不新增 Cron 依赖。
- Cron 按服务器本地时间匹配，使用标准 5 字段表达式；同一分钟只触发一次。
- 不增加后端筛选接口；分类与排序继续在订阅检查时完成。
- 保留旧订阅设置中仍有效的字段；被删除字段在读取时忽略，保存后不再返回。
- 界面中文；字段名和提交信息使用现有英文命名习惯。
- 测试命令使用 `python3 -m unittest ...`；宿主机全量测试使用 `/tmp/sb-venv/bin/python -m unittest discover -s tests`。宿主机 Python 3.11 的 `test_browser_runtime` tarfile 错误是已知环境问题。

## Review Focus

- 同一分钟重复触发 Cron（调度器每 4 秒轮询、进程重启后再次进入同一分钟）：不应重复启动订阅检查。
- 旧设置缺少 `cron`、但 `check.enabled` 为 true：应补默认 Cron 后继续工作，不能被校验拒绝。
- 洗版 YAML 无效、只有带分类限定的策略、或没有匹配媒体类型的策略：应回退基础排序，不能让整个订阅检查失败，也不能混用不同策略的优先级名次。
- 订阅数量超过 `max_subscriptions`：应按最久未检查优先轮转，不能每次只检查同一批订阅。
- 洗版 `priority_level` 使用订阅的标题/年份/TMDB/原始标题时：应能命中；优先关键词只影响自定义模式，排除关键词在所有模式都先过滤。

---

### Task 1: 订阅设置字段与 Cron 校验

**Files:**
- Modify: `app/service.py`（常量、`_subscription_automation_defaults`、`_normalize_subscription_automation`、相关调用）
- Modify: `tests/test_subscription_automation.py`

**Interfaces:**
- 设置结构变为：
  ```python
  {
      "check": {"enabled": bool, "cron": str},
      "filters": {...现有字段不变...},
      "notify": {"events": list[str]},
      "transfer": {...现有字段不变...},
      "limits": {
          "max_subscriptions": int,
          "max_resources": int,
          "resource_delay_seconds": int,
      },
  }
  ```
- 默认 `check = {"enabled": False, "cron": "0 * * * *"}`。

- [ ] **Step 1: 写设置清理和 Cron 校验测试**

在 `tests/test_subscription_automation.py` 的 `SubscriptionAutomationTests` 增加：

```python
def test_removed_settings_are_not_returned(self) -> None:
    saved = self._automation(
        check={
            "enabled": True,
            "cron": "*/30 * * * *",
            "cadence": "custom",
            "after_air_hours": 9,
            "movie_start": "now",
        },
        upgrade={"default_upgrade": False, "upgrade_days": 3},
        limits={
            "max_subscriptions": 3,
            "max_resources": 8,
            "resource_delay_seconds": 0,
            "max_episodes": 9,
            "max_dirs": 9,
            "preview_files": 9,
        },
    )
    self.assertEqual(saved["check"], {"enabled": True, "cron": "*/30 * * * *"})
    self.assertNotIn("upgrade", saved)
    self.assertEqual(
        saved["limits"],
        {
            "max_subscriptions": 3,
            "max_resources": 8,
            "resource_delay_seconds": 0,
        },
    )

def test_cron_is_required_when_enabled_and_validated(self) -> None:
    self.assertEqual(
        self.service.get_subscription_automation_settings()["check"]["cron"],
        "0 * * * *",
    )
    with self.assertRaises(ServiceError):
        self._automation(check={"enabled": True, "cron": ""})
    with self.assertRaises(ServiceError):
        self._automation(check={"enabled": True, "cron": "99 25 * * *"})
    saved = self._automation(check={"enabled": False, "cron": ""})
    self.assertFalse(saved["check"]["enabled"])
    self.assertEqual(saved["check"]["cron"], "")

def test_removed_notify_events_are_not_part_of_defaults(self) -> None:
    events = self.service.get_subscription_automation_settings()["notify"]["events"]
    self.assertEqual(
        events,
        ["new_resources", "new_subscription", "manual_transfer", "long_not_found"],
    )

def test_legacy_enabled_check_gets_default_cron(self) -> None:
    import json

    with self.service.db() as conn:
        conn.execute(
            "INSERT INTO meta (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (
                "subscription_automation_settings",
                json.dumps({"check": {"enabled": True}}),
            ),
        )
    saved = self.service.get_subscription_automation_settings()
    self.assertTrue(saved["check"]["enabled"])
    self.assertEqual(saved["check"]["cron"], "0 * * * *")
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python3 -m unittest tests.test_subscription_automation -v`
Expected: 设置仍包含旧字段或返回未知字段，测试失败。

- [ ] **Step 3: 实现设置清理和校验**

在 `app/service.py`：

- 删除 `SUBSCRIPTION_CADENCE_PRESETS`。
- `SUBSCRIPTION_NOTIFY_EVENTS` 只保留四个仍会产生的事件。
- `_subscription_automation_defaults()` 删除 `cadence`、`new_interval_minutes`、`old_interval_minutes`、`after_air_hours`、`movie_start` 和整个 `upgrade`；`limits` 只保留三个字段；`check` 增加 `"cron": "0 * * * *"`。
- `_normalize_subscription_automation()` 删除 `upgrade` 读取及所有检查节奏、间隔、播出、电影开始字段；校验 `cron`：
  ```python
  try:
      cron_expression = normalize_cron_expression(
          check.get("cron", d_check["cron"])
      )
  except CronError as exc:
      if strict:
          raise ServiceError(str(exc), 400, "invalid_subscription_automation") from exc
      cron_expression = d_check["cron"]
  check_enabled = _automation_bool(...)
  if check_enabled and not cron_expression:
      if strict:
          raise ServiceError(
              "开启定时检查时需要填写 Cron 表达式",
              400,
              "invalid_subscription_automation",
          )
  ```
  禁用时允许空表达式；启用时拒绝空表达式。
- `limits` 归一化只处理 `max_subscriptions`、`max_resources`、`resource_delay_seconds`。
- `_merge_subscription_automation()` 无需改逻辑；它会按默认字段忽略已删除字段。

- [ ] **Step 4: 运行测试确认通过**

Run: `python3 -m unittest tests.test_subscription_automation -v`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add app/service.py tests/test_subscription_automation.py
git commit -m "feat: simplify subscription automation settings"
```

---

### Task 2: Cron 调度与检查轮转

**Files:**
- Modify: `app/service.py`（调度器检查、检查轮次、单订阅检查、删除等待逻辑）
- Modify: `tests/test_subscription_automation.py`

**Interfaces:**
- 新增 `AppService._claim_subscription_check_cron(now: datetime) -> bool`，到点且该分钟未运行过时返回 `True` 并记录分钟。
- `_subscription_check_tick(now: datetime | None = None) -> None` 使用上述判断，记录成功后启动检查线程。
- `_subscription_check_round(automation: dict) -> None` 不再读取 `next_check_at`，检查最久未检查的订阅。
- `_check_subscription_once()` 不再调用 `_subscription_tmdb_detail`、`_subscription_start_gate`、`_subscription_interval_minutes`。

- [ ] **Step 1: 写调度和轮转测试**

在同一测试类增加：

```python
def test_cron_claim_runs_once_per_minute(self) -> None:
    self._automation(check={"enabled": True, "cron": "* * * * *"})
    now = datetime.now().astimezone().replace(second=10, microsecond=0)
    self.assertTrue(self.service._claim_subscription_check_cron(now))
    self.assertFalse(self.service._claim_subscription_check_cron(now))
    self.assertTrue(
        self.service._claim_subscription_check_cron(now + timedelta(minutes=1))
    )

def test_cron_claim_requires_enabled_matching_minute(self) -> None:
    self._automation(check={"enabled": False, "cron": "* * * * *"})
    now = datetime.now().astimezone()
    self.assertFalse(self.service._claim_subscription_check_cron(now))
    self._automation(check={"enabled": True, "cron": "0 0 1 1 *"})
    self.assertFalse(self.service._claim_subscription_check_cron(now))

def test_round_checks_oldest_and_ignores_next_check_at(self) -> None:
    first = self._add("movie", "701", "最新检查")
    second = self._add("movie", "702", "两小时前")
    third = self._add("movie", "703", "三小时前")
    automation = self._automation(
        limits={"max_subscriptions": 2, "resource_delay_seconds": 0}
    )
    now = datetime.now(timezone.utc)
    self.service._save_subscription_state(
        first["id"], {"last_check_at": now.isoformat()}
    )
    self.service._save_subscription_state(
        second["id"],
        {"last_check_at": (now - timedelta(hours=2)).isoformat()},
    )
    self.service._save_subscription_state(
        third["id"],
        {
            "last_check_at": (now - timedelta(hours=3)).isoformat(),
            "next_check_at": (now + timedelta(days=10)).isoformat(),
        },
    )
    checked = []

    def fake_check(subscription, state, *_args):
        checked.append(subscription["id"])
        return {**state, "last_check_at": now.isoformat()}, 0

    with patch.object(
        self.service, "_check_subscription_once", side_effect=fake_check
    ):
        self.service._subscription_check_round(automation)
    self.assertEqual(checked, [third["id"], second["id"]])

def test_check_once_does_not_wait_for_air_or_release(self) -> None:
    subscription = self._add("tv", "711", "测试追更")
    automation = self._automation(
        check={"enabled": True, "cron": "* * * * *"},
        limits={"resource_delay_seconds": 0},
    )
    with patch.object(
        self.service,
        "get_subscription_detail",
        return_value={
            "sources": [
                {"name": "盘搜", "enabled": True, "status": "empty", "items": []}
            ]
        },
    ) as detail:
        state, _ = self.service._check_subscription_once(
            subscription, {}, automation, datetime.now(timezone.utc), 10
        )
    detail.assert_called_once()
    self.assertEqual(state["last_result"], "empty")
    self.assertNotIn("next_check_at", state)
```

这些测试替换掉针对 `after_air_hours`、`movie_start`、`cadence`、`next_check_at` 的旧断言。

- [ ] **Step 2: 运行测试确认失败**

Run: `python3 -m unittest tests.test_subscription_automation -v`
Expected: `_claim_subscription_check_cron` 不存在，且旧测试仍依赖被删除方法。

- [ ] **Step 3: 实现 Cron 触发和轮转**

在 `app/service.py`：

- 增加 `_claim_subscription_check_cron(now)`：
  - 读取设置；`check.enabled` 为 false 或无 Cron 时返回 false。
  - `normalize_cron_expression` 出错时返回 false，不抛出。
  - 用 `now.astimezone()` 调用 `cron_matches`。
  - 用本地时间 `%Y-%m-%dT%H:%M` 作为分钟键；在 `_meta` 中读取/写入 `subscription_check_cron_last_run_at`，相同分钟返回 false。
- 修改 `_subscription_check_tick()` 接受可选 `now`，先检查锁，再判断 `_claim_subscription_check_cron`，成功后才启动 `_subscription_check_round` 线程。
- `_subscription_check_round`：
  - 从 `get_subscriptions()` 读取全部订阅；按 `parse_utc(item.get("last_check_at"))` 从早到晚排序，没有时间的排最前，同时间按 `id` 排序；取 `max_subscriptions`。
  - 删除 `next_check_at` 判断和写入；异常状态只写 `last_check_at`、`last_result`、`last_message`。
- `_check_subscription_once` 删除 TMDB 详情获取、播出/发行门控、检查间隔计算及所有 `next_check_at` 写入；其余通知、转存、去重逻辑不变。
- 删除 `_subscription_start_gate`、`_subscription_interval_minutes`、`_subscription_tmdb_detail`、`_subscription_release_date`、`_automation_date`、`_subscription_tv_last_air_date` 及不再使用的 `date` 导入。
- 保持 `_check_subscription_tick` 在 `_scheduler_loop` 中已有的调用位置。

- [ ] **Step 4: 运行测试确认通过**

Run: `python3 -m unittest tests.test_subscription_automation -v`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add app/service.py tests/test_subscription_automation.py
git commit -m "feat: schedule subscription checks with cron"
```

---

### Task 3: 洗版策略与优先/排除关键词排序

**Files:**
- Modify: `app/subscription_rules.py`
- Modify: `app/service.py`
- Modify: `tests/test_subscription_rules.py`
- Modify: `tests/test_subscription_automation.py`

**Interfaces:**
- 新增 `subscription_rules.select_wash_strategy(strategies: list[dict], media_type: str) -> dict | None`。
- `subscription_rules.filter_and_rank(items, filters, *, wash_strategy=None, subscription=None) -> list[dict]`；旧调用不传新参数时行为不变。
- 新增 `AppService._subscription_wash_strategy(media_type: str) -> dict | None`。

- [ ] **Step 1: 写洗版排序和关键词测试**

在 `tests/test_subscription_rules.py` 增加：

```python
def test_select_wash_strategy_uses_media_type_and_yaml_order(self) -> None:
    strategies = [
        {"name": "分类策略", "media_type": "movie", "categories": ["电影/科幻"]},
        {"name": "电影一", "media_type": "movie", "categories": []},
        {"name": "电影二", "media_type": "movie", "categories": []},
    ]
    selected = subscription_rules.select_wash_strategy(strategies, "movie")
    self.assertEqual(selected["name"], "电影一")
    self.assertIsNone(
        subscription_rules.select_wash_strategy(strategies, "tv")
    )

def test_wash_priority_uses_strategy_preference(self) -> None:
    from app import organizer

    strategy = organizer.parse_wash_yaml(
        "电影洗版:\n  media_type: movie\n  prefer:\n    max_pix: 1080p\n"
    )[0]
    items = [
        {"title": "Movie 4K", "url": "4k", "source": "s", "type": "115", "size": ""},
        {"title": "Movie 1080p", "url": "1080", "source": "s", "type": "115", "size": ""},
    ]
    filters = {
        "priority": "wash",
        "min_size_gb": 0,
        "max_size_gb": 0,
        "chinese_subs": False,
        "exclude_words": "",
        "top_n": 0,
        "custom_priority": "",
    }
    result = subscription_rules.filter_and_rank(
        items, filters, wash_strategy=strategy
    )
    self.assertEqual([item["url"] for item in result], ["1080", "4k"])

def test_wash_without_strategy_falls_back_to_basic(self) -> None:
    items = [
        {"title": "Movie 1080p", "url": "1080", "source": "s", "type": "115", "size": ""},
        {"title": "Movie 4K", "url": "4k", "source": "s", "type": "magnet", "size": ""},
    ]
    filters = {
        "priority": "wash",
        "min_size_gb": 0,
        "max_size_gb": 0,
        "chinese_subs": False,
        "exclude_words": "",
        "top_n": 0,
        "custom_priority": "",
    }
    result = subscription_rules.filter_and_rank(items, filters, wash_strategy=None)
    self.assertEqual([item["url"] for item in result], ["4k", "1080"])

def test_wash_priority_matches_subscription_metadata(self) -> None:
    from app import organizer

    strategy = organizer.parse_wash_yaml(
        "剧集洗版:\n"
        "  media_type: tv\n"
        "  priority_level:\n"
        "    - title: 测试剧\n"
        "      resource_pix: 1080p\n"
        "    - title: 测试剧\n"
    )[0]
    items = [
        {"title": "Show 2160p", "url": "2160", "source": "s", "type": "115", "size": ""},
        {"title": "Show 1080p", "url": "1080", "source": "s", "type": "115", "size": ""},
        {"title": "Show 1080p TC", "url": "tc", "source": "s", "type": "115", "size": ""},
    ]
    filters = {
        "priority": "wash",
        "min_size_gb": 0,
        "max_size_gb": 0,
        "chinese_subs": False,
        "exclude_words": "TC",
        "top_n": 0,
        "custom_priority": "",
    }
    result = subscription_rules.filter_and_rank(
        items,
        filters,
        wash_strategy=strategy,
        subscription={"title": "测试剧", "year": "2026", "tmdb_id": "1", "original_title": "Show", "media_type": "tv"},
    )
    self.assertEqual([item["url"] for item in result], ["1080", "2160"])

def test_custom_priority_keywords_and_exclude_words(self) -> None:
    items = [
        {"title": "Movie 简中", "url": "zh", "source": "s", "type": "115", "size": ""},
        {"title": "Movie 繁中", "url": "cht", "source": "s", "type": "115", "size": ""},
        {"title": "Movie 英字", "url": "en", "source": "s", "type": "115", "size": ""},
        {"title": "Movie 简中 TC", "url": "tc", "source": "s", "type": "115", "size": ""},
    ]
    filters = {
        "priority": "custom",
        "custom_priority": "简中,繁中,英字",
        "min_size_gb": 0,
        "max_size_gb": 0,
        "chinese_subs": False,
        "exclude_words": "TC",
        "top_n": 0,
    }
    result = subscription_rules.filter_and_rank(items, filters)
    self.assertEqual([item["url"] for item in result], ["zh", "cht", "en"])
```

在 `tests/test_subscription_automation.py` 增加服务读取洗版配置的测试：

```python
def test_subscription_wash_strategy_reads_organizer_yaml(self) -> None:
    self.service.update_organizer(
        {
            "wash": {
                "yaml": (
                    "电影洗版:\n"
                    "  media_type: movie\n"
                    "  prefer:\n"
                    "    max_pix: 1080p\n"
                )
            }
        }
    )
    strategy = self.service._subscription_wash_strategy("movie")
    self.assertIsNotNone(strategy)
    self.assertEqual(strategy["prefer_resolution"], "1080p")
    self.assertIsNone(self.service._subscription_wash_strategy("tv"))

def test_invalid_wash_yaml_falls_back_to_basic(self) -> None:
    with patch(
        "app.service.organizer.parse_wash_yaml",
        side_effect=ValueError("bad yaml"),
    ):
        self.assertIsNone(self.service._subscription_wash_strategy("movie"))
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python3 -m unittest tests.test_subscription_rules tests.test_subscription_automation -v`
Expected: `select_wash_strategy` 不存在，`filter_and_rank` 不接受洗版参数，`_subscription_wash_strategy` 不存在。

- [ ] **Step 3: 实现排序和洗版读取**

在 `app/subscription_rules.py`：

- 增加 `select_wash_strategy`：跳过带 `categories` 的策略；`media_type` 为空或等于传入类型才可取；按列表顺序返回第一条，如果没有返回 `None`。
- 导入 `organizer`；保留现有 `_keywords`、`_quality_rank`、`_custom_rank`、大小和字幕过滤。
- `filter_and_rank` 增加仅关键字参数 `wash_strategy` 和 `subscription`。
- `priority == "wash"` 且存在策略时，每个候选按以下顺序排序：
  - 用 `organizer.parse_media_filename(title)` 获取资源标题元数据，再把订阅的 `title`、`year`、`tmdb_id`、`original_title`（写入 `en_title`）和 `media_type` 覆盖进去。
  - 用现有 `_wash_priority_rank` 计算优先级，用 `_quality_score` 计算策略偏好；排序键为 `(-wash_rank, -wash_score, -KIND_RANK, 原索引)`。
  - 不改变现有 `basic` 和 `custom` 的排序键；`custom` 仍使用 `custom_priority`。
- 排除关键词、字幕、大小、`top_n` 在三种模式下都先执行。

在 `app/service.py`：

- 在读取 `raw_items` 后，若 `filters["priority"] == "wash"`，调用 `self._subscription_wash_strategy(media_type)`；没有策略时传入 `None`，由 `filter_and_rank` 回退到基础排序。
- `_subscription_wash_strategy` 读取 `organizer_config` 的 `wash.yaml`，使用 `organizer.parse_wash_yaml`；解析异常时记录 `subscription` 警告并返回 `None`，不抛出到检查流程。
- 将 `subscription` 和 `wash_strategy` 传给 `subscription_rules.filter_and_rank`。

- [ ] **Step 4: 运行测试确认通过**

Run: `python3 -m unittest tests.test_subscription_rules tests.test_subscription_automation -v`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add app/subscription_rules.py app/service.py tests/test_subscription_rules.py tests/test_subscription_automation.py
git commit -m "feat: rank subscription resources with wash strategy"
```

---

### Task 4: 订阅设置界面

**Files:**
- Modify: `app/static/app.js`

**Interfaces:**
- 保存请求的 `check` 只包含 `enabled`、`cron`；`filters` 字段名保持 `priority`、`custom_priority`、`exclude_words` 等；`limits` 只包含三个保留字段。
- 新增前端函数 `refreshSubscriptionCronPreview()`，使用现有 `/api/sync/cron/preview`，渲染 `subscription-check-cron-next-list`。

- [ ] **Step 1: 更新界面**

在 `subscriptionAutomationViewHtml`：

- 分区列表删除「洗版」；删除 `const upgrade`。
- “检查计划”只保留「启用定时检查」和 Cron 输入：
  - 输入框 `id="subscription-check-cron" name="cron"`，默认显示 `check.cron || "0 * * * *"`。
  - 下方放 `form-error#subscription-check-cron-error` 和 `cron-next-lines#subscription-check-cron-next-list`。
  - 说明文案改为按 Cron 检查所有订阅，以及自动转存由「自动转存」控制。
- 删除检查节奏、新集/老集间隔、播出后开始找、电影开始找整块界面。
- 资源筛选：
  - 「自定义优先级」改为「优先关键词」，输入框名保持 `custom_priority`，占位示例 `简繁英,中字,FRDS`。
  - 「排除词」改为「排除关键词」，输入框名保持 `exclude_words`，占位示例 `TC,枪版,CAM`。
  - 优先级说明写明「跟随洗版策略」读取「媒体整理 → 洗版策略」，优先关键词只在自定义模式生效，排除关键词所有模式生效。
- 删除整个「洗版」面板、洗版说明和对应 JS 变量。
- 通知只保留四项 chip：发现新资源、新订阅、提交了资源、长期找不到；删除第二期事件和说明。
- 限额删除「一轮最多检查集数」「列分享最多进」「先看几条分享的文件」；「资源之间歇」改为「订阅之间歇」，说明只用于两个订阅检查之间。
- `saveSubscriptionAutomation` 的 payload 同步删除 `upgrade`、检查节奏字段和三项目录/集数限额字段。

- [ ] **Step 2: 增加 Cron 预览**

在 `app/static/app.js`：

- 在现有 Cron 定时器附近增加 `subscriptionCronPreviewTimer`。
- 增加 `refreshSubscriptionCronPreview()`：读取输入，调用 `/api/sync/cron/preview?expression=...`，填充 `cron-next-lines`；失败时显示 `subscription-check-cron-error`。
- 输入 `subscription-check-cron` 时防抖 400ms 刷新；Cron 输入为空时显示空提示。
- 在订阅自动化页面渲染后触发一次预览（在 `render()` 调用 `renderApp()` 后判断当前存在该输入即可），使已保存的 Cron 打开页面就能看到未来运行时间。

- [ ] **Step 3: 验证前端语法**

Run: `node --check app/static/app.js`
Expected: 退出码 0，无输出。

- [ ] **Step 4: 提交**

```bash
git add app/static/app.js
git commit -m "feat: configure cron and filter subscription resources"
```

---

## Self-Review

- Spec coverage: Cron 设置、校验、每分钟去重、全部订阅轮转、删除等待逻辑、洗版排序、订阅元数据、关键词过滤、删除无用面板和字段、Cron 预览均有对应任务。
- Type consistency: `check.cron` 在设置、调度和前端 Cron 预览中一致；`filter_and_rank` 的 `wash_strategy`/`subscription` 只在 Task 3 之后使用；`_claim_subscription_check_cron` 只有 Task 2 的调度和测试引用。
- Review Focus 每项都有测试：同一分钟去重、旧设置默认 Cron、洗版异常回退、订阅轮转、元数据与排除词。
