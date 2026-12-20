# 签到 Cron 调度 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** RE0 / 颠影的自动签到改用 5 段 Cron，并在签到设置下方显示未来 5 次运行时间。

**Architecture:** 复用 `app/cron.py` 的校验/匹配/未来时间计算和现有 `/api/sync/cron/preview`；签到配置从 `time` 改为 `cron`，旧配置读取时自动迁移；调度器按 Cron 匹配，保留失败后每小时重试；前端把时间选择框换成 Cron 文本框 + 未来 5 次列表。

**Tech Stack:** Python 3.12 `AppService`、`unittest`、原生 JS/CSS。

**Spec:** `docs/superpowers/specs/2026-12-20-checkin-cron-design.md`

## Global Constraints

- 只改 RE0 / 颠影签到；115 签到、媒体同步 Cron、签到执行和日志逻辑不动。
- 不引入新依赖；复用 `/api/sync/cron/preview`，不新增签到专用预览接口。
- 保留“当天只成功签到一次”“失败后每小时重试”的语义。
- 旧 `time` 配置读取时自动迁移为 `分 时 * * *`，不需要手动迁移。
- 前端只改 `app/static/app.js`、`app/static/styles.css`，完成后运行 `node --check app/static/app.js`。

## Review Focus

- 保存后的 Cron 规范化结果就是调度器使用的表达式，未来 5 次列表与计划时间一致。
- 旧 `time` 配置迁移后仍按原时间触发；新保存的配置不再包含 `time` 依赖。
- 非法或空 Cron 不保存、不触发；校验失败不破坏已有 `enabled` / `mode` / `last_done`。
- 调度同一分钟不重复触发；计划时间已过且当天未成功时满一小时重试；非计划日不重试；当天成功后不执行。
- 前端初始列表、输入实时预览、保存后刷新一致；启用开关、签到方式切换和手动签到不受影响。

---

### Task 1: 后端签到配置改为 Cron 并返回未来 5 次

**Files:**
- Modify: `app/service.py`（`_load_checkin_config`、`get_source_checkins`、`update_source_checkin`，新增 `_checkin_cron_next_runs`）
- Test: `tests/test_transfer.py`

**Interfaces:**
- `_load_checkin_config(source: str) -> dict`：返回的 dict 含 `cron: str`（默认 `"0 8 * * *"`），不含 `time`。
- `get_source_checkins() -> dict`：每个来源含 `cron: str`、`cron_next_runs: list[str]`（ISO 时间，未来 5 次）。
- `update_source_checkin(payload) -> dict`：接受 `{"source", "cron"}`，规范化后保存；非法/空返回
  `ServiceError(..., 400, "invalid_checkin_cron")`。
- `_checkin_cron_next_runs(expression: str) -> list[str]`：返回未来 5 次 ISO 字符串；空/非法返回 `[]`。

- [ ] **Step 1: 写失败的测试**

在 `tests/test_transfer.py` 的 `TransferServiceTests` 中：

把 `test_source_checkin_config_and_manual_run` 里的
`self.service.update_source_checkin({"source": "re0", "time": "09:35"})`
改为：

```python
        timed = self.service.update_source_checkin(
            {"source": "re0", "cron": "35 9 * * *"}
        )
        self.assertEqual(timed["re0"]["cron"], "35 9 * * *")
        self.assertEqual(len(timed["re0"]["cron_next_runs"]), 5)
        self.assertTrue(all(isinstance(item, str) for item in timed["re0"]["cron_next_runs"]))
```

在 `initial` 断言处补：

```python
        self.assertEqual(initial["re0"]["cron"], "0 8 * * *")
        self.assertNotIn("time", initial["re0"])
```

新增两个测试：

```python
    def test_source_checkin_cron_validation_and_legacy_time(self) -> None:
        with self.service.db() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                (
                    "re0_checkin_config",
                    json.dumps({"enabled": True, "time": "09:35"}),
                ),
            )
        migrated = self.service.get_source_checkins()
        self.assertEqual(migrated["re0"]["cron"], "35 9 * * *")
        self.assertTrue(migrated["re0"]["enabled"])
        self.assertNotIn("time", migrated["re0"])
        with self.assertRaises(ServiceError) as invalid:
            self.service.update_source_checkin({"source": "re0", "cron": "61 * * * *"})
        self.assertEqual(invalid.exception.code, "invalid_checkin_cron")
        with self.assertRaises(ServiceError) as empty:
            self.service.update_source_checkin({"source": "re0", "cron": ""})
        self.assertEqual(empty.exception.code, "invalid_checkin_cron")
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m unittest tests.test_transfer.TransferServiceTests.test_source_checkin_config_and_manual_run tests.test_transfer.TransferServiceTests.test_source_checkin_cron_validation_and_legacy_time -v`
Expected: 失败（`time` 被忽略 / `cron` 不存在 / 非法值未报错）。

