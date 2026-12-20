from __future__ import annotations

import json
import unittest
from unittest.mock import patch

from app import source_browser_ops as ops
from app import subscription_sources as sources


class SourceBrowserOperationTests(unittest.TestCase):
    def test_guanying_detail_builds_magnets_and_pan_links(self) -> None:
        detail = {
            "downlist": {
                "list": {
                    "m": ["A" * 40],
                    "t": ["永夜星河 1080P"],
                    "s": ["16GB"],
                    "n": ["2天前"],
                }
            },
            "panlist": {
                "name": ["永夜星河 4K"],
                "p": ["abcd"],
                "url": ["https://115.com/s/demo?password=abcd"],
                "time": ["2026-01-01"],
            },
        }
        items = sources.parse_guanying_detail_items(detail)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["type"], "115")
        self.assertEqual(items[0]["password"], "abcd")

    def test_guanying_detail_keeps_only_115_and_aliyun_pan_links(self) -> None:
        detail = {
            "downlist": {
                "list": {
                    "m": ["A" * 40],
                    "t": ["永夜星河 1080P"],
                    "s": ["16GB"],
                    "n": ["2天前"],
                }
            },
            "panlist": {
                "name": ["115 资源", "百度资源", "阿里资源", "夸克资源", "迅雷资源"],
                "p": ["", "", "", "", ""],
                "url": [
                    "https://115.com/s/demo",
                    "https://pan.baidu.com/s/demo",
                    "https://www.alipan.com/s/demo",
                    "https://pan.quark.cn/s/demo",
                    "https://pan.xunlei.com/s/demo",
                ],
                "time": ["", "", "", "", ""],
            },
        }
        items = sources.parse_guanying_detail_items(detail)
        self.assertEqual([item["type"] for item in items], ["115", "aliyun"])

    def test_guanying_title_picker_respects_type_title_and_year(self) -> None:
        titles = [
            {"id": "1", "d": "mv", "title": "永夜星河", "year": "2024"},
            {"id": "2", "d": "tv", "title": "永夜星河", "year": "2024"},
            {"id": "3", "d": "tv", "title": "永夜星河 动画版", "year": "2026"},
        ]
        picked = ops._pick_guanying_title("tv", ["永夜星河"], "2024", titles)
        self.assertEqual(picked["id"], "2")
        self.assertIsNone(ops._pick_guanying_title("movie", ["完全不同"], "2024", titles))

    def test_re0_rsc_reference_resolution(self) -> None:
        records = {
            "a": {"groupData": "$b"},
            "b": {"115": "$c"},
            "c": [
                {
                    "slug": "demo_slug-1",
                    "title": "测试 115 资源",
                    "website": "115",
                    "share_size": "12GB",
                    "unlock_points": 2,
                }
            ],
        }
        raw = "\n".join(key + ":" + json.dumps(value, ensure_ascii=False) for key, value in records.items())
        rows = ops._re0_parse_resources(raw)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["slug"], "demo_slug-1")
        self.assertEqual(rows[0]["points"], 2)

    def test_mukaku_recursive_resource_scan(self) -> None:
        payload = {
            "data": {
                "items": [
                    {"seed_name": "资源 A", "link": "magnet:?xt=urn:btih:demo", "code": "null"},
                    {"nested": [{"seed_name": "资源 B", "link": "https://115.com/s/demo", "code": "1234"}]},
                ]
            }
        }
        rows = ops._mukaku_scan_resources(payload)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1]["code"], "1234")

    def test_mukaku_detail_id_prefers_douban_id(self) -> None:
        self.assertEqual(ops._mukaku_detail_id({"id": 10, "doub_id": 20}), "20")
        self.assertEqual(ops._mukaku_detail_id({"id": 10, "doub_id": 0}), "10")
        self.assertEqual(ops._mukaku_detail_id({"id": "10"}), "10")
        self.assertEqual(ops._mukaku_detail_id({}), "")

    def test_dian_resource_key_is_urlsafe(self) -> None:
        key = ops.dian_resource_key("tv", "12345")
        self.assertTrue(key)
        self.assertNotIn("=", key)
        self.assertRegex(key, r"^[A-Za-z0-9_-]+$")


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
        self.restored_local: str | None = None

    @property
    def path(self) -> str:
        if self.submitted_at is not None and self.clock.now - self.submitted_at >= self.login_delay:
            return "/"
        return "/login"

    def evaluate(self, expression: str, *, await_promise: bool = True):
        if "localStorage.setItem" in expression:
            self.restored_local = expression
            return True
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

    def test_re0_login_restores_web_storage_but_not_cookies(self) -> None:
        clock = _Clock()
        fake = _Re0LoginBrowser(clock)
        opened: list = []

        def opener(*args, **kwargs):
            opened.append((args, kwargs))
            return fake

        state = {
            "cookies": [{"name": "token", "value": "x"}],
            "local": json.dumps({"hdhive:bulletin-read:4:2026-04-21 11:51:09": "1"}),
        }
        with patch.object(ops, "time", clock), patch.object(ops, "_browser", side_effect=opener):
            browser, message = ops._re0_login("https://re0.me", "user", "pass", self.config, state)
        try:
            self.assertEqual(len(opened), 1)
            self.assertEqual(len(opened[0][0]), 2)
            self.assertIn("hdhive:bulletin-read:4:2026-04-21 11:51:09", fake.restored_local or "")
            self.assertEqual(message, "RE0 登录状态正常")
        finally:
            if browser is not None:
                browser.close()

    def test_re0_on_login_page_detects_redirect(self) -> None:
        fake = type("B", (), {"evaluate": lambda self, *a, **k: "/login"})()
        self.assertTrue(ops._re0_on_login_page(fake))

    def test_re0_on_login_page_detects_password_form(self) -> None:
        class Fake:
            def evaluate(self, expression, **kwargs):
                if "location.pathname" in expression:
                    return "/"
                if "input[name='password']" in expression:
                    return True
                return None

        self.assertTrue(ops._re0_on_login_page(Fake()))


