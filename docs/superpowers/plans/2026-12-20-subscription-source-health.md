# 订阅源定时自检 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 给每个订阅源增加可开关的 Cron 定时自检，定期确认站点可达、登录态有效，并把异常通知给用户。

**Architecture:** 在现有订阅设置页内嵌自检配置；复用现有来源测试、浏览器查询和 Cron 解析。自检按来源加锁并串行执行；结果写入独立元数据；失败首次通知，成功后清除。RE0/颠影允许普通登录验证，观影/不太灵只用保存会话/Token 探测。

**Tech Stack:** Python 3.11+ / SQLite / 线程 / 现有 5 段 Cron 解析；原生 JS；Playwright 可选。

**Spec:** `docs/superpowers/specs/2026-12-20-subscription-source-health-design.md`

## Global Constraints

- 不新增一级导航、独立页面或独立卡片；自检区块放在来源卡片内。
- 开关默认关闭，默认 Cron `0 4 * * *`；5 段 Cron，按系统本地时区。
- 开启/修改 Cron 后不立即执行，下一次从修改之后计算。
- 来源禁用时不执行；配置保留。
- 只检查/提醒，不自动修复；不处理验证码；不触发签到、解锁、转存或积分配置。
- 观影、不太灵不提交登录表单；RE0/颠影允许普通登录验证。
- 同一来源的浏览器操作串行；同一来源自检全局一次只跑一个。
- 失败只在首次时通知，成功后重新计数；使用现有通知渠道，不新增通知设置。
- 手动来源测试成功清除自检异常；手动测试失败不覆盖自检记录。

## Review Focus

- 自检与现有浏览器操作的并发：手动测试、签到、订阅查询、解锁同时发生时，同一来源不能同时打开两个浏览器。
- 配置修改/手动测试/后台自检交错时，自检状态不能丢配置或被旧请求覆盖。
- 站点离线、验证码、账号失效、Token 过期、空结果分别应产生正确状态，不应把网络失败误判为“登录正常”。
- 首次开启、修改 Cron、应用停机恢复后的调度时间不应立即执行或重复执行。
- 来源禁用、自检关闭、通知渠道未配置时不应产生多余通知或副作用。

---

### Task 1: 自检配置、状态与接口

**Files:**
- Modify: `app/service.py`（AppService 初始化、来源自检配置/状态、手动测试联动入口）
- Modify: `app/web.py`（`GET /api/subscriptions/health`、`POST /api/subscriptions/health/config`）
- Test: `tests/test_source_health.py`

**Interfaces:**
- `AppService.get_source_health() -> dict`
  - 返回 `{"sources": {name: {"enabled": bool, "cron": str, "cron_next_runs": list[str], "last_run_at": str, "last_ok": bool|None, "last_status": str, "last_message": str}}}`
- `AppService.update_source_health(payload: dict) -> dict`
- `AppService._load_source_health() -> dict`
- `AppService._save_source_health(data: dict) -> None`

- [ ] **Step 1: 写失败测试**：默认六个来源均为关闭、Cron 默认值；更新 enabled/cron 后回显；非法来源、非法 Cron、启用时空 Cron 抛 `ServiceError`；启用/改 Cron 后 `last_run_at` 被重置；`cron_next_runs` 返回未来 5 次。
- [ ] **Step 2: 运行测试确认失败**：`python3 -m unittest tests.test_source_health -v`。
- [ ] **Step 3: 实现元数据读写和公开方法**：元数据 key `subscription_source_health`；默认值包含 `last_run_at=""`、`last_attempt_at=0`、`last_ok=None`、`last_status=""`、`last_message=""`、`failure_notified=False`；配置修改时用 `normalize_cron_expression`，启用且空 Cron 拒绝；修改 enabled/cron 时把 `last_run_at` 设为 `utc_now()`。
- [ ] **Step 4: 加 web 路由**：GET 列表、POST 配置；沿用现有订阅路由鉴权/CSRF。
- [ ] **Step 5: 运行 Task 1 测试并提交**。

### Task 2: 按来源互斥与手动测试同步

**Files:**
- Modify: `app/service.py`（初始化来源锁与订阅源设置锁、`test_subscription_provider`、`_guanying_provider_search`、`_mukaku_provider_search`、`get_subscription_detail` 的 RE0/颠影分支、`unlock_subscription_resource`/`_unlock_item_from_source`、`start_guanying_captcha`、`verify_guanying_captcha`、订阅源设置写入函数、初始化 `_checkin_locks`）
- Test: `tests/test_source_health.py`

**Interfaces:**
- `AppService._source_operation_locks: dict[str, threading.RLock]`，键为六个来源名。
- `AppService._checkin_locks["re0"] is _source_operation_locks["RE0"]`，`dian` 同理。
- 手动测试成功调用 `AppService._note_source_health_manual_success(name: str) -> None`：写 `last_run_at=utc_now()`、`last_ok=True`、`last_status="ok"`、`last_message="手动登录验证通过"`、`failure_notified=False`。
- 手动测试失败不修改自检记录。

