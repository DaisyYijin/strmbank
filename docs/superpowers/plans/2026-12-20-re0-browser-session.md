# RE0 浏览器登录与会话修复 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让 RE0（影巢）的订阅源登录、每日签到和资源查询不再复用会被站点作废的浏览器会话，去掉无谓的长等待，并让签到稳定成功。

**Architecture:** 保持现有「每次操作启动一个 CloakBrowser、用完关闭」的结构。`_re0_login` 始终重新登录，不再恢复保存的会话；签到流程改为先打开用户菜单再找「每日签到」，所有等待循环在页面回到 `/login` 时立即失败并缩短上限。

**Tech Stack:** Python 3.12（项目镜像）/ 3.11（本机验证）、既有的 `CDPBrowser`（websocket-client 直连 CDP）、`unittest`。

**Spec:** `docs/superpowers/specs/2026-12-20-re0-browser-session-design.md`

## Global Constraints

- 只改 RE0 相关逻辑，不动颠影、不太灵、观影等其他来源。
- 不改 `_re0_login`、`re0_browser_operation`、`re0_browser_checkin` 的现有参数签名（`storage_state` 保留但 RE0 不再使用），避免改动 `app/service.py` 的调用方。
- 新增测试只用 `unittest` 和 `unittest.mock`，不依赖真实浏览器或网络。
- 实现完成后必须通过 `python -m unittest discover -s tests -v` 和 `node --check app/static/app.js`。
- 不把账号密码写进代码、测试或文档。

## Review Focus

- 登录确认在菜单渲染较慢时不阻塞，返回成功后页面仍保持登录；如果站点稍后才跳回 `/login`，签到循环要立即失败而不是继续等。
- 签到按钮只在用户菜单里出现，菜单刚打开时布局可能延迟；反复点击菜单按钮不能把已打开的菜单关掉。
- 页面回到 `/login` 的检测要覆盖「路径变成 `/login`」和「密码输入框重新可见」两种情况。
- 赌狗模式（`mode="gamble"`）沿用同一流程，要找的按钮是「赌狗签到」。
- 浏览器启动失败或 `_re0_login` 返回 None 时，原有错误信息不能被新流程吞掉。

---

### Task 1: RE0 登录不再恢复旧会话，并缩短轮询上限

**Files:**
- Modify: `app/source_browser_ops.py`（`_re0_login`，约 706-830 行；新增 `_re0_on_login_page` 辅助函数，放在 `_re0_visible_selector` 后面）
- Test: `tests/test_source_browser_ops.py`

**Interfaces:**
- Consumes: `_browser(base, browser_config, storage_state=None)`、`CDPBrowser.evaluate(expression, *, await_promise=True)`、`CDPBrowser.send(method, params, *, session=True)`
- Produces: `_re0_login(base: str, username: str, password: str, browser_config: dict, storage_state: dict | None = None) -> tuple[CDPBrowser | None, str]`（签名不变）；`_re0_on_login_page(browser: CDPBrowser) -> bool`

- [ ] **Step 1: 写失败的测试**

在 `tests/test_source_browser_ops.py` 顶部补充导入：

```python
import time
from unittest.mock import patch
```

在文件末尾追加以下模块级测试脚手架与测试类（`_Clock` 会被 Task 2 复用）：