class _Re0CheckinBrowser:
    """Fake CDPBrowser for re0_browser_checkin: menu starts closed; toast appears after click."""

    MENU = {"x": 900.0, "y": 40.0, "label": "打开用户菜单"}
    BUTTON = {"x": 700.0, "y": 120.0, "text": "每日签到"}
    GAMBLE = {"x": 700.0, "y": 190.0, "text": "赌狗签到"}
    ITEM_DELAY = 1.5

    def __init__(self, clock: _Clock, *, drop_on_menu: bool = False, dialog_open: bool = False) -> None:
        self.clock = clock
        self.drop_on_menu = drop_on_menu
        self.dialog_open = dialog_open
        self.path = "/"
        self.menu_open = False
        self.menu_clicked = False
        self.menu_clicks = 0
        self.menu_opened_at = 0.0
        self.gamble_clicked = False
        self.blocked_clicks = 0
        self.observing_toasts = False
        self.toasts: list[dict] = []

    def evaluate(self, expression: str, *, await_promise: bool = True):
        if "localStorage.setItem" in expression:
            return True
        if "公告" in expression and "getClientRects" in expression:
            return self.dialog_open
        if "退出登录" in expression and "getClientRects" in expression:
            return self.menu_open
        if "MutationObserver" in expression:
            self.observing_toasts = ".toast" in expression and expression.rstrip().endswith(")()")
            return None
        if "__s115Toasts" in expression:
            if "=>" in expression:
                return None
            return list(self.toasts) if self.observing_toasts else []
        if "保存并启用推荐" in expression:
            if self.dialog_open and "disabled" in expression:
                self.dialog_open = False
            return None
        if "location.pathname" in expression:
            return self.path
        if "每日签到" in expression and "赌狗签到" in expression:
            if not self.menu_open or self.dialog_open or self.clock.now - self.menu_opened_at < self.ITEM_DELAY:
                return None
            return self.GAMBLE if '"gamble"' in expression else self.BUTTON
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
            if self.dialog_open:
                self.blocked_clicks += 1
                return {}
            point = (params.get("x"), params.get("y"))
            if point == (self.MENU["x"], self.MENU["y"]):
                self.menu_clicked = True
                self.menu_clicks += 1
                if self.drop_on_menu:
                    self.path = "/login"
                elif self.menu_open:
                    self.menu_open = False
                else:
                    self.menu_open = True
                    self.menu_opened_at = self.clock.now
            elif point == (self.BUTTON["x"], self.BUTTON["y"]):
                self.toasts = [{"text": "签到成功", "status": "success"}]
            elif point == (self.GAMBLE["x"], self.GAMBLE["y"]):
                self.gamble_clicked = True
                self.toasts = [{"text": "签到成功", "status": "success"}]
        return {}

    def close(self) -> None:
        pass

    def storage_snapshot(self, base: str) -> dict:
        return {"cookies": []}