- [ ] **Step 1: 写失败测试**：锁对象共享；手动来源测试成功写自检正常状态；手动测试失败保持原自检状态；`_note_source_health_manual_success` 不清除 Cron/开关。
- [ ] **Step 2: 运行测试确认失败**。
- [ ] **Step 3: 实现锁**：`__init__` 创建来源 RLock；`_checkin_locks` 复用 RE0/颠影 RLock；手动来源测试包锁；观影/不太灵查询方法包锁；RE0/颠影详情查询分支包锁；解锁来源操作（含自动解锁）包锁；验证码启动/校验包锁；订阅源设置读改写使用独立锁。
- [ ] **Step 4: 实现手动测试成功同步自检**：在 `test_subscription_provider` 与验证码登录/刷新成功的公开方法返回成功前调用；失败/需验证码不调用。前端刷新设置时同时刷新 health。
- [ ] **Step 5: 运行 Task 2 测试并提交**。

### Task 3: 自检探测、调度与通知

**Files:**
- Modify: `app/service.py`（探测、调度 tick、状态更新、通知）
- Test: `tests/test_source_health.py`

**Interfaces:**
- `AppService._probe_source_health(name: str, provider: dict) -> dict` 返回 `{"ok": bool, "status": "ok"|"warning"|"error", "message": str}`。
  - 观影：无浏览器/无会话 → warning；`guanying_browser_lookup` 返回 `session_expired` → warning；其他失败 → error；正常 → ok；成功时标记来源已登录。
  - 不太灵：无 Token → warning；`search_source("不太灵影视", provider, "测试")` 的 `ok/empty` → ok；登录/Token/验证/401/403 类 → warning；其他 → error；成功时标记已登录。
  - 盘搜/TG/RE0/颠影：调用 `_test_subscription_provider_impl({"name": name})`；成功 → ok；消息含验证/登录/未配置/人机/Turnstile/Cloudflare → warning；其他 → error。
- `AppService._source_health_due(now: datetime | None = None) -> list[str]`
- `AppService._source_health_tick(now: datetime | None = None) -> None`
- `AppService._run_source_health_check(name: str) -> None`
- 通知/日志在 `_run_source_health_check` 中处理：只在新失败时 `notify_event` 一次，成功后清除 `failure_notified`。

- [ ] **Step 1: 写失败测试**：各来源探测映射（patch `_test_subscription_provider_impl`、`guanying_browser_lookup`、`search_source`）；调度在到期、未到期、首次启用、停机补跑、来源禁用、自检关闭、全局忙碌时的行为；失败通知一次、持续失败不重复、成功后重新计数；自检不调用签到/解锁/转存。
- [ ] **Step 2: 运行测试确认失败**。
- [ ] **Step 3: 实现探测**：按设计分支；所有操作在来源锁内；异常转成 error；不修改订阅状态。
- [ ] **Step 4: 实现调度**：从 `last_run_at` 用 5 段 Cron 计算下一次；到点触发一次；全局 `_source_health_lock` 保证同一时间只跑一个自检；每次 tick 只标记并启动一个到期来源，其余到期来源后续 tick 继续，避免重启时把未执行来源标成已运行；接通 `_scheduler_loop`。
- [ ] **Step 5: 实现状态/通知/日志**：保存 `last_ok/last_status/last_message/last_run_at`；失败首次 log+notify；成功恢复 log；通知用 `notify_event`。
- [ ] **Step 6: 运行 Task 3 测试并提交**。

### Task 4: 来源卡片自检 UI

**Files:**
- Modify: `app/static/app.js`
- Modify: `app/static/styles.css`
- Test: 浏览器手工验证（无自动化 JS 单测）

**Interfaces:**
- `state.sourceHealth = null`
- 初始 `subscriptions` 加载同时请求 `/api/subscriptions/health`。
- `subscriptionSourceHealthHtml(sourceName, health, sourceEnabled) -> string`
- `saveSourceHealth(source, payload, input)`
- `refreshSourceHealthCronPreview()`
- 来源登录按钮在 `health.last_ok === false` 时允许显示/点击「重新登录」。

- [ ] **Step 1: 加载状态**：在订阅视图 Promise.all 中加入 health；state 初始化；手动登录成功后刷新 health。
- [ ] **Step 2: 渲染区块**：来源卡片账号字段下方显示「定时自检」开关、Cron 输入、下次运行、最近状态/消息；不放进 `.subscription-provider-input`，避免被账号表单收集。
- [ ] **Step 3: 交互**：toggle/cron change 自动调用配置 API；Cron 输入匹配 350ms 预览；Enter/blur 保存；错误显示。
- [ ] **Step 4: 登录按钮**：自检失败时解除禁用并显示「重新登录」；成功后恢复。
- [ ] **Step 5: 样式**：只加 `.subscription-health*` 内联样式，不改导航/两栏布局。
- [ ] **Step 6: 验证**：`node --check`；启动临时实例，用 Playwright 拦截 health 配置 API，验证开关/ Cron 保存、状态显示、登录按钮、无横向溢出和 console error；再验证正常页面。
- [ ] **Step 7: 提交**。

### Task 5: 全量验证与交付

- [ ] 运行全部单元测试、`node --check`、Python 编译检查。
- [ ] 确认已知环境错误之外无失败。
- [ ] 更新设计/计划状态；提交并推送；确认 GitHub Actions 成功。
- [ ] 报告部署命令与未验证项。
