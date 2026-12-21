"""Optional browser login verification for sources without an API."""

from __future__ import annotations

import json
import shutil
import urllib.parse
import time
import os
import re
import subprocess
import tempfile
import threading
from pathlib import Path


def _launch(playwright, executable: str, cdp_url: str, headless: bool):
    if cdp_url:
        return playwright.chromium.connect_over_cdp(cdp_url), False
    if executable:
        # CloakBrowser is controlled through CDP by the reference project.  Playwright's
        # default pipe launcher is not compatible with its custom Chromium build.
        profile_dir = tempfile.mkdtemp(prefix="strmbank-browser-")
        args = [
            executable,
            "--headless=new" if headless else "--headless",
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--remote-debugging-port=0",
            f"--user-data-dir={profile_dir}",
            "--no-first-run",
            "--no-default-browser-check",
        ]
        args.extend(["--fingerprint=93456789", "--fingerprint-platform=windows"])
        process = subprocess.Popen(
            args,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
            bufsize=1,
        )
        lines: list[str] = []
        endpoint: list[str] = []
        done = threading.Event()

        def read_stderr() -> None:
            try:
                assert process.stderr is not None
                for line in process.stderr:
                    lines.append(line.rstrip())
                    found = re.search(r"DevTools listening on (ws://\S+)", line)
                    if found and not endpoint:
                        endpoint.append(found.group(1))
                        done.set()
                        return
            except Exception:  # noqa: BLE001
                pass
            finally:
                done.set()

        threading.Thread(target=read_stderr, daemon=True).start()
        deadline = time.time() + 20
        while time.time() < deadline and not endpoint:
            if process.poll() is not None:
                break
            done.wait(0.25)
        if not endpoint:
            try:
                process.terminate()
                process.wait(timeout=3)
            except Exception:  # noqa: BLE001
                try:
                    process.kill()
                except Exception:  # noqa: BLE001
                    pass
            shutil.rmtree(profile_dir, ignore_errors=True)
            detail = " | ".join(lines[-6:]) if lines else "浏览器进程没有输出调试地址"
            raise RuntimeError(f"浏览器启动失败：{detail[:500]}")
        try:
            browser = playwright.chromium.connect_over_cdp(endpoint[0])
        except Exception:
            try:
                process.terminate()
                process.wait(timeout=3)
            except Exception:  # noqa: BLE001
                try:
                    process.kill()
                except Exception:  # noqa: BLE001
                    pass
            shutil.rmtree(profile_dir, ignore_errors=True)
            raise
        setattr(browser, "_strmbank_process", process)
        setattr(browser, "_strmbank_profile", profile_dir)
        return browser, True
    browser = playwright.chromium.launch(
        headless=headless, args=["--no-sandbox"]
    )
    return browser, True


def _close_browser(browser) -> None:
    if browser is None:
        return
    process = getattr(browser, "_strmbank_process", None)
    profile_dir = getattr(browser, "_strmbank_profile", "")
    try:
        browser.close()
    except Exception:  # noqa: BLE001
        pass
    if process is not None:
        try:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=3)
        except Exception:  # noqa: BLE001
            try:
                process.kill()
            except Exception:  # noqa: BLE001
                pass
    if profile_dir:
        shutil.rmtree(profile_dir, ignore_errors=True)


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
                _close_browser(browser)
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
                _close_browser(browser)
            except Exception:  # noqa: BLE001
                pass


GUANYING_BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"


def _guanying_wait_verified(context, page, timeout_ms: int) -> bool:
    deadline = time.time() + min(20.0, max(8, timeout_ms / 1000))
    while time.time() < deadline:
        try:
            cookies = context.cookies()
        except Exception:  # noqa: BLE001
            cookies = []
        if any(item.get("name") == "browser_verified" and item.get("value") for item in cookies):
            return True
        page.wait_for_timeout(350)
    return False


def _guanying_parse_login_response(text: str) -> dict:
    import json

    try:
        payload = json.loads(text)
    except Exception:  # noqa: BLE001
        return {"code": 0, "msg": "站点返回内容格式有误"}
    return payload if isinstance(payload, dict) else {"code": 0, "msg": "站点返回内容格式有误"}


def _guanying_cdp_open(base_url: str, browser_config: dict):
    from .cdp_client import CDPBrowser

    executable = str(browser_config.get("executable_path") or "").strip()
    if not executable:
        raise RuntimeError("请先下载内置浏览器或填写浏览器程序路径")
    timeout = max(12.0, min(60.0, float(browser_config.get("timeout") or 45)))
    browser = CDPBrowser(
        executable,
        headless=bool(browser_config.get("headless", True)),
        timeout=timeout,
        proxy=str(browser_config.get("proxy") or ""),
    )
    try:
        base = base_url.rstrip("/")
        browser.goto(base + "/")
        host = (urllib.parse.urlparse(base).hostname or "").lower()
        deadline = time.time() + min(25.0, timeout)
        verified = False
        while time.time() < deadline:
            cookies = browser.cookies()
            for cookie in cookies:
                domain = str(cookie.get("domain") or "").lstrip(".").lower()
                if (
                    cookie.get("name") == "browser_verified"
                    and cookie.get("value")
                    and (
                        not host
                        or not domain
                        or host == domain
                        or host.endswith("." + domain)
                        or domain.endswith("." + host)
                    )
                ):
                    verified = True
                    break
            if verified:
                break
            time.sleep(0.4)
        if not verified:
            raise RuntimeError("浏览器未在等待时间内完成观影站点安全验证")
        for _ in range(12):
            try:
                title = str(browser.evaluate("document.title", await_promise=False) or "")
            except Exception:  # noqa: BLE001
                title = ""
            if title and "安全验证" not in title:
                break
            time.sleep(0.4)
        time.sleep(0.5)
        return browser
    except Exception:
        browser.close()
        raise