- [ ] **Step 3: 实现配置与预览**

在 `_load_checkin_config` 的 `base` 中加入 `"cron": "0 8 * * *"` 替换掉 `"time": "08:00"`；在把 `payload` 复制进 `base` 之后加入旧值迁移：

```python
        if isinstance(payload, dict) and not str(base.get("cron") or "").strip():
            legacy_time = str(payload.get("time") or "").strip()
            match = re.fullmatch(r"([01]\d|2[0-3]):([0-5]\d)", legacy_time)
            if match:
                base["cron"] = f"{int(match.group(2))} {int(match.group(1))} * * *"
```

在 `get_source_checkins` 中把 `result[source]` 里旧的 `"hour"`、`"time"` 两行去掉，换成：

```python
                "cron": str(config.get("cron") or "0 8 * * *"),
                "cron_next_runs": self._checkin_cron_next_runs(
                    str(config.get("cron") or "")
                ),
```

新增方法：

```python
    def _checkin_cron_next_runs(self, expression: str) -> list[str]:
        try:
            normalized = normalize_cron_expression(expression)
            if not normalized:
                return []
            return [
                item.isoformat()
                for item in cron_next_runs(normalized, datetime.now().astimezone(), 5)
            ]
        except CronError:
            return []
```

在 `update_source_checkin` 中删除 `if "time" in payload:` 整块，换成：

```python
        if "cron" in payload:
            try:
                cron = normalize_cron_expression(payload.get("cron"))
            except CronError as exc:
                raise ServiceError(
                    f"签到 Cron 表达式格式有误：{exc}", 400, "invalid_checkin_cron"
                ) from exc
            if not cron:
                raise ServiceError("签到 Cron 表达式不能为空", 400, "invalid_checkin_cron")
            config["cron"] = cron
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m unittest tests.test_transfer.TransferServiceTests.test_source_checkin_config_and_manual_run tests.test_transfer.TransferServiceTests.test_source_checkin_cron_validation_and_legacy_time -v`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add app/service.py tests/test_transfer.py
git commit -m "feat: store checkin schedule as cron"
```

---

### Task 2: 调度器按 Cron 触发并保留每小时重试

**Files:**
- Modify: `app/service.py`（`_scheduled_checkins_tick`，新增 `_checkin_due_now`、`_checkin_cron_due_today`；顶部 `datetime` 导入加 `timedelta`）
- Test: `tests/test_transfer.py`

**Interfaces:**
- `_checkin_due_now(config: dict, now: datetime, last_attempt: float) -> bool`
- `_checkin_cron_due_today(expression: str, now: datetime) -> bool`
- `_scheduled_checkins_tick() -> None`（签名不变）
- `last_attempt` 为 epoch 秒；`now` 为朴素本地时间。

- [ ] **Step 1: 写失败的测试**

在 `tests/test_transfer.py` 顶部导入 `datetime`（如未导入），并新增：

```python
    def test_checkin_cron_due_rules(self) -> None:
        config = {"enabled": True, "cron": "0 8 * * *"}
        monday = datetime(2026, 1, 5, 8, 0)
        self.assertFalse(
            self.service._checkin_due_now(config, monday.replace(hour=7, minute=59), 0.0)
        )
        self.assertTrue(self.service._checkin_due_now(config, monday, 0.0))
        self.assertFalse(
            self.service._checkin_due_now(config, monday, monday.timestamp())
        )
        self.assertFalse(
            self.service._checkin_due_now(
                config, monday.replace(hour=8, minute=30), monday.timestamp()
            )
        )
        self.assertTrue(
            self.service._checkin_due_now(
                config, monday.replace(hour=9, minute=1), monday.timestamp()
            )
        )
        weekday = {"enabled": True, "cron": "0 8 * * 1"}
        self.assertFalse(
            self.service._checkin_due_now(
                weekday, datetime(2026, 1, 6, 9, 1), monday.timestamp()
            )
        )
        self.assertFalse(
            self.service._checkin_due_now(
                {"enabled": False, "cron": "0 8 * * *"}, monday, 0.0
            )
        )
        self.assertFalse(
            self.service._checkin_due_now(
                {"enabled": True, "cron": "bad"}, monday, 0.0
            )
        )

    def test_scheduled_checkin_uses_cron(self) -> None:
        self.service.update_source_checkin(
            {"source": "re0", "enabled": True, "cron": "0 8 * * *"}
        )

        class FakeDateTime(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2026, 1, 5, 8, 0, 30)

        class FakeThread:
            def __init__(self, target=None, **kwargs):
                self.target = target

            def start(self):
                self.target()

        with patch("app.service.datetime", FakeDateTime), patch.object(
            self.service, "_checkin_blocked", return_value=""
        ), patch.object(
            self.service,
            "_execute_checkin_locked",
            return_value={"ok": True, "message": "ok"},
        ) as run, patch("app.service.threading.Thread", FakeThread):
            self.service._scheduled_checkins_tick()
            self.service._scheduled_checkins_tick()
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0], "re0")
        self.assertTrue(run.call_args.kwargs.get("scheduled"))
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m unittest tests.test_transfer.TransferServiceTests.test_checkin_cron_due_rules tests.test_transfer.TransferServiceTests.test_scheduled_checkin_uses_cron -v`
Expected: `AttributeError`（`_checkin_due_now` 不存在）/ 第二次 `_scheduled_checkins_tick` 仍按旧时间逻辑运行。

- [ ] **Step 3: 实现调度判断与触发**

在 `app/service.py` 顶部把 `from datetime import datetime, timezone` 改为包含 `timedelta`。

新增：

```python
    def _checkin_cron_due_today(self, expression: str, now: datetime) -> bool:
        try:
            normalized = normalize_cron_expression(expression)
            if not normalized:
                return False
            day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
            runs = cron_next_runs(normalized, day_start - timedelta(minutes=1), 1)
        except CronError:
            return False
        return bool(runs) and runs[0].date() == now.date() and runs[0] <= now

    def _checkin_due_now(self, config: dict, now: datetime, last_attempt: float) -> bool:
        if not config.get("enabled"):
            return False
        expression = str(config.get("cron") or "")
        if not expression:
            return False
        try:
            if cron_matches(expression, now):
                if last_attempt > 0 and int(last_attempt // 60) == int(
                    now.timestamp() // 60
                ):
                    return False
                return True
            if last_attempt > 0 and now.timestamp() - last_attempt < 3600:
                return False
            return self._checkin_cron_due_today(expression, now)
        except CronError:
            return False