class _Re0PointsBrowser(_Re0CheckinBrowser):
    def __init__(self, clock: _Clock) -> None:
        super().__init__(clock)
        self.visited = ""

    def goto(self, url: str, wait_seconds: float = 0.8) -> None:
        self.visited = url

    def evaluate(self, expression: str, *, await_promise: bool = True):
        if "可用积分" in expression:
            return 2210
        return super().evaluate(expression, await_promise=await_promise)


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

    def test_re0_checkin_does_not_toggle_menu_while_it_renders(self) -> None:
        clock = _Clock()
        fake = _Re0CheckinBrowser(clock)
        with patch.object(ops, "time", clock), patch.object(
            ops, "_re0_login", return_value=(fake, "RE0 登录状态正常")
        ):
            result = ops.re0_browser_checkin(
                "https://re0.me", "user", "pass", self.config, None, mode="normal"
            )
        self.assertTrue(result["ok"])
        self.assertEqual(fake.menu_clicks, 1)

    def test_re0_checkin_gamble_mode_uses_gamble_button(self) -> None:
        clock = _Clock()
        fake = _Re0CheckinBrowser(clock)
        with patch.object(ops, "time", clock), patch.object(
            ops, "_re0_login", return_value=(fake, "RE0 登录状态正常")
        ):
            result = ops.re0_browser_checkin(
                "https://re0.me", "user", "pass", self.config, None, mode="gamble"
            )
        self.assertTrue(result["ok"])
        self.assertTrue(fake.gamble_clicked)

    def test_re0_checkin_includes_current_points(self) -> None:
        clock = _Clock()
        fake = _Re0PointsBrowser(clock)
        with patch.object(ops, "time", clock), patch.object(
            ops, "_re0_login", return_value=(fake, "RE0 登录状态正常")
        ):
            result = ops.re0_browser_checkin(
                "https://re0.me", "user", "pass", self.config, None, mode="normal"
            )
        self.assertEqual(result["message"], "签到成功，当前积分 2210")
        self.assertTrue(fake.visited.endswith("/manager/account"))

    def test_re0_checkin_waits_for_announcement_dialog(self) -> None:
        clock = _Clock()
        fake = _Re0CheckinBrowser(clock, dialog_open=True)
        with patch.object(ops, "time", clock), patch.object(
            ops, "_re0_login", return_value=(fake, "RE0 登录状态正常")
        ):
            result = ops.re0_browser_checkin(
                "https://re0.me", "user", "pass", self.config, None, mode="normal"
            )
        self.assertTrue(result["ok"])
        self.assertFalse(fake.dialog_open)
        self.assertEqual(fake.blocked_clicks, 0)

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


class _Re0ResourceBrowser:
    def __init__(self, clock: _Clock, raw: str) -> None:
        self.clock = clock
        self.raw = raw
        self.goto_url = ""

    def evaluate(self, expression: str, *, await_promise: bool = True):
        if "document.scripts" in expression:
            return self.raw if expression.rstrip().endswith(")()") else None
        if "location.pathname" in expression:
            return "/"
        return None

    def goto(self, url: str, wait_seconds: float = 0.8) -> None:
        self.goto_url = url

    def close(self) -> None:
        pass

    def storage_snapshot(self, base: str) -> dict:
        return {"cookies": []}


