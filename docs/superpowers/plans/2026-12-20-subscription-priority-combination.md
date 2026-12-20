# Subscription Priority Combination Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让洗版策略和优先关键词可以同时参与订阅资源排序，并把互斥的三选一优先级改为独立开关。

**Architecture:** 订阅设置保存 `filters.use_wash`（默认 false）和始终生效的 `filters.custom_priority`；读取旧设置时把旧的 `priority=wash` 迁移为 `use_wash=true`。排序函数先计算关键词命中顺序，再叠加洗版策略优先级/画质，最后按分享类型和原顺序稳定排序。前端把三选一替换为独立的「跟随洗版策略」开关。

**Tech Stack:** Python/SQLite 设置归一化、纯函数 `subscription_rules.filter_and_rank`、原生 JavaScript。

**Spec:** `docs/superpowers/specs/2026-12-20-subscription-priority-combination-design.md`

## Global Constraints

- 不改变洗版 YAML 格式、媒体整理排序规则和来源查询。
- 排除关键词、字幕、大小、前 N 条过滤仍先于排序。
- 旧设置可读取：旧 `priority=wash` 迁移为 `use_wash=true`，旧 `basic/custom` 迁移为 `use_wash=false`，关键词文本保留。
- 洗版策略解析失败或没有适用策略时回退基础排序，但关键词仍生效。
- 前端验证使用 `node --check app/static/app.js`。

## Review Focus

- 旧设置 `priority=wash` 必须变成 `use_wash=true`，且旧 `priority` 不再返回。
- 只有洗版策略时排序与原来一致；只有关键词时关键词优先；两者同时时关键词先于洗版策略。
- 洗版策略缺失或解析失败时，关键词仍然生效。
- 前端保存请求发送 `use_wash` 和 `custom_priority`，不再发送 `priority`；界面可以同时开启洗版和填写关键词。
- 排除关键词在开启洗版与关键词时仍然先过滤。

---

### Task 1: 独立洗版开关与旧设置迁移

**Files:**
- Modify: `app/service.py`
- Modify: `tests/test_transfer.py`
- Modify: `tests/test_subscription_automation.py`

**Interfaces:**
- `filters.use_wash: bool`，默认 `False`。
- `filters.custom_priority: str` 始终生效。
- `filters.priority` 不再出现在设置返回值中。
- `_merge_subscription_automation` 在旧设置缺少 `use_wash` 时按旧 `priority` 迁移。

- [ ] **Step 1: 写设置与迁移测试**

在 `tests/test_transfer.py` 的 `test_subscription_automation_settings_validate_and_save` 更新：

```python
self.assertFalse(initial["filters"]["use_wash"])
self.assertNotIn("priority", initial["filters"])
```

更新保存断言，并增加迁移测试：

```python
def test_legacy_priority_wash_migrates_to_use_wash(self) -> None:
    import json

    with self.service.db() as conn:
        conn.execute(
            "INSERT INTO meta (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (
                "subscription_automation_settings",
                json.dumps(
                    {
                        "filters": {
                            "priority": "wash",
                            "custom_priority": "FRDS,中字",
                        }
                    }
                ),
            ),
        )
    saved = self.service.get_subscription_automation_settings()
    self.assertTrue(saved["filters"]["use_wash"])
    self.assertEqual(saved["filters"]["custom_priority"], "FRDS,中字")
    self.assertNotIn("priority", saved["filters"])

    with self.service.db() as conn:
        conn.execute(
            "UPDATE meta SET value = ? WHERE key = ?",
            (
                json.dumps(
                    {"filters": {"priority": "custom", "custom_priority": "中字"}}
                ),
                "subscription_automation_settings",
            ),
        )
    saved = self.service.get_subscription_automation_settings()
    self.assertFalse(saved["filters"]["use_wash"])
    self.assertEqual(saved["filters"]["custom_priority"], "中字")
```

在保存请求的 `filters` 中使用 `use_wash: True`，并断言返回的 `use_wash` 为 true。

- [ ] **Step 2: 运行测试确认失败**

Run: `python3 -m unittest tests.test_transfer -v`
Expected: `use_wash` 不存在，旧 `priority` 仍返回。

