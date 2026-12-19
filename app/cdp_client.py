from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
import urllib.parse


class CDPError(RuntimeError):
    """A direct Chrome DevTools Protocol command failed."""


class CDPBrowser:
    """Small synchronous CDP client backed by websocket-client.

    Playwright's Node driver is intentionally not used here because custom
    CloakBrowser builds can close that driver connection.  This class launches
    the browser with a debugging port and speaks CDP directly.
    """

    def __init__(self, executable: str, *, headless: bool = True, timeout: float = 30.0, proxy: str = ""):
        self.executable = str(executable or "").strip()
        if not self.executable:
            raise CDPError("请先下载内置浏览器或配置浏览器路径")
        self.timeout = timeout
        self.profile_dir = tempfile.mkdtemp(prefix="strmbank-cdp-")
        self.process: subprocess.Popen | None = None
        self.ws = None
        self._next_id = 0
        self.session_id = ""
        self._open_browser(executable, headless, timeout, proxy)

    def _open_browser(self, executable: str, headless: bool, timeout: float, proxy: str = "") -> None:
        import websocket

        args = [
            executable,
            "--headless=new" if headless else "--headless",
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--remote-debugging-port=0",
            f"--user-data-dir={self.profile_dir}",
            "--no-first-run",
            "--no-default-browser-check",
            "--fingerprint=93456789",
            "--fingerprint-platform=windows",
        ]
        proxy_text = str(proxy or "").strip()
        if proxy_text:
            normalized = proxy_text if "://" in proxy_text else "http://" + proxy_text
            parsed = urllib.parse.urlsplit(normalized)
            if parsed.hostname:
                server = f"{parsed.scheme}://{parsed.hostname}"
                if parsed.port:
                    server += f":{parsed.port}"
                args.append("--proxy-server=" + server)
        self.process = subprocess.Popen(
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
                assert self.process is not None and self.process.stderr is not None
                for line in self.process.stderr:
                    lines.append(line.rstrip())
                    match = re.search(r"DevTools listening on (ws://\S+)", line)
                    if match and not endpoint:
                        endpoint.append(match.group(1))
                        break
            except Exception:  # noqa: BLE001
                pass
            finally:
                done.set()

        threading.Thread(target=read_stderr, daemon=True).start()
        deadline = time.time() + min(25.0, max(8.0, timeout))
        while time.time() < deadline and not endpoint:
            if self.process.poll() is not None:
                break
            done.wait(0.25)
        if not endpoint:
            detail = " | ".join(lines[-6:]) if lines else "浏览器进程没有输出调试地址"
            self.close()
            raise CDPError(f"浏览器启动失败：{detail[:500]}")
        try:
            self.ws = websocket.create_connection(
                endpoint[0],
                timeout=timeout,
                suppress_origin=True,
                max_size=16 * 1024 * 1024,
            )
            target = self.send("Target.createTarget", {"url": "about:blank"}, session=False)
            target_id = str(target.get("targetId") or "")
            attached = self.send(
                "Target.attachToTarget",
                {"targetId": target_id, "flatten": True},
                session=False,
            )
            self.session_id = str(attached.get("sessionId") or "")
            if not self.session_id:
                raise CDPError("浏览器没有返回可用页面会话")
            self.send("Page.enable")
            self.send("Runtime.enable")
            self.send("Network.enable")
        except Exception:
            self.close()
            raise

    def send(self, method: str, params: dict | None = None, *, session: bool = True):
        if self.ws is None:
            raise CDPError("浏览器连接已经关闭")
        self._next_id += 1
        command_id = self._next_id
        payload = {"id": command_id, "method": method, "params": params or {}}
        if session and self.session_id:
            payload["sessionId"] = self.session_id
        try:
            self.ws.send(json.dumps(payload, ensure_ascii=False))
        except Exception as exc:  # noqa: BLE001
            raise CDPError(f"浏览器调试连接发送失败：{exc}") from exc
        while True:
            try:
                raw = self.ws.recv()
            except Exception as exc:  # noqa: BLE001
                raise CDPError(f"浏览器调试连接已断开：{exc}") from exc
            if not raw:
                continue
            try:
                message = json.loads(raw)
            except Exception:  # noqa: BLE001
                continue
            if message.get("id") != command_id:
                continue
            if message.get("error"):
                error = message.get("error") or {}
                raise CDPError(str(error.get("message") or error))
            return message.get("result") or {}

    def evaluate(self, expression: str, *, await_promise: bool = True):
        result = self.send(
            "Runtime.evaluate",
            {
                "expression": expression,
                "awaitPromise": await_promise,
                "returnByValue": True,
                "userGesture": True,
            },
        )
        if result.get("exceptionDetails"):
            details = result.get("exceptionDetails") or {}
            text = (details.get("exception") or {}).get("description") or details.get("text") or "页面脚本执行失败"
            raise CDPError(str(text))
        return (result.get("result") or {}).get("value")

    def goto(self, url: str, wait_seconds: float = 0.8) -> None:
        result = self.send("Page.navigate", {"url": url})
        if result.get("errorText"):
            raise CDPError(f"页面打开失败：{result.get('errorText')}")
        deadline = time.time() + min(20.0, max(8.0, self.timeout))
        while time.time() < deadline:
            try:
                state = self.evaluate("document.readyState", await_promise=False)
            except CDPError:
                state = ""
            if state in {"interactive", "complete"}:
                break
            time.sleep(0.15)
        if wait_seconds > 0:
            time.sleep(wait_seconds)

    def cookies(self) -> list[dict]:
        result = self.send("Network.getAllCookies")
        cookies = result.get("cookies") or []
        return [item for item in cookies if isinstance(item, dict)]

    def set_cookies(self, cookies: list[dict]) -> None:
        allowed = {
            "name",
            "value",
            "domain",
            "path",
            "secure",
            "httpOnly",
            "sameSite",
            "expires",
            "priority",
            "sameParty",
            "sourceScheme",
            "sourcePort",
        }
        for cookie in cookies or []:
            if not isinstance(cookie, dict) or not cookie.get("name"):
                continue
            params = {key: cookie[key] for key in allowed if key in cookie and cookie[key] is not None}
            try:
                self.send("Network.setCookie", params)
            except CDPError:
                continue

    def storage_snapshot(self, base_url: str) -> dict:
        host = (urllib.parse.urlparse(base_url).hostname or "").lower()
        cookies = []
        for cookie in self.cookies():
            domain = str(cookie.get("domain") or "").lstrip(".").lower()
            if not host or not domain or host == domain or host.endswith("." + domain) or domain.endswith("." + host):
                cookies.append(cookie)
        storage: dict = {"local": {}, "session": {}}
        for key in ("local", "session"):
            storage[key] = self.evaluate(
                f"JSON.stringify(Object.assign({{}}, window.{key}Storage))",
                await_promise=False,
            ) or "{}"
        return {
            "base_url": base_url,
            "cookies": cookies,
            "local": storage["local"],
            "session": storage["session"],
        }

    def restore_storage(self, base_url: str, snapshot: dict) -> None:
        snapshot = snapshot if isinstance(snapshot, dict) else {}
        self.set_cookies(snapshot.get("cookies") or [])
        self.goto(base_url.rstrip("/") + "/")
        local_raw = snapshot.get("local") or "{}"
        session_raw = snapshot.get("session") or "{}"
        try:
            local = json.loads(local_raw) if isinstance(local_raw, str) else local_raw
            session = json.loads(session_raw) if isinstance(session_raw, str) else session_raw
        except Exception:  # noqa: BLE001
            local, session = {}, {}
        payload = json.dumps({"local": local or {}, "session": session or {}}, ensure_ascii=False)
        self.evaluate(
            "(data => { for (const key of Object.keys(data.local)) localStorage.setItem(key, data.local[key]); "
            "for (const key of Object.keys(data.session)) sessionStorage.setItem(key, data.session[key]); return true; })("
            + payload
            + ")"
        )

    def close(self) -> None:
        ws = getattr(self, "ws", None)
        if ws is not None:
            try:
                ws.close()
            except Exception:  # noqa: BLE001
                pass
            self.ws = None
        process = getattr(self, "process", None)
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
            self.process = None
        profile = getattr(self, "profile_dir", "")
        if profile:
            shutil.rmtree(profile, ignore_errors=True)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False