class Re0ResourceTests(unittest.TestCase):
    config = {"executable_path": "/opt/chrome", "headless": True, "timeout": 60}
    RAW = (
        "a:" + json.dumps({"groupData": "$b"}) + "\n"
        + "b:" + json.dumps({"115": "$c"}) + "\n"
        + "c:" + json.dumps(
            [{"slug": "demo_slug-1", "title": "测试 115 资源", "website": "115", "share_size": "12GB", "unlock_points": 2}],
            ensure_ascii=False,
        )
    )

    def test_re0_resource_lookup_runs_script_expression(self) -> None:
        clock = _Clock()
        fake = _Re0ResourceBrowser(clock, self.RAW)
        with patch.object(ops, "time", clock), patch.object(
            ops, "_re0_login", return_value=(fake, "RE0 登录状态正常")
        ):
            result = ops.re0_browser_operation(
                "https://re0.me", "user", "pass", "tv", "12345", self.config
            )
        self.assertTrue(result["ok"])
        self.assertEqual(len(result["items"]), 1)
        self.assertEqual(result["items"][0]["source"], "RE0")
        self.assertEqual(result["items"][0]["unlock_points"], 2)
        self.assertEqual(result["items"][0]["unlock_key"], "demo_slug-1")
        self.assertTrue(result["items"][0]["needs_unlock"])

    def test_dian_resource_items_expose_unlock_metadata(self) -> None:
        class FakeBrowser:
            def evaluate(self, expression: str, *, await_promise: bool = True):
                if "document.title" in expression:
                    return "测试"
                return None

            def close(self) -> None:
                pass

            def storage_snapshot(self, base: str) -> dict:
                return {"cookies": []}

        payload = {
            "code": "ok",
            "resource": {"title": "测试电影"},
            "shares": [
                {
                    "id": 7,
                    "title_override": "测试电影 4K",
                    "status": "active",
                    "unlock_cost": 3,
                }
            ],
        }
        with (
            patch.object(ops, "_browser", return_value=FakeBrowser()),
            patch.object(ops, "_dian_ensure_login", return_value={"nickname": "tester"}),
            patch.object(ops, "_dian_call", return_value=(200, payload)),
            patch.object(ops.time, "sleep"),
        ):
            result = ops.dian_browser_operation(
                "user@example.com",
                "pass",
                "movie",
                "123",
                {"executable_path": "/opt/chrome", "headless": True, "timeout": 60},
                base_url="https://m.dian115.com",
            )
        self.assertTrue(result["ok"])
        item = result["items"][0]
        self.assertTrue(item["needs_unlock"])
        self.assertEqual(item["unlock_points"], 3)
        self.assertEqual(item["unlock_id"], 7)
        self.assertEqual(item["unlock_key"], ops.dian_resource_key("movie", "123"))
        self.assertEqual(
            item["url"],
            "https://m.dian115.com/r/" + ops.dian_resource_key("movie", "123"),
        )


class _Re0UnlockBrowser:
    def __init__(self, allow_click: bool = True) -> None:
        self.allow_click = allow_click
        self.clicked = False
        self.goto_url = ""
        self.url = ""

    def goto(self, url: str, wait_seconds: float = 0.8) -> None:
        self.goto_url = url
        self.url = url

    def evaluate(self, expression: str, *, await_promise: bool = True):
        if "确认解锁" in expression:
            if not self.allow_click:
                return False
            self.clicked = True
            self.url = "https://115.com/s/demo"
            return True
        if "location.href" in expression:
            return self.url
        if "querySelectorAll" in expression:
            return []
        if "document.body" in expression:
            return "积分不足" if not self.allow_click else "确认解锁"
        return None

    def close(self) -> None:
        pass

    def storage_snapshot(self, base: str) -> dict:
        return {"cookies": []}


class _DianUnlockBrowser:
    def __init__(self, allow_click: bool = True) -> None:
        self.allow_click = allow_click
        self.clicked = False
        self.goto_url = ""

    def goto(self, url: str, wait_seconds: float = 0.8) -> None:
        self.goto_url = url

    def evaluate(self, expression: str, *, await_promise: bool = True):
        if "document.title" in expression:
            return "测试"
        if "share-main-action" in expression:
            if not self.allow_click:
                return False
            self.clicked = True
            return True
        if "document.body" in expression:
            return "测试剧 获取"
        return None

    def close(self) -> None:
        pass

    def storage_snapshot(self, base: str) -> dict:
        return {"cookies": []}