- [ ] **Step 3: 实现设置字段和迁移**

在 `app/service.py`：

- `_subscription_automation_defaults()` 的 `filters` 删除 `priority`，增加 `"use_wash": False`。
- `_normalize_subscription_automation()` 删除 `priority` 的 `_automation_choice`，增加：
  ```python
  "use_wash": _automation_bool(
      filters.get("use_wash", d_filters["use_wash"]),
      d_filters["use_wash"],
      "跟随洗版策略",
      strict,
  ),
  ```
- `_merge_subscription_automation()` 在遍历字段时处理旧数据：
  ```python
  if section == "filters" and "use_wash" not in base_section and "use_wash" not in override_section:
      legacy_priority = str(base_section.get("priority") or "")
      merged[section]["use_wash"] = legacy_priority == "wash"
  ```
  只读取旧 `priority`，不把它写入新结果。

- [ ] **Step 4: 运行测试确认通过**

Run: `python3 -m unittest tests.test_transfer tests.test_subscription_automation -v`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add app/service.py tests/test_transfer.py tests/test_subscription_automation.py
git commit -m "feat: make wash priority an independent setting"
```

---

### Task 2: 关键词与洗版组合排序

**Files:**
- Modify: `app/subscription_rules.py`
- Modify: `app/service.py`
- Modify: `tests/test_subscription_rules.py`
- Modify: `tests/test_subscription_automation.py`

**Interfaces:**
- `filter_and_rank` 读取 `filters.use_wash`；为兼容旧调用也接受 `priority == "wash"`，但新界面只发送 `use_wash`。
- 排序键：关键词优先级、洗版优先级、洗版画质评分、分享类型、原索引。
- 没有洗版策略/未开启洗版时：关键词优先级、基础画质、分享类型、原索引。

- [ ] **Step 1: 写组合排序测试**

在 `tests/test_subscription_rules.py` 增加：

```python
def test_wash_and_keywords_combine_keywords_first(self) -> None:
    from app import organizer

    strategy = organizer.parse_wash_yaml(
        "电影洗版:\n"
        "  media_type: movie\n"
        "  priority_level:\n"
        "    - resource_pix: 1080p\n"
        "    - resource_pix: 2160p\n"
    )[0]
    items = [
        {"title": "Movie 2160p FRDS", "url": "a", "source": "s", "type": "115", "size": ""},
        {"title": "Movie 1080p", "url": "b", "source": "s", "type": "115", "size": ""},
        {"title": "Movie 1080p FRDS", "url": "c", "source": "s", "type": "115", "size": ""},
    ]
    filters = {
        "use_wash": True,
        "custom_priority": "FRDS",
        "min_size_gb": 0,
        "max_size_gb": 0,
        "chinese_subs": False,
        "exclude_words": "",
        "top_n": 0,
    }
    result = subscription_rules.filter_and_rank(
        items,
        filters,
        wash_strategy=strategy,
        subscription={"title": "Movie", "media_type": "movie"},
    )
    self.assertEqual([item["url"] for item in result], ["c", "a", "b"])

def test_keywords_work_without_wash_strategy(self) -> None:
    items = [
        {"title": "Movie 1080p", "url": "1080", "source": "s", "type": "115", "size": ""},
        {"title": "Movie 1080p FRDS", "url": "frds", "source": "s", "type": "115", "size": ""},
    ]
    filters = {
        "use_wash": True,
        "custom_priority": "FRDS",
        "min_size_gb": 0,
        "max_size_gb": 0,
        "chinese_subs": False,
        "exclude_words": "",
        "top_n": 0,
    }
    result = subscription_rules.filter_and_rank(
        items, filters, wash_strategy=None
    )
    self.assertEqual([item["url"] for item in result], ["frds", "1080"])