def guanying_browser_login_start(
    base_url: str,
    username: str,
    password: str,
    browser_config: dict,
) -> dict:
    """Use direct CDP browser control to pass POW and start Guanying login."""
    base = str(base_url or "").rstrip("/")
    if not username or not password:
        return {"ok": False, "need_captcha": False, "message": "请填写观影账号和密码"}
    browser = None
    try:
        browser = _guanying_cdp_open(base, browser_config)
        login_text = browser.evaluate(
            """(async ({username, password}) => {
                const body = new URLSearchParams({code: '', siteid: '1', dosubmit: '1', username, password, cookietime: '10506240'});
                const response = await fetch('/user/login', {
                    method: 'POST', credentials: 'include',
                    headers: {'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8', 'X-Requested-With': 'XMLHttpRequest'},
                    body
                });
                return await response.text();
            })"""
            + f"({json.dumps({'username': username, 'password': password})})",
        )
        payload = _guanying_parse_login_response(login_text or "")
        if str(payload.get("code")) in {"0", "200"}:
            return {
                "ok": True,
                "need_captcha": False,
                "message": "观影账号登录通过",
                "storage_state": browser.storage_snapshot(base),
            }
        message = str(payload.get("msg") or "观影登录失败")
        needs_captcha = bool(payload.get("captcha")) or "验证码" in message
        if not needs_captcha:
            return {"ok": False, "need_captcha": False, "message": f"观影登录失败：{message}"}
        captcha_text = browser.evaluate(
            """(async () => {
                const response = await fetch('/res/captcha/2', {
                    method: 'POST', credentials: 'include',
                    headers: {'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8', 'X-Requested-With': 'XMLHttpRequest'},
                    body: 'webp='
                });
                return await response.text();
            })()"""
        )
        captcha_payload = json.loads(captcha_text) if captcha_text else {}
        if not captcha_payload.get("img"):
            return {"ok": False, "need_captcha": False, "message": "取观影验证码失败"}
        text_images = captcha_payload.get("text_img") if isinstance(captcha_payload.get("text_img"), list) else []
        text = str(captcha_payload.get("text") or "")
        return {
            "ok": False,
            "need_captcha": True,
            "message": "请按顺序点击观影验证码图片，然后点击“验证并登录”",
            "captcha": {
                "image": f"data:image/{captcha_payload.get('type') or 'jpeg'};base64,{captcha_payload['img']}",
                "text": text,
                "text_images": [f"data:image/png;base64,{item}" for item in text_images if str(item).strip()],
                "count": len(text) or len(text_images),
                "width": 350,
                "height": 200,
            },
            "storage_state": browser.storage_snapshot(base),
        }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "need_captcha": False, "message": f"观影浏览器登录失败：{exc}"}
    finally:
        if browser is not None:
            browser.close()


