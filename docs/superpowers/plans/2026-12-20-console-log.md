# 日志控制台化与订阅登录/签到日志 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把网页「项目日志」页面改成控制台式展示，并让订阅设置的登录、签到等操作都有日志输出。

**Architecture:** 保留现有数据库日志、实时刷新、筛选和清空；只替换前端渲染和样式。后端继续用 `add_log`（同时写 SQLite 和控制台），补上签到开始/跳过日志。

**Tech Stack:** Python 3.12 `AppService`、`unittest`、原生 JS/CSS。

**Spec:** `docs/superpowers/specs/2026-12-20-console-log-design.md`

## Global Constraints

- 不删除网页日志页面，不改变 `add_log` 同时写数据库和控制台的行为。
- 不改变登录、签到、资源查询的实际逻辑，只增加日志。
- 日志页面继续支持级别/来源筛选、搜索、实时刷新、清空。
- 前端只改 `app/static/app.js` 和 `app/static/styles.css`，完成后运行 `node --check app/static/app.js`。
- 不把账号密码写进代码或测试。

## Review Focus

- 日志控制台行的结构是否始终转义（`esc`），多行详情不会破坏 HTML。
- 控制台样式在亮色/暗色主题下都可读，筛选和搜索后的渲染不受影响。
- 新增签到日志不会改变签到结果、不会重复写入结果日志。
- 订阅登录/签到的已有日志和新增日志都通过 `add_log`，因此同时出现在页面和 `docker logs`。

---

### Task 1: 补齐订阅签到日志

**Files:**
- Modify: `app/service.py`（`_execute_checkin_locked`、`run_source_checkin`）
- Test: `tests/test_transfer.py`

**Interfaces:**
- `AppService._execute_checkin_locked(source: str, *, scheduled: bool = False) -> dict`（签名不变）
- `AppService.run_source_checkin(payload: object) -> dict`（签名不变）
- 日志来源仍为 `checkin`

- [ ] **Step 1: 写失败的测试**

在 `tests/test_transfer.py` 的 `TransferServiceTests` 中追加：

```python
    def test_subscription_login_and_checkin_write_logs(self) -> None:
        self.service.update_subscription_settings(
            {
                "providers": {
                    "RE0": {
                        "base_url": "https://re0.example.com",
                        "username": "re0-user",
                        "password": "re0-pass",
                    }
                },
                "browser": {"executable_path": "/opt/chrome"},
            }
        )
        with patch(
            "app.service.re0_browser_operation",
            return_value={"ok": True, "message": "RE0 登录状态正常"},
        ):
            result = self.service.test_subscription_provider(
                {
                    "name": "RE0",
                    "fields": {
                        "base_url": "https://re0.example.com",
                        "username": "re0-user",
                        "password": "re0-pass",
                    },
                }
            )
        self.assertTrue(result["ok"])
        with patch(
            "app.service.re0_browser_checkin",
            return_value={"ok": True, "message": "签到成功，获得 5 积分"},
        ):
            checkin = self.service.run_source_checkin({"source": "re0"})
        self.assertTrue(checkin["ok"])
        skip = self.service.run_source_checkin({"source": "re0"})
        self.assertTrue(skip["ok"])
        messages = [log["message"] for log in self.service.get_logs(50)["logs"]]
        self.assertTrue(any("正在登录资源来源：RE0" in message for message in messages))
        self.assertTrue(any("RE0 登录成功" in message for message in messages))
        self.assertTrue(any("RE0 开始签到" in message for message in messages))
        self.assertTrue(
            any("RE0签到" in message and "签到成功" in message for message in messages)
        )
        self.assertTrue(any("今日已签到，跳过" in message for message in messages))
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m unittest tests.test_transfer.TransferServiceTests.test_subscription_login_and_checkin_write_logs -v`
Expected: 失败在 `RE0 开始签到` 或 `今日已签到，跳过`（登录日志本来就存在）。

- [ ] **Step 3: 实现日志**

在 `_execute_checkin_locked` 开头、`try:` 之前：

```python
        label = "RE0" if source == "re0" else "癫影"
        mode_label = "（赌狗）" if source == "re0" and checkin_config.get("mode") == "gamble" else ""
        action = "赌狗签到" if source == "re0" and checkin_config.get("mode") == "gamble" else "签到"
        self.add_log(
            f"{label} 开始{action}（{'定时' if scheduled else '手动'}）",
            "info",
            "checkin",
        )
```

删除函数后面重复定义的 `label` / `mode_label`（保留结果日志 `f"{label}签到{mode_label}：{message}"`）。

在 `run_source_checkin` 中：

