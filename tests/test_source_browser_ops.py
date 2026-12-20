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
        self.assertEqual(len(items), 2)
        self.assertTrue(items[0]["url"].startswith("magnet:?xt=urn:btih:" + "a" * 40))
        self.assertEqual(items[0]["size"], "16GB")
        self.assertEqual(items[1]["type"], "115")
        self.assertEqual(items[1]["password"], "abcd")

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


if __name__ == "__main__":
    unittest.main()