```

- [ ] **Step 2: 更新服务层洗版开关和排序测试**

在 `tests/test_subscription_automation.py` 增加/调整：

```python
def test_check_uses_wash_when_use_wash_enabled(self) -> None:
    subscription = self._add("movie", "721", "组合排序")
    automation = self._automation(
        filters={"use_wash": True, "custom_priority": "FRDS"},
        limits={"resource_delay_seconds": 0},
    )
    items = [
        {"title": "Movie 1080p", "url": "u1", "source": "s", "type": "115", "size": ""},
        {"title": "Movie 1080p FRDS", "url": "u2", "source": "s", "type": "115", "size": ""},
    ]
    with (
        patch.object(
            self.service,
            "get_subscription_detail",
            return_value={
                "sources": [
                    {"name": "盘搜", "status": "ok", "items": items}
                ]
            },
        ),
        patch.object(self.service, "notify_event") as notify,
        patch.object(
            self.service,
            "_subscription_wash_strategy",
            return_value={"prefer_resolution": "max"},
        ) as strategy,
    ):
        self.service._check_subscription_once(
            subscription, {}, automation, datetime.now(timezone.utc), 10
        )
    strategy.assert_called_once_with("movie")
    self.assertEqual(notify.call_count, 1)
    self.assertIn("FRDS", notify.call_args.args[1])
```

- [ ] **Step 3: 运行测试确认失败**

Run: `python3 -m unittest tests.test_subscription_rules tests.test_subscription_automation -v`
Expected: `filter_and_rank` 仍按模式互斥，组合排序失败；服务仍只看旧 `priority`。

- [ ] **Step 4: 实现组合排序**

在 `app/subscription_rules.py`：

- 删除 `priority` 和 `custom_mode` 控制：
  ```python
  use_wash = bool(filters.get("use_wash")) or str(filters.get("priority") or "") == "wash"
  wash_mode = use_wash and isinstance(wash_strategy, dict)
  ```
- 所有模式先计算 `custom_rank = _custom_rank(title, custom)`。
- 开启洗版时排序键：
  ```python
  return (
      -custom_rank,
      -wash_rank,
      -wash_score,
      -KIND_RANK.get(str(item.get("type") or ""), 0),
      index,
  )
  ```
- 未开启洗版时排序键：
  ```python
  return (
      -custom_rank,
      -_quality_rank(title),
      -KIND_RANK.get(str(item.get("type") or ""), 0),
      index,
  )
  ```
- 调整 `sort_key` 返回类型注解为 `tuple[int, ...]`。

在 `app/service.py` 的 `_check_subscription_once`：

```python
if filters.get("use_wash") is True or str(filters.get("priority") or "") == "wash":
    wash_strategy = self._subscription_wash_strategy(
        str(subscription.get("media_type") or "")
    )
```

- [ ] **Step 5: 运行测试确认通过**

Run: `python3 -m unittest tests.test_subscription_rules tests.test_subscription_automation -v`
Expected: PASS。

- [ ] **Step 6: 提交**

```bash
git add app/subscription_rules.py app/service.py tests/test_subscription_rules.py tests/test_subscription_automation.py
git commit -m "feat: combine wash priority with keyword ranking"
```

---

### Task 3: 资源优先级界面

**Files:**
- Modify: `app/static/app.js`

**Interfaces:**
- 表单发送 `filters.use_wash` 和 `filters.custom_priority`，不再发送 `filters.priority`。
- 三选一单选项替换为独立的「跟随洗版策略」开关。

- [ ] **Step 1: 更新资源优先级界面**

在 `subscriptionAutomationViewHtml`：

- 删除 `segments("priority", ...)`。
- 在「资源优先级」行中放置：
  ```html
  <label class="automation-chip"><input type="checkbox" name="use_wash" ${filters.use_wash ? "checked" : ""}><span>跟随洗版策略</span></label>
  ```
- 保留「优先关键词」字段 `name="custom_priority"`。
- 说明文案改为：不开启洗版且不填关键词时按基础排序；开启后读取「媒体整理 → 洗版策略」；优先关键词始终生效；两者同时时关键词先比较。
- 删除不再使用的 `segments` 局部函数。

在 `saveSubscriptionAutomation` 的 `filters` 中：

```javascript
use_wash: checked("use_wash"),
```

删除 `priority: formData.get("priority") || "basic"`。

- [ ] **Step 2: 验证前端语法**

Run: `node --check app/static/app.js`
Expected: 退出码 0，无输出。

- [ ] **Step 3: 提交**

```bash
git add app/static/app.js
git commit -m "feat: allow wash and keyword priorities together"
```