```

把 `_scheduled_checkins_tick` 循环体开头的 enabled / `HH:MM` / 一小时判断替换为：

```python
        for source in ("re0", "dian"):
            config = self._load_checkin_config(source)
            if config.get("last_done") == today:
                continue
            last_attempt = float(self._checkin_last_attempt.get(source) or 0.0)
            if not self._checkin_due_now(config, now, last_attempt):
                continue
            if self._checkin_blocked(source):
                self._checkin_last_attempt[source] = now.timestamp()
                continue
            lock = self._checkin_locks[source]
            if not lock.acquire(blocking=False):
                continue
            self._checkin_last_attempt[source] = now.timestamp()
```

后面的 worker 线程逻辑保持不变。

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m unittest tests.test_transfer.TransferServiceTests.test_checkin_cron_due_rules tests.test_transfer.TransferServiceTests.test_scheduled_checkin_uses_cron -v`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add app/service.py tests/test_transfer.py
git commit -m "feat: schedule checkin with cron"
```

---

### Task 3: 签到卡片改为 Cron 输入与未来 5 次预览

**Files:**
- Modify: `app/static/app.js`（签到卡片、`saveSourceCheckinTime` 等、预览逻辑、事件绑定）
- Modify: `app/static/styles.css`（Cron 输入框样式）
- 测试：无 JS 单测；`node --check app/static/app.js`

**Interfaces:**
- 复用 `cronNextRunsHtml(runs)`（`app/static/app.js` 已有）与 `/api/sync/cron/preview?expression=...`。
- 新增 `refreshSourceCronPreview() -> Promise<void>`、`saveSourceCheckinCron(source, cron, input)`。
- 元素 id：`source-checkin-cron`、`source-checkin-cron-next-list`、`source-checkin-cron-error`。

- [ ] **Step 1: 改签到卡片**

在签到卡片渲染（`const timeValue = checkin.time || "08:00";` 附近）：

1. `const timeValue = checkin.time || "08:00";` → `const cronValue = checkin.cron || "0 8 * * *";`
2. 描述改为：`按 Cron 表达式自动签到，失败后每小时重试，也可以手动执行。`
3. 把时间行替换为：

```js
                  <div class="subscription-checkin-time-row">
                    <span class="subscription-checkin-time-copy"><strong>Cron 表达式</strong><small>5 段：分 时 日 月 周</small></span>
                    <input id="source-checkin-cron" class="subscription-checkin-cron-input" data-source="${sourceKey}" type="text" value="${esc(cronValue)}" placeholder="0 8 * * *" spellcheck="false" autocomplete="off" aria-label="签到 Cron 表达式">
                  </div>
                  <div class="cron-preview">
                    <div class="cron-preview-head">${icon("clock", 15)}<span>未来 5 次运行时间</span><small>浏览器本地时区</small></div>
                    <div class="form-error" id="source-checkin-cron-error" role="alert" hidden></div>
                    <ol class="cron-next-list" id="source-checkin-cron-next-list">${cronNextRunsHtml(checkin.cron_next_runs || [])}</ol>
                  </div>