class SourceUnlockTests(unittest.TestCase):
    config = {"executable_path": "/opt/chrome", "headless": True, "timeout": 60}

    def test_re0_unlock_clicks_confirm_and_returns_share(self) -> None:
        clock = _Clock()
        browser = _Re0UnlockBrowser()
        with (
            patch.object(ops, "time", clock),
            patch.object(ops, "_re0_login", return_value=(browser, "RE0 登录状态正常")),
        ):
            result = ops.re0_browser_unlock(
                "https://re0.me",
                "user",
                "pass",
                "https://re0.me/resource/115/demo_slug-1",
                self.config,
            )
        self.assertTrue(result["ok"])
        self.assertEqual(result["url"], "https://115.com/s/demo")
        self.assertTrue(browser.clicked)
        self.assertEqual(browser.goto_url, "https://re0.me/resource/115/demo_slug-1")

    def test_re0_unlock_rejects_other_hosts(self) -> None:
        with patch.object(ops, "_re0_login") as login:
            result = ops.re0_browser_unlock(
                "https://re0.me",
                "user",
                "pass",
                "https://evil.example/resource/115/demo",
                self.config,
            )
        self.assertFalse(result["ok"])
        login.assert_not_called()

    def test_re0_unlock_reports_missing_button(self) -> None:
        clock = _Clock()
        browser = _Re0UnlockBrowser(allow_click=False)
        with (
            patch.object(ops, "time", clock),
            patch.object(ops, "_re0_login", return_value=(browser, "RE0 登录状态正常")),
        ):
            result = ops.re0_browser_unlock(
                "https://re0.me",
                "user",
                "pass",
                "https://re0.me/resource/115/demo_slug-1",
                self.config,
            )
        self.assertFalse(result["ok"])
        self.assertTrue(result["message"])

    def test_dian_unlock_clicks_share_and_returns_url(self) -> None:
        clock = _Clock()
        browser = _DianUnlockBrowser()
        key = ops.dian_resource_key("tv", "12345")

        def fake_call(browser, method, path, body=None):
            share = {
                "id": 7,
                "title_override": "测试剧",
                "status": "active",
                "unlock_cost": 3,
            }
            if browser.clicked:
                share["url_115"] = "https://115.com/s/demo"
            return 200, {
                "code": "ok",
                "resource": {"title": "测试剧"},
                "shares": [share],
            }

        with (
            patch.object(ops, "time", clock),
            patch.object(ops, "_browser", return_value=browser),
            patch.object(ops, "_dian_ensure_login", return_value={"nickname": "tester"}),
            patch.object(ops, "_dian_call", side_effect=fake_call),
        ):
            result = ops.dian_browser_unlock(
                "https://m.dian115.com",
                "user@example.com",
                "pass",
                key,
                7,
                self.config,
            )
        self.assertTrue(result["ok"])
        self.assertEqual(result["url"], "https://115.com/s/demo")
        self.assertTrue(browser.clicked)
        self.assertEqual(browser.goto_url, "https://m.dian115.com/r/" + key)

    def test_dian_unlock_reports_verification_failure(self) -> None:
        clock = _Clock()
        browser = _DianUnlockBrowser(allow_click=False)
        key = ops.dian_resource_key("tv", "12345")
        payload = {
            "code": "ok",
            "resource": {"title": "测试剧"},
            "shares": [
                {
                    "id": 7,
                    "title_override": "测试剧",
                    "status": "active",
                    "unlock_cost": 3,
                }
            ],
        }
        with (
            patch.object(ops, "time", clock),
            patch.object(ops, "_browser", return_value=browser),
            patch.object(ops, "_dian_ensure_login", return_value={"nickname": "tester"}),
            patch.object(ops, "_dian_call", return_value=(200, payload)),
        ):
            result = ops.dian_browser_unlock(
                "https://m.dian115.com",
                "user@example.com",
                "pass",
                key,
                7,
                self.config,
            )
        self.assertFalse(result["ok"])
        self.assertTrue(result["message"])


class Re0CheckinToastTests(unittest.TestCase):
    def test_already_checked_in_message_is_clear(self) -> None:
        ok, text, done = ops._parse_re0_checkin_toast(
            "签到失败\n你已经签到过了，明天再来吧", "error"
        )
        self.assertTrue(ok)
        self.assertTrue(done)
        self.assertEqual(text, "今日已签到")


if __name__ == "__main__":
    unittest.main()