```python
        label = "RE0" if source == "re0" else "癫影"
        if config.get("last_done") == datetime.now().strftime("%Y-%m-%d"):
            self.add_log(f"{label} 今日已签到，跳过", "info", "checkin")
            return {"ok": True, "message": "今日已签到"}
        lock = self._checkin_locks[source]
        if not lock.acquire(blocking=False):
            self.add_log(f"{label} 签到正在进行中，跳过本次请求", "warning", "checkin")
            return {"ok": False, "message": "该来源正在签到，请稍候"}
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m unittest tests.test_transfer.TransferServiceTests.test_subscription_login_and_checkin_write_logs -v`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add app/service.py tests/test_transfer.py
git commit -m "feat: log subscription login and checkin steps"
```

---

### Task 2: 日志页控制台样式

**Files:**
- Modify: `app/static/app.js`
- Modify: `app/static/styles.css`

**Interfaces:**
- `logsTextHtml(logs) -> string` 继续接收日志数组，返回列表 HTML。
- 新函数 `logConsoleLineHtml(log) -> string`；删除不再使用的 `logCardHtml`、`logFlowLineHtml`。
- `updateLogsDom` 的 `logs-meta` 文案改为控制台模式。

- [ ] **Step 1: 替换渲染函数**

在 `app/static/app.js` 中：

1. 增加：
   ```js
   const LOG_CONSOLE_LEVELS = { info: "INFO", success: "SUCCESS", warning: "WARN", error: "ERROR" };
   ```
2. 用 `logConsoleLineHtml` 替换 `logCardHtml`：

```js
  function logConsoleLineHtml(log) {
    const level = ["info", "success", "warning", "error"].includes(log.level) ? log.level : "info";
    const sourceKey = String(log.source || "system");
    const source = LOG_SOURCE_LABELS[sourceKey] || sourceKey;
    const detailText = String(log.detail || "").trim();
    const lines = detailText.split(/\r?\n/).map(compactLogLine).filter(Boolean);
    const detailHtml = lines.length
      ? `<div class="log-console-detail">${lines.map((line) => `<div class="log-console-detail-line">${esc(line)}</div>`).join("")}</div>`
      : "";
    return `<div class="log-console-line log-console-${level}" data-log-id="${esc(log.id || "")}"><span class="log-console-time">${esc(formatDateTime(log.created_at, true))}</span> <span class="log-console-level">${esc(LOG_CONSOLE_LEVELS[level] || String(level).toUpperCase())}</span> <span class="log-console-source">[${esc(source)}]</span> <span class="log-console-message">${esc(log.message || "")}</span>${detailHtml}</div>`;
  }
```
3. `logsTextHtml` 里 `filtered.map(logCardHtml).join("")` 改为 `filtered.map(logConsoleLineHtml).join("")`。
4. 删除 `logFlowLineHtml` 和 `logCardHtml`。
5. `logs-meta` 文案（静态和 `updateLogsDom`）改为 `控制台模式，共 N 条，实时刷新，显示最近 M 条，最新在前`。

- [ ] **Step 2: 更新样式**

在 `app/static/styles.css` 中把 `.logs-page .log-text.log-timeline` 规则改为控制台容器，并增加控制台行样式：

```css
.logs-page .log-text.log-timeline { display: block; max-height: calc(100vh - 360px); min-height: 240px; padding: 12px 14px; color: #c9d1d9; font-family: var(--mono); font-size: 12px; line-height: 1.7; white-space: pre-wrap; background: #0d1117; border: 1px solid #30363d; border-radius: 11px; }
.log-console-line { padding: 1px 0; overflow-wrap: anywhere; }
.log-console-time { color: #8b949e; font-variant-numeric: tabular-nums; }
.log-console-level { display: inline-block; min-width: 62px; margin: 0 4px; font-weight: 700; }
.log-console-source { color: #79c0ff; }
.log-console-info .log-console-level { color: #79c0ff; }
.log-console-success .log-console-level { color: #7ee787; }
.log-console-warning .log-console-level { color: #f2cc60; }
.log-console-error .log-console-level, .log-console-error .log-console-message { color: #ff7b72; }
.log-console-warning .log-console-message { color: #f2cc60; }
.log-console-detail { padding-left: 2ch; color: #8b949e; }
.log-console-detail-line { white-space: pre-wrap; overflow-wrap: anywhere; }
```

删除不再使用的旧卡片样式（`.log-card*`、`.log-level-badge*`、`.log-source-badge`、`.log-time`、`.log-flow-*`、`.log-detail-toggle*`、`.log-detail*`、`.log-list/.log-row/.log-dot/.log-main/.log-head/.log-level/.log-message`）；保留 `.log-empty`、`.log-toolbar`、`.log-search-box`、`.log-level-filters` 等筛选/空状态样式。

- [ ] **Step 3: 语法检查**

Run: `node --check app/static/app.js`
Expected: 退出码 0。

- [ ] **Step 4: 提交**

```bash
git add app/static/app.js app/static/styles.css
git commit -m "feat: render activity logs in console style"
```

---

### Task 3: 全量检查与推送

- [ ] **Step 1: 运行测试与语法检查**

Run: `python -m unittest tests.test_transfer -v && node --check app/static/app.js`
Expected: 全部 PASS，node 退出码 0。

- [ ] **Step 2: 提交推送并确认 Actions**

```bash
git push origin main
```

确认 GitHub Actions 的 test 和 docker job 成功，镜像 `ghcr.io/daisyyijin/strmbank` 更新。