```

- [ ] **Step 2: 替换保存函数与事件**

把 `saveSourceCheckinTime(source, time, input)` 整段替换为：

```js
  async function saveSourceCheckinCron(source, cron, input) {
    if (!source || !cron) return;
    if (input) input.disabled = true;
    try {
      state.sourceCheckins = await api("/api/subscriptions/checkin/config", {
        method: "POST",
        body: { source, cron },
      });
      showToast("签到 Cron 已保存", "success");
      render();
    } catch (error) {
      if (error.status !== 401) showToast(error.message || "保存签到 Cron 失败", "error");
      if (input && document.body.contains(input)) input.disabled = false;
    }
  }
```

`change` 监听里把 `source-checkin-time` 分支换成：

```js
    if (target instanceof HTMLInputElement && target.id === "source-checkin-cron") {
      await saveSourceCheckinCron(target.dataset.source || "", target.value.trim(), target);
      return;
    }
```

在 `cronPreviewTimer` 附近增加 `let sourceCronPreviewTimer = null;`，并在 `refreshCronPreview` 后增加：

```js
  async function refreshSourceCronPreview() {
    const input = document.getElementById("source-checkin-cron");
    const list = document.getElementById("source-checkin-cron-next-list");
    const errorEl = document.getElementById("source-checkin-cron-error");
    if (!input || !list) return;
    const expression = input.value.trim();
    if (errorEl) {
      errorEl.textContent = "";
      errorEl.hidden = true;
    }
    if (!expression) {
      list.innerHTML = cronNextRunsHtml([]);
      return;
    }
    try {
      const data = await api(
        `/api/sync/cron/preview?expression=${encodeURIComponent(expression)}`
      );
      const current = document.getElementById("source-checkin-cron");
      if (!current || current.value.trim() !== expression) return;
      list.innerHTML = cronNextRunsHtml(data.next_runs || []);
    } catch (error) {
      const current = document.getElementById("source-checkin-cron");
      if (!current || current.value.trim() !== expression) return;
      list.innerHTML = cronNextRunsHtml([]);
      if (errorEl) {
        errorEl.textContent = error.message || "Cron 表达式格式有误";
        errorEl.hidden = false;
      }
    }
  }
```

在 `input` 监听里 `sync-cron` 分支后增加：

```js
    if (target instanceof HTMLInputElement && target.id === "source-checkin-cron") {
      window.clearTimeout(sourceCronPreviewTimer);
      sourceCronPreviewTimer = window.setTimeout(() => refreshSourceCronPreview(), 350);
      return;
    }
```

- [ ] **Step 3: 更新样式**

在 `app/static/styles.css` 中，把仅服务旧时间输入框的
`.subscription-checkin-time-row input[type="time"]*` 规则（4 条）删除，换成：

```css
.subscription-checkin-time-row { flex-wrap: wrap; }
.subscription-checkin-time-row input.subscription-checkin-cron-input { flex: 1 1 150px; width: auto; min-width: 0; height: 36px; padding: 4px 8px; font: 600 13px/1.2 var(--mono); text-align: left; }
```

保留 `.subscription-checkin-time-row`、`.subscription-checkin-time-copy` 的布局样式。

- [ ] **Step 4: 语法检查**

Run: `node --check app/static/app.js`
Expected: 退出码 0。

- [ ] **Step 5: 提交**

```bash
git add app/static/app.js app/static/styles.css
git commit -m "feat: edit checkin schedule with cron"
```

---

### Task 4: 全量检查、评审与推送

- [ ] **Step 1: 运行测试与语法检查**

Run: `python -m unittest tests.test_transfer -v && node --check app/static/app.js`
Expected: 全部 PASS，node 退出码 0。

- [ ] **Step 2: 全量测试**

Run: `python -m unittest discover -s tests`
Expected: 仅剩宿主机 Python 3.11 的 `test_browser_runtime` 环境错误（项目镜像 3.12 通过）。

- [ ] **Step 3: 提交推送并确认 Actions**

```bash
git push origin main
```

确认 GitHub Actions 的 test 和 docker job 成功，镜像 `ghcr.io/daisyyijin/strmbank` 更新。