```python
class _Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def time(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += max(0.0, float(seconds))


class _Re0LoginBrowser:
    """Fake CDPBrowser for _re0_login: starts on /login, submits, never shows the menu."""

    login_delay = 0.5

    def __init__(self, clock: _Clock) -> None:
        self.clock = clock
        self.submitted_at: float | None = None

    @property
    def path(self) -> str:
        if self.submitted_at is not None and self.clock.now - self.submitted_at >= self.login_delay:
            return "/"
        return "/login"

    def evaluate(self, expression: str, *, await_promise: bool = True):
        if "setValue" in expression:
            return {"user": True, "pass": True}
        if "String(user.value" in expression:
            return {"user": "user", "pass": "pass"}
        if "getBoundingClientRect" in expression:
            return {"x": 10, "y": 20}
        if "location.pathname" in expression:
            return self.path
        if "input[name='password']" in expression:
            return self.path == "/login"
        if "打开用户菜单" in expression:
            return False
        if "role=alert" in expression or "[data-slot=toast]" in expression:
            return ""
        return None

    def send(self, method: str, params: dict | None = None, *, session: bool = True):
        params = params or {}
        if method == "Input.dispatchMouseEvent" and params.get("type") == "mousePressed":
            if self.submitted_at is None:
                self.submitted_at = self.clock.now
        return {}

    def close(self) -> None:
        pass

    def storage_snapshot(self, base: str) -> dict:
        return {"cookies": []}


class Re0LoginTests(unittest.TestCase):
    config = {"executable_path": "/opt/chrome", "headless": True, "timeout": 60}

    def test_re0_login_ignores_saved_session(self) -> None:
        opened: list = []

        def fake_browser(*args, **kwargs):
            opened.append((args, kwargs))
            raise RuntimeError("stop after open")

        with patch.object(ops, "_browser", side_effect=fake_browser):
            browser, message = ops._re0_login(
                "https://re0.me", "user", "pass", self.config,
                {"cookies": [{"name": "token", "value": "x"}]},
            )
        self.assertIsNone(browser)
        self.assertEqual(len(opened), 1)
        self.assertEqual(len(opened[0][0]), 2)
        self.assertIn("stop after open", message)

    def test_re0_login_does_not_wait_for_user_menu(self) -> None:
        clock = _Clock()
        fake = _Re0LoginBrowser(clock)
        with patch.object(ops, "time", clock), patch.object(ops, "_browser", return_value=fake):
            browser, message = ops._re0_login("https://re0.me", "user", "pass", self.config)
        try:
            self.assertIsNotNone(browser)
            self.assertEqual(message, "RE0 登录状态正常")
            self.assertLess(clock.now - 1000.0, 5.0)
        finally:
            if browser is not None:
                browser.close()

    def test_re0_on_login_page_detects_redirect(self) -> None:
        fake = type("B", (), {"evaluate": lambda self, *a, **k: "/login"})()
        self.assertTrue(ops._re0_on_login_page(fake))
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m unittest tests.test_source_browser_ops.Re0LoginTests -v`
Expected: `test_re0_login_ignores_saved_session` 失败（`len(opened[0][0]) == 3`），`test_re0_on_login_page_detects_redirect` 因函数不存在而失败；`test_re0_login_does_not_wait_for_user_menu` 超时（约 9 秒）后断言失败。

- [ ] **Step 3: 实现改动**

在 `_re0_visible_selector` 之后新增：

```python
def _re0_on_login_page(browser: CDPBrowser) -> bool:
    """True when the site has sent the page back to its login screen."""
    try:
        path = str(browser.evaluate("location.pathname", await_promise=False) or "")
        if path.rstrip("/") == "/login":
            return True
        return _re0_visible_selector(browser, "input[name='password'], input[type='password']")
    except Exception:  # noqa: BLE001
        return False
```

修改 `_re0_login`：

1. `browser = _browser(base, browser_config, storage_state)` 改为 `browser = _browser(base, browser_config)`，并加一行注释：
   `# RE0 把会话绑定在浏览器 IndexedDB（hdh-secure-bind），换浏览器恢复后会被踢回登录页，所以总是重新登录。`
