"""Optional browser login verification for sources without an API."""

from __future__ import annotations

import shutil
import time
from pathlib import Path


def _launch(playwright, executable: str, cdp_url: str, headless: bool):
    if cdp_url:
        return playwright.chromium.connect_over_cdp(cdp_url), False
    launch_args = ["--no-sandbox"]
    if executable:
        browser = playwright.chromium.launch(
            executable_path=executable, headless=headless, args=launch_args
        )
    else:
        browser = playwright.chromium.launch(headless=headless, args=launch_args)
    return browser, True


def verify_browser_login(
    name: str,
    base_url: str,
    username: str,
    password: str,
    browser_config: dict,
) -> dict:
    if not username or not password:
        return {"ok": False, "message": f"请填写 {name} 的账号和密码"}
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {"ok": False, "message": "浏览器登录验证组件尚未安装，请更新依赖后重试"}
    executable = str(browser_config.get("executable_path") or "").strip()
    cdp_url = str(browser_config.get("cdp_url") or "").strip()
    headless = bool(browser_config.get("headless", True))
    timeout_ms = max(5, min(300, int(browser_config.get("timeout") or 60))) * 1000
    browser = None
    try:
        with sync_playwright() as playwright:
            browser, owned = _launch(playwright, executable, cdp_url, headless)
            context = browser.new_context(ignore_https_errors=True)
            page = context.new_page()
            page.set_default_timeout(min(timeout_ms, 30000))
            if name == "RE0":
                base = (base_url or "https://re0.me").rstrip("/")
                page.goto(base + "/login", wait_until="domcontentloaded", timeout=timeout_ms)
                page.wait_for_timeout(1200)
                user_loc = page.locator(
                    "input[name='username'], input[name='email'], input[type='email'], "
                    "input[autocomplete='username'], input[placeholder*='邮箱'], "
                    "input[placeholder*='email'], input[placeholder*='用户名']"
                ).first
                pass_loc = page.locator("input[name='password'], input[type='password']").first
                if not user_loc.count() or not pass_loc.count():
                    return {"ok": False, "message": "RE0 登录页没有找到账号或密码输入框，可能需要先完成 Cloudflare 验证"}
                user_loc.fill(username)
                pass_loc.fill(password)
                login_button = page.locator("button").filter(has_text="登录").first
                if not login_button.count():
                    login_button = page.locator("button").filter(has_text="Login").first
                if not login_button.count():
                    return {"ok": False, "message": "RE0 登录页没有找到登录按钮"}
                login_button.click()
                page.wait_for_timeout(3500)
                if "/login" not in page.url:
                    return {"ok": True, "message": "RE0 账号登录通过"}
                return {"ok": False, "message": "RE0 账号登录未通过，或页面需要验证码 / Cloudflare 验证"}
            if name == "颠影":
                base = "https://m.dian115.com/"
                page.goto(base, wait_until="domcontentloaded", timeout=timeout_ms)
                page.wait_for_timeout(1200)
                result = page.evaluate(
                    """async ({email, password}) => {
                        try {
                            const response = await fetch('/auth/login', {
                                method: 'POST',
                                headers: { 'Content-Type': 'application/json' },
                                credentials: 'include',
                                body: JSON.stringify({ email, password })
                            });
                            return { status: response.status, text: (await response.text()).slice(0, 200) };
                        } catch (error) {
                            return { status: 0, text: String(error) };
                        }
                    }""",
                    {"email": username, "password": password},
                )
                if int(result.get("status") or 0) == 200:
                    return {"ok": True, "message": "颠影账号登录通过"}
                detail = str(result.get("text") or "").strip()
                return {"ok": False, "message": f"颠影账号登录未通过（HTTP {result.get('status')}）{detail[:100]}"}
            return {"ok": False, "message": "该来源没有浏览器登录验证流程"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "message": f"{name} 浏览器登录验证失败：{exc}"}
    finally:
        if browser is not None:
            try:
                browser.close()
            except Exception:  # noqa: BLE001
                pass


def fetch_guanying_browser_cookies(
    base_url: str,
    browser_config: dict,
    user_agent: str,
) -> dict:
    """Let the real browser pass the site's current JS POW challenge.

    The site now issues a ``browser_verified`` cookie from its page script.
    We load that cookie into the HTTP session used for captcha + login.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {"ok": False, "message": "浏览器组件未安装"}
    executable = str(browser_config.get("executable_path") or "").strip()
    cdp_url = str(browser_config.get("cdp_url") or "").strip()
    headless = bool(browser_config.get("headless", True))
    timeout_ms = max(8, min(30, int(browser_config.get("timeout") or 60))) * 1000
    browser = None
    try:
        with sync_playwright() as playwright:
            browser, _ = _launch(playwright, executable, cdp_url, headless)
            context = browser.new_context(
                ignore_https_errors=True,
                user_agent=user_agent,
                viewport={"width": 1280, "height": 900},
            )
            page = context.new_page()
            page.goto(base_url.rstrip("/") + "/", wait_until="domcontentloaded", timeout=timeout_ms)
            deadline = time.time() + min(20.0, timeout_ms / 1000)
            while time.time() < deadline:
                cookies = context.cookies()
                values = {item["name"]: item["value"] for item in cookies if item.get("name") and item.get("value")}
                if values.get("browser_verified"):
                    return {"ok": True, "cookies": values}
                page.wait_for_timeout(300)
            return {"ok": False, "message": "浏览器未在等待时间内完成站点安全验证"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "message": f"浏览器验证失败：{exc}"}
    finally:
        if browser is not None:
            try:
                browser.close()
            except Exception:  # noqa: BLE001
                pass