def guanying_browser_verify_captcha(
    base_url: str,
    storage_state: dict,
    username: str,
    password: str,
    points: list,
    browser_config: dict,
) -> dict:
    """Validate captcha and submit login in a direct-CDP browser session."""
    base = str(base_url or "").rstrip("/")
    coords = []
    for point in points or []:
        try:
            x = max(0, min(350, int(round(float(point[0])))))
            y = max(0, min(200, int(round(float(point[1])))))
        except (TypeError, ValueError, IndexError):
            continue
        coords.append(f"{x},{y}")
    if not coords:
        return {"ok": False, "need_captcha": True, "message": "请先点击验证码文字"}
    info = "-".join(coords) + ";350;200"
    browser = None
    try:
        from .cdp_client import CDPBrowser

        executable = str(browser_config.get("executable_path") or "").strip()
        if not executable:
            return {"ok": False, "need_captcha": False, "message": "请先下载内置浏览器或填写浏览器程序路径"}
        timeout = max(12.0, min(60.0, float(browser_config.get("timeout") or 45)))
        browser = CDPBrowser(
            executable,
            headless=bool(browser_config.get("headless", True)),
            timeout=timeout,
            proxy=str(browser_config.get("proxy") or ""),
        )
        browser.restore_storage(base, storage_state or {})
        time.sleep(0.8)
        check_text = browser.evaluate(
            """(async ({info}) => {
                const body = new URLSearchParams({do: 'check', info});
                const response = await fetch('/res/captcha/2', {
                    method: 'POST', credentials: 'include',
                    headers: {'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8', 'X-Requested-With': 'XMLHttpRequest'},
                    body
                });
                return await response.text();
            })"""
            + f"({json.dumps({'info': info})})",
        )
        try:
            check_payload = json.loads(check_text) if check_text else {}
        except Exception:  # noqa: BLE001
            check_payload = {}
        from .subscription_sources import _guanying_captcha_response_ok

        if not _guanying_captcha_response_ok(check_payload, check_text):
            return {
                "ok": False,
                "need_captcha": True,
                "message": str(check_payload.get("msg") or "未点中正确区域，请重试"),
            }
        login_text = browser.evaluate(
            """(async ({username, password, info}) => {
                const body = new URLSearchParams({code: info, siteid: '1', dosubmit: '1', username, password, cookietime: '10506240'});
                const response = await fetch('/user/login', {
                    method: 'POST', credentials: 'include',
                    headers: {'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8', 'X-Requested-With': 'XMLHttpRequest'},
                    body
                });
                return await response.text();
            })"""
            + f"({json.dumps({'username': username, 'password': password, 'info': info})})",
        )
        login_payload = _guanying_parse_login_response(login_text or "")
        if str(login_payload.get("code")) in {"0", "200"}:
            return {
                "ok": True,
                "need_captcha": False,
                "message": "观影账号登录通过",
                "storage_state": browser.storage_snapshot(base),
            }
        return {
            "ok": False,
            "need_captcha": bool(login_payload.get("captcha")),
            "message": f"观影登录失败：{login_payload.get('msg') or '账号或验证码未通过'}",
        }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "need_captcha": False, "message": f"观影验证码校验失败：{exc}"}
    finally:
        if browser is not None:
            try:
                browser.close()
            except Exception:  # noqa: BLE001
                pass


def guanying_browser_search(
    base_url: str,
    query: str,
    storage_state: dict,
    browser_config: dict,
) -> dict:
    """Run Guanying search and detail fetches inside the logged-in browser."""
    base = str(base_url or "").rstrip("/")
    executable = str(browser_config.get("executable_path") or "").strip()
    if not executable:
        return {"ok": False, "session_expired": False, "message": "请先下载内置浏览器或填写浏览器程序路径"}
    browser = None
    try:
        from .cdp_client import CDPBrowser

        timeout = max(12.0, min(60.0, float(browser_config.get("timeout") or 45)))
        browser = CDPBrowser(
            executable,
            headless=bool(browser_config.get("headless", True)),
            timeout=timeout,
            proxy=str(browser_config.get("proxy") or ""),
        )
        browser.restore_storage(base, storage_state or {})
        time.sleep(0.6)
        origin = str(browser.evaluate("location.origin", await_promise=False) or base).rstrip("/")
        search_url = origin + "/search?q=" + urllib.parse.quote(query) + "&type=4"
        body = browser.evaluate(
            """(async ({url}) => {
                try {
                    const response = await fetch(url, {credentials: 'include'});
                    return await response.text();
                } catch (error) {
                    return 'ERROR:' + error;
                }
            })"""
            + f"({json.dumps({'url': search_url})})"
        )
        body = str(body or "")
        if any(marker in body for marker in ("powSolve", "pow.core", "浏览器验证已过期", '"code":419')):
            return {
                "ok": False,
                "session_expired": True,
                "message": "观影登录状态已失效，请重新点击测试连接完成验证",
            }
        match = re.search(r"_obj\.search\s*=\s*(\{.*?\})\s*;", body, re.S)
        detail_pages: list[str] = []
        if match:
            try:
                payload = json.loads(match.group(1))
                rows = payload.get("l") if isinstance(payload, dict) else {}
                ids = rows.get("i") if isinstance(rows, dict) else []
                dirs = rows.get("d") if isinstance(rows, dict) else []
                urls = []
                for index, item_id in enumerate((ids or [])[:15]):
                    if not item_id:
                        continue
                    kind = str(dirs[index]) if index < len(dirs or []) and dirs[index] else "bt"
                    urls.append(f"{origin}/{'bt' if kind == 'bt' else kind}/{item_id}")
                if urls:
                    details = browser.evaluate(
                        """(async ({urls}) => {
                            return await Promise.all(urls.map(async (url) => {
                                try {
                                    const response = await fetch(url, {credentials: 'include'});
                                    return await response.text();
                                } catch (error) {
                                    return '';
                                }
                            }));
                        })"""
                        + f"({json.dumps({'urls': urls})})"
                    )
                    detail_pages = [str(item or "") for item in (details or [])]
            except Exception:  # noqa: BLE001
                detail_pages = []
        return {"ok": True, "body": body, "details": detail_pages, "base": origin}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "session_expired": False, "message": f"观影浏览器搜索失败：{exc}"}
    finally:
        if browser is not None:
            try:
                browser.close()
            except Exception:  # noqa: BLE001
                pass