2. 初始检测循环的 `deadline = time.time() + 20` 改为 `+ 15`。
3. 提交后等待路径变化的 `deadline = time.time() + 30` 改为 `+ 20`。
4. 登录跳转后的确认窗口 `confirm_deadline = time.time() + 8` 改为 `+ 2`。
5. 循环里检测到 `_re0_on_login_page(browser)` 为真时，直接 `raise RuntimeError("RE0 登录后仍被跳回登录页，请检查账号密码或站点验证")`，不再继续等。

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m unittest tests.test_source_browser_ops -v`
Expected: 所有测试 PASS。

- [ ] **Step 5: 提交**

```bash
git add app/source_browser_ops.py tests/test_source_browser_ops.py
git commit -m "fix: always re-login for re0 and shorten login polling"
```

---

### Task 2: RE0 签到先打开用户菜单，掉回登录页立即失败

**Files:**
- Modify: `app/source_browser_ops.py`（`re0_browser_checkin`，约 1049-1250 行）
- Test: `tests/test_source_browser_ops.py`

**Interfaces:**
- Consumes: Task 1 的 `_re0_on_login_page(browser)`、现有 `_re0_login`、`_re0_visible_selector`、`_parse_re0_checkin_toast`
- Produces: `re0_browser_checkin(base_url, username, password, browser_config, storage_state=None, mode="normal") -> dict`（签名不变，返回 `{"ok": bool, "message": str}`，成功时还带 `storage_state`）

- [ ] **Step 1: 写失败的测试**

在 `tests/test_source_browser_ops.py` 追加：

```python
class _Re0CheckinBrowser:
    """Fake CDPBrowser for re0_browser_checkin: menu starts closed; toast appears after click."""

    MENU = {"x": 900.0, "y": 40.0, "label": "打开用户菜单"}
    BUTTON = {"x": 700.0, "y": 120.0, "text": "每日签到"}

    def __init__(self, clock: _Clock, *, drop_on_menu: bool = False) -> None:
        self.clock = clock
        self.drop_on_menu = drop_on_menu
        self.path = "/"
        self.menu_open = False
        self.menu_clicked = False
        self.toasts: list[dict] = []

    def evaluate(self, expression: str, *, await_promise: bool = True):
        if "MutationObserver" in expression:
            return None
        if "__s115Toasts" in expression:
            return list(self.toasts)
        if "location.pathname" in expression:
            return self.path
        if "每日签到" in expression and "赌狗签到" in expression:
            return self.BUTTON if self.menu_open else None
        if "打开用户菜单" in expression:
            return self.MENU if self.path != "/login" else None
        if "input[name='password']" in expression:
            return self.path == "/login"
        if "document.title" in expression:
            return "RE0"
        return None

    def send(self, method: str, params: dict | None = None, *, session: bool = True):
        params = params or {}
        if method == "Input.dispatchMouseEvent" and params.get("type") == "mousePressed":
            point = (params.get("x"), params.get("y"))
            if point == (self.MENU["x"], self.MENU["y"]):
                self.menu_clicked = True
                if self.drop_on_menu:
                    self.path = "/login"
                else:
                    self.menu_open = True
            elif point == (self.BUTTON["x"], self.BUTTON["y"]):
                self.toasts = [{"text": "签到成功", "status": "success"}]
        return {}

    def close(self) -> None:
        pass

    def storage_snapshot(self, base: str) -> dict:
        return {"cookies": []}


class Re0CheckinTests(unittest.TestCase):
    config = {"executable_path": "/opt/chrome", "headless": True, "timeout": 60}

    def test_re0_checkin_opens_user_menu_and_succeeds(self) -> None:
        clock = _Clock()
        fake = _Re0CheckinBrowser(clock)
        with patch.object(ops, "time", clock), patch.object(
            ops, "_re0_login", return_value=(fake, "RE0 登录状态正常")
        ):
            result = ops.re0_browser_checkin(
                "https://re0.me", "user", "pass", self.config, None, mode="normal"
            )
        self.assertTrue(result["ok"])
        self.assertEqual(result["message"], "签到成功")
        self.assertTrue(fake.menu_clicked)
        self.assertLess(clock.now - 1000.0, 8.0)

    def test_re0_checkin_stops_when_site_returns_to_login(self) -> None:
        clock = _Clock()
        fake = _Re0CheckinBrowser(clock, drop_on_menu=True)
        with patch.object(ops, "time", clock), patch.object(
            ops, "_re0_login", return_value=(fake, "RE0 登录状态正常")
        ):
            result = ops.re0_browser_checkin(
                "https://re0.me", "user", "pass", self.config, None, mode="normal"
            )
        self.assertFalse(result["ok"])
        self.assertIn("登录", result["message"])
        self.assertLess(clock.now - 1000.0, 5.0)
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m unittest tests.test_source_browser_ops.Re0CheckinTests -v`
Expected: 两个测试都失败。第一个是耗时断言（旧流程先等 12 秒），第二个是耗时和消息断言（旧流程等约 40 秒、报「没有找到…」）。

- [ ] **Step 3: 改写签到流程**

修改 `re0_browser_checkin`，保持函数签名和「赌狗/正常」两种模式：

1. `_re0_login` 成功后 `time.sleep(0.7)`，然后用 `if _re0_on_login_page(browser):` 直接返回失败消息 `RE0 登录状态未生效，页面仍停留在登录页；请检查账号密码或站点人机验证`。
2. 安装 toast 观察器和 `close_dialogs()`、`real_click()`、`checkin_rect()`、`menu_rect()` 保持现有实现。
3. 删除原来的「先等 12 秒找按钮 + 3 次重试用户菜单」的两段循环，替换为一个 10 秒的条件循环：
   - 每轮先检查 `_re0_on_login_page(browser)`，为真立即返回
     `RE0 登录状态已失效，请重新测试连接`。
   - 调用 `close_dialogs()` 和 `checkin_rect()`；找到按钮就跳出。
   - 没找到时用 `menu_rect()` 找用户菜单按钮；**只有距离上次点击超过 1 秒时才 `real_click(menu)`**，避免把刚打开的菜单关掉；`time.sleep(0.35)` 后继续。
4. 找到按钮后 `real_click(target_rect)` 点击。点击成功后的 toast 轮询上限从 60 秒改为 25 秒；循环里同样检查 `_re0_on_login_page(browser)`，为真立即返回
   `RE0 签到后页面回到登录页，请重新登录`。
5. 失败时的诊断信息（页面标题和可见按钮）保持原样，方便排查站点改版。

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m unittest tests.test_source_browser_ops -v`
Expected: 所有测试 PASS。

- [ ] **Step 5: 提交**

```bash
git add app/source_browser_ops.py tests/test_source_browser_ops.py
git commit -m "fix: open re0 user menu before check-in and fail fast on login redirect"
```

---

### Task 3: 全量测试与真实账号验证

**Files:**
- Test: `tests/`（全量）
- No production edits expected.

- [ ] **Step 1: 运行全量测试与前端语法检查**

Run: `python -m unittest discover -s tests -v && node --check app/static/app.js`
Expected: 全部 PASS，`node --check` 退出码 0。

- [ ] **Step 2: 用真实账号运行 RE0 登录与签到**

用项目内的 `_re0_login` 和 `re0_browser_checkin` 配 CloakBrowser 运行（账号从环境变量传入，不写入文件），记录：
- 登录耗时（预期约 8~10 秒）
- 签到耗时与结果（预期 15 秒内成功；若当日已签到则返回已签到）
- 失败时查看返回消息与页面路径。

- [ ] **Step 3: 提交推送**

```bash
git push origin main
```

推送后确认 GitHub Actions 的 test 和 docker job 成功，镜像 `ghcr.io/daisyyijin/strmbank` 更新。

---

## 执行阶段新增发现与裁定

联调时发现计划之外的问题，按「以设计文档为准、最小改动」处理并记录：

- **公告弹窗**：登录后站点弹出「公告」，按钮「我知道了 (Ns)」倒计时结束前 disabled，遮罩会挡住点击。实现改为：遇到公告时等按钮可点后关闭，绝不点击弹窗背后的签到按钮；只恢复 localStorage/sessionStorage（保留公告已读），不恢复 Cookie。
- **toast 捕获**：站点当前 toast 类名是 `.toast`，且观察器、toast 轮询、NEXT_RSC 读取三处都是没有被调用的箭头函数。改为立即调用的 IIFE / 普通表达式，选择器加入 `.toast`。
- **签到重试**：签到改为一个 30 秒循环：处理公告、打开用户菜单、点击「每日签到」；菜单仍开着时每 2 秒重试一次，检测到 toast 立即返回。
- **提示文案**：站点对已签到的 toast 写着「签到失败 你已经签到过了」，对用户有误导；解析后返回「今日已签到」。
- **环境**：本机是 Python 3.11，`test_browser_runtime` 的 `tarfile.extractall(filter=...)` 需要 3.12（项目镜像为 3.12），该失败与本次改动无关。
