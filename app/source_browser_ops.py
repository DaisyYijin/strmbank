from __future__ import annotations

import base64
import json
import random
import re
import time
import urllib.parse
from typing import Any

from .cdp_client import CDPBrowser
from .browser_login import GUANYING_BROWSER_UA


def _browser(base: str, browser_config: dict, storage_state: dict | None = None, *, timeout: float | None = None) -> CDPBrowser:
    executable = str(browser_config.get("executable_path") or "").strip()
    if not executable:
        raise RuntimeError("请先下载内置浏览器或填写浏览器程序路径")
    value = float(timeout or max(35.0, min(90.0, float(browser_config.get("timeout") or 60))))
    browser = CDPBrowser(
        executable,
        headless=bool(browser_config.get("headless", True)),
        timeout=value,
        proxy=str(browser_config.get("proxy") or ""),
    )
    try:
        if storage_state:
            browser.restore_storage(base, storage_state)
        else:
            browser.goto(base.rstrip("/") + "/", wait_seconds=1.2)
        return browser
    except Exception:
        browser.close()
        raise


def _origin(browser: CDPBrowser, base: str) -> str:
    return str(browser.evaluate("location.origin", await_promise=False) or base).rstrip("/")


def _fetch(browser: CDPBrowser, url: str, *, method: str = "GET", headers: dict | None = None, body: str | None = None) -> dict:
    payload = json.dumps({"url": url, "method": method, "headers": headers or {}, "body": body}, ensure_ascii=False)
    return browser.evaluate(
        """(async ({url, method, headers, body}) => {
            try {
                const response = await fetch(url, {method, headers, body: body == null ? undefined : body, credentials: 'include'});
                return {status: response.status, url: response.url, text: await response.text()};
            } catch (error) {
                return {status: 0, url, text: 'ERROR:' + error};
            }
        })("""
        + payload
        + ")"
    ) or {}


def _norm_title(value: object) -> str:
    text = str(value or "").lower()
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", text)


def _title_level(name: str, candidates: list[str]) -> int:
    key = _norm_title(name)
    if not key:
        return 0
    best = 0
    for candidate in candidates:
        other = _norm_title(candidate)
        if not other:
            continue
        if key == other:
            best = max(best, 3)
        elif key in other or other in key:
            best = max(best, 2)
    return best


def _parse_guanying_titles(body: str) -> list[dict]:
    match = re.search(r"_obj\.search\s*=\s*(\{.*?\})\s*;", body or "", re.S)
    if not match:
        return []
    try:
        payload = json.loads(match.group(1))
    except Exception:  # noqa: BLE001
        return []
    rows = payload.get("l") if isinstance(payload, dict) else None
    if not isinstance(rows, dict):
        return []
    ids, dirs, titles, years = rows.get("i") or [], rows.get("d") or [], rows.get("title") or [], rows.get("year") or []
    out = []
    for index, item_id in enumerate(ids):
        title = str(titles[index] if index < len(titles) else "").strip()
        if not item_id or not title:
            continue
        out.append({
            "id": str(item_id),
            "d": str(dirs[index] if index < len(dirs) else ""),
            "title": title,
            "year": str(years[index] if index < len(years) else ""),
        })
    return out


def _pick_guanying_title(media_type: str, names: list[str], year: str, titles: list[dict]) -> dict | None:
    best = None
    best_score = 0
    try:
        target_year = int(str(year or "")[:4])
    except ValueError:
        target_year = 0
    for title in titles:
        kind = str(title.get("d") or "")
        if media_type == "movie" and kind != "mv":
            continue
        if media_type == "tv" and kind not in {"tv", "ac"}:
            continue
        names_to_try = [title.get("title") or ""] + str(title.get("title") or "").split()
        level = max((_title_level(name, names_to_try) for name in names if name), default=0)
        if not level:
            continue
        score = level * 10
        try:
            site_year = int(str(title.get("year") or "")[:4])
        except ValueError:
            site_year = 0
        if target_year and site_year:
            diff = abs(site_year - target_year)
            if diff > 1:
                continue
            score += 5 if diff == 0 else 2
        if score > best_score:
            best, best_score = title, score
    return best


def guanying_browser_lookup(
    base_url: str,
    query: str,
    original_title: str,
    media_type: str,
    tmdb_id: str,
    year: str,
    storage_state: dict,
    browser_config: dict,
) -> dict:
    """Reference-style Guanying lookup: search movie title, match, then read downurl JSON."""
    base = str(base_url or "").rstrip("/")
    browser = None
    try:
        browser = _browser(base, browser_config, storage_state)
        origin = _origin(browser, base)
        names = [query, original_title]
        candidates = []
        body = str(_fetch(browser, origin + "/search?q=" + urllib.parse.quote(query) + "&type=0&mode=2").get("text") or "")
        if any(marker in body for marker in ("powSolve", "pow.core", "浏览器验证已过期", '"code":419')):
            return {"ok": False, "session_expired": True, "message": "观影登录状态已失效，请重新点击测试连接完成验证"}
        candidates = _parse_guanying_titles(body)
        selected = _pick_guanying_title(media_type, names, year, candidates)
        if selected is None and original_title and _norm_title(original_title) != _norm_title(query):
            more_body = str(_fetch(browser, origin + "/search?q=" + urllib.parse.quote(original_title) + "&type=0&mode=2").get("text") or "")
            more = _parse_guanying_titles(more_body)
            seen = {(item["d"], item["id"]) for item in candidates}
            for item in more:
                if (item["d"], item["id"]) not in seen:
                    candidates.append(item)
            selected = _pick_guanying_title(media_type, names, year, candidates)
        if selected is None:
            return {"ok": True, "found": False, "base": origin, "message": f"站内搜到 {len(candidates)} 部影片，类型、片名或年份没有匹配", "detail": {}}
        detail_path = "/res/downurl/" + urllib.parse.quote(str(selected["d"])) + "/" + urllib.parse.quote(str(selected["id"]))
        detail_text = str(_fetch(browser, origin + detail_path).get("text") or "")
        try:
            detail = json.loads(detail_text)
        except Exception:  # noqa: BLE001
            return {"ok": False, "found": False, "message": "观影资源清单不是有效 JSON，站点可能已改版", "body": detail_text[:300]}
        return {"ok": True, "found": True, "base": origin, "selected": selected, "detail": detail}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "found": False, "message": f"观影浏览器查询失败：{exc}"}
    finally:
        if browser is not None:
            browser.close()


MUKAKU_APP_ID = "83768d9ad4"
MUKAKU_IDENTITY = "23734adac0301bccdcb107c4aa21f96c"


def _mukaku_detail_id(video: dict) -> str:
    # The detail API expects the Douban id when the search row has one.
    for key in ("doub_id", "id"):
        raw = video.get(key)
        if raw in (None, ""):
            continue
        try:
            value = int(str(raw).strip())
        except (TypeError, ValueError):
            continue
        if value > 0:
            return str(value)
    return ""


def _mukaku_on_waf(browser: CDPBrowser) -> bool:
    return bool(browser.evaluate(
        "() => location.pathname.toUpperCase().startsWith('/WAF/VERIFY/') || !!document.querySelector('input[name=GOEDGE_WAF_CAPTCHA_ID]')",
        await_promise=False,
    ))


def _mukaku_drag_slider(browser: CDPBrowser) -> bool:
    deadline = time.time() + 10
    pos = None
    while time.time() < deadline:
        pos = browser.evaluate(
            """() => {
                const h = document.getElementById('handler'), i = document.getElementById('input');
                if (!h || !i) return null;
                const a = h.getBoundingClientRect(), b = i.getBoundingClientRect();
                if (!a.width || !b.width) return null;
                return {hx: a.left + a.width / 2, hy: a.top + a.height / 2, ex: b.right - a.width / 2};
            }""",
            await_promise=False,
        )
        if isinstance(pos, dict) and pos.get("hx"):
            break
        time.sleep(0.4)
    if not isinstance(pos, dict) or not pos.get("hx"):
        return False
    x, y = float(pos["hx"]) + random.randint(-3, 3), float(pos["hy"]) + random.randint(-3, 3)
    sx, sy = x - 120 - random.randint(0, 70), y + 60 + random.randint(0, 50)
    for index in range(13):
        f = index / 12
        browser.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": sx + (x - sx) * f, "y": sy + (y - sy) * f})
        time.sleep(0.008 + random.random() * 0.01)
    time.sleep(0.12 + random.random() * 0.1)
    browser.send("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y, "button": "left", "buttons": 1, "clickCount": 1})
    ex = float(pos["ex"]) + 6 + random.randint(0, 9)
    steps = 25 + random.randint(0, 9)
    cx, cy = x, y
    for index in range(1, steps + 1):
        f = index / steps
        f = f * f * (3 - 2 * f)
        cx, cy = x + (ex - x) * f, y + random.randint(-1, 1)
        browser.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": cx, "y": cy, "button": "left", "buttons": 1})
        time.sleep(0.01 + random.random() * 0.015)
    time.sleep(0.1 + random.random() * 0.1)
    browser.send("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": cx, "y": cy, "button": "left", "buttons": 0, "clickCount": 1})
    return True


def _mukaku_pass_waf(browser: CDPBrowser) -> None:
    try:
        on_waf = _mukaku_on_waf(browser)
    except Exception:  # noqa: BLE001
        time.sleep(1)
        on_waf = _mukaku_on_waf(browser)
    if not on_waf:
        return
    for attempt in range(3):
        if not _mukaku_drag_slider(browser):
            time.sleep(0.6)
            continue
        deadline = time.time() + 15
        while time.time() < deadline:
            time.sleep(0.7)
            try:
                if not _mukaku_on_waf(browser):
                    time.sleep(0.8)
                    return
            except Exception:  # noqa: BLE001
                continue
        try:
            browser.send("Page.reload", {"ignoreCache": True})
            time.sleep(1.2)
        except Exception:  # noqa: BLE001
            pass
    raise RuntimeError("拖了 3 次滑块都没有通过不太灵 WAF 验证")


def _mukaku_fetch(browser: CDPBrowser, origin: str, method: str, full_url: str, body: str | None, token: str) -> dict:
    parsed = urllib.parse.urlsplit(full_url)
    relative = parsed.path + (("?" + parsed.query) if parsed.query else "")
    expression = """(async ({method, url, body, token}) => {
        const headers = {'Accept': 'application/json;charset=UTF-8'};
        if (body != null) headers['Content-Type'] = 'application/json;charset=UTF-8';
        if (token) headers['Authorization'] = 'Bearer ' + token;
        try {
            const r = await fetch(url, {method, headers, body: body == null ? undefined : body, credentials: 'include'});
            const text = await r.text();
            return {status: r.status, text, waf: /\\/WAF\\/VERIFY\\//i.test(r.url) || text.includes('GOEDGE_WAF_CAPTCHA_ID')};
        } catch (error) { return {status: 0, text: 'ERROR:' + error, waf: false}; }
    })(""" + json.dumps({"method": method, "url": relative, "body": body, "token": token}, ensure_ascii=False) + ")"
    result = browser.evaluate(expression) or {}
    if result.get("waf"):
        browser.goto(origin + relative, wait_seconds=0.8)
        _mukaku_pass_waf(browser)
        result = browser.evaluate(expression) or {}
        if result.get("waf"):
            raise RuntimeError("通过 WAF 后接口仍被拦截")
    if int(result.get("status") or 0) in {307, 403, 501}:
        # GoEdge can answer an API call with a short "request not completed"
        # page without the usual WAF form fields. Refresh the clearance once.
        browser.goto(origin + "/", wait_seconds=0.8)
        _mukaku_pass_waf(browser)
        result = browser.evaluate(expression) or {}
    return result


def _mukaku_envelope(result: dict) -> Any:
    if int(result.get("status") or 0) != 200:
        raise RuntimeError(f"不太灵返回 HTTP {result.get('status')}：{str(result.get('text') or '')[:100]}")
    payload = json.loads(result.get("text") or "{}")
    if int(payload.get("code") or 0) != 200 or not payload.get("success"):
        raise RuntimeError(str(payload.get("message") or "不太灵接口返回失败"))
    return payload.get("data")


def _mukaku_scan_resources(node: Any, depth: int = 0, out: list | None = None, seen: set | None = None) -> list[dict]:
    out = out if out is not None else []
    seen = seen if seen is not None else set()
    if depth > 20:
        return out
    if isinstance(node, dict):
        link = node.get("link")
        if isinstance(link, str) and link and link not in seen:
            seen.add(link)
            code = node.get("code")
            out.append({"link": link, "seed_name": str(node.get("seed_name") or ""), "code": "" if code in (None, "null") else str(code)})
        for value in node.values():
            _mukaku_scan_resources(value, depth + 1, out, seen)
    elif isinstance(node, list):
        for value in node:
            _mukaku_scan_resources(value, depth + 1, out, seen)
    return out


def _mukaku_api_call(
    browser: CDPBrowser,
    origin: str,
    method: str,
    path: str,
    params: dict | None,
    body: Any,
    token: str,
) -> Any:
    query = dict(params or {})
    query.setdefault("app_id", MUKAKU_APP_ID)
    query.setdefault("identity", MUKAKU_IDENTITY)
    full = origin + "/prod/api/v1/" + path.lstrip("/") + "?" + urllib.parse.urlencode(query)
    body_text = json.dumps(body, ensure_ascii=False) if body is not None else None
    result = _mukaku_fetch(browser, origin, method, full, body_text, token)
    return _mukaku_envelope(result)


def mukaku_browser_get_captcha(
    base_url: str,
    browser_config: dict,
    storage_state: dict | None = None,
) -> dict:
    """Open Mukaku through CloakBrowser/WAF and fetch its login image captcha."""
    base = str(base_url or "https://web5.mukaku.com").rstrip("/")
    browser = None
    try:
        browser = _browser(base, browser_config, storage_state)
        origin = _origin(browser, base)
        _mukaku_pass_waf(browser)
        data = _mukaku_api_call(browser, origin, "GET", "getCaptcha", None, None, "") or {}
        key = str(data.get("key") or "")
        image = str(data.get("img") or "")
        if not key or not image:
            return {"ok": False, "message": "不太灵验证码响应缺少图片或会话标识"}
        if not image.startswith("data:image/"):
            image = "data:image/png;base64," + image
        return {
            "ok": True,
            "key": key,
            "image": image,
            "storage_state": browser.storage_snapshot(base),
        }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "message": f"获取不太灵图形验证码失败：{exc}"}
    finally:
        if browser is not None:
            browser.close()


def mukaku_browser_login(
    base_url: str,
    username: str,
    password: str,
    code: str,
    key: str,
    browser_config: dict,
    storage_state: dict | None = None,
) -> dict:
    """Submit Mukaku username/password/captcha inside the browser origin and return access token."""
    base = str(base_url or "https://web5.mukaku.com").rstrip("/")
    browser = None
    try:
        if not username or not password:
            return {"ok": False, "message": "请填写不太灵影视账号和密码"}
        if not code or not key:
            return {"ok": False, "message": "请填写图形验证码"}
        browser = _browser(base, browser_config, storage_state)
        origin = _origin(browser, base)
        _mukaku_pass_waf(browser)
        data = _mukaku_api_call(
            browser,
            origin,
            "POST",
            "login",
            None,
            {"username": username, "password": password, "code": code, "key": key},
            "",
        ) or {}
        token = str(data.get("access_token") or "")
        if not token:
            return {"ok": False, "message": "不太灵登录响应没有包含 access_token"}
        return {
            "ok": True,
            "token": token,
            "message": "不太灵影视账号登录通过",
            "storage_state": browser.storage_snapshot(base),
        }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "message": f"不太灵账号登录失败：{exc}"}
    finally:
        if browser is not None:
            browser.close()


def mukaku_browser_lookup(
    base_url: str,
    query: str,
    original_title: str,
    media_type: str,
    tmdb_id: str,
    year: str,
    token: str,
    browser_config: dict,
    storage_state: dict | None = None,
) -> dict:
    base = str(base_url or "https://web5.mukaku.com").rstrip("/")
    browser = None
    try:
        browser = _browser(base, browser_config, storage_state)
        browser.send("Emulation.setDeviceMetricsOverride", {"width": 1920, "height": 947, "deviceScaleFactor": 1, "mobile": False})
        origin = _origin(browser, base)
        _mukaku_pass_waf(browser)
        token = str(token or "").strip().strip('"').strip("'")
        if token.lower().startswith("bearer "):
            token = token[7:].strip()

        def search(keyword: str) -> list[dict]:
            params = urllib.parse.urlencode({"sb": keyword, "page": "1", "limit": "20", "app_id": MUKAKU_APP_ID, "identity": MUKAKU_IDENTITY})
            result = _mukaku_fetch(browser, origin, "GET", origin + "/prod/api/v1/getVideoList?" + params, None, token)
            data = _mukaku_envelope(result) or {}
            rows = data.get("data") if isinstance(data, dict) else data
            return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []

        videos = search(query)
        if not videos and original_title and _norm_title(original_title) != _norm_title(query):
            videos = search(original_title)
        best, best_score = None, 0
        target_year = str(year or "")[:4]
        for video in videos:
            level = max((_title_level(name, [str(video.get("title") or ""), str(video.get("otitle") or "")]) for name in (query, original_title) if name), default=0)
            if not level:
                continue
            score = level * 10
            if target_year and str(video.get("years") or "").strip().startswith(target_year):
                score += 5
            if score > best_score:
                best, best_score = video, score
        if best is None:
            message = f"站内搜到 {len(videos)} 部影片，但片名或年份没有匹配" if videos else "不太灵没有找到匹配影片"
            return {"ok": True, "found": False, "message": message, "items": [], "storage_state": browser.storage_snapshot(base)}
        resources = []
        detail_id = _mukaku_detail_id(best)
        if token and detail_id:
            params = urllib.parse.urlencode({"id": detail_id, "app_id": MUKAKU_APP_ID, "identity": MUKAKU_IDENTITY})
            result = _mukaku_fetch(browser, origin, "GET", origin + "/prod/api/v1/getVideoDetail?" + params, None, token)
            resources = _mukaku_scan_resources(_mukaku_envelope(result))
        return {
            "ok": True,
            "found": True,
            "title": str(best.get("title") or ""),
            "year": str(best.get("years") or ""),
            "items": resources,
            "storage_state": browser.storage_snapshot(base),
        }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "found": False, "message": f"不太灵浏览器操作失败：{exc}", "items": []}
    finally:
        if browser is not None:
            browser.close()


DIAN_BASE = "https://m.dian115.com"
DIAN_SIGN_JS = r'''() => {
  if (window.__s115dian) return
  const b64u = (buf) => { let s = ''; const a = new Uint8Array(buf); for (let i = 0; i < a.length; i++) s += String.fromCharCode(a[i]); return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '') }
  const DB = 'portal-browser-security-v1', STORE = 'keys', KID = 'request-signing-p256'
  const st = { key: null, proof: null, proofExp: 0, sess: false, skew: 0 }
  const base = { 'Content-Type': 'application/json', 'X-Requested-With': 'XMLHttpRequest' }
  const openDB = () => new Promise((ok, bad) => {
    const r = indexedDB.open(DB, 1)
    r.onupgradeneeded = () => { if (!r.result.objectStoreNames.contains(STORE)) r.result.createObjectStore(STORE, { keyPath: 'id' }) }
    r.onsuccess = () => ok(r.result); r.onerror = () => bad(r.error)
  })
  async function loadKey() {
    if (st.key) return st.key
    try {
      const db = await openDB()
      const rec = await new Promise((ok) => { const q = db.transaction(STORE, 'readonly').objectStore(STORE).get(KID); q.onsuccess = () => ok(q.result || null); q.onerror = () => ok(null) })
      db.close()
      if (rec && rec.privateKey && rec.publicJWK && rec.publicJWK.x) { st.key = rec; return rec }
    } catch (e) {}
    const kp = await crypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, false, ['sign', 'verify'])
    const jwk = await crypto.subtle.exportKey('jwk', kp.publicKey)
    const rec = { id: KID, privateKey: kp.privateKey, publicJWK: jwk }
    try {
      const db = await openDB()
      await new Promise((ok) => { const t = db.transaction(STORE, 'readwrite'); t.objectStore(STORE).put(rec); t.oncomplete = ok; t.onerror = ok; t.onabort = ok })
      db.close()
    } catch (e) {}
    st.key = rec
    return rec
  }
  async function proof(force) {
    if (!force && st.proof && st.proofExp - Date.now() > 30000) return st.proof
    const r = await fetch('/api/portal/auth/browser-challenge', { credentials: 'include', headers: base })
    const j = await r.json().catch(() => ({}))
    if (j.enabled === false || !j.proof) { st.proof = null; return null }
    st.proof = String(j.proof)
    st.proofExp = j.expires_at ? Date.parse(j.expires_at) : Date.now() + Math.max(Number(j.ttl) || 600, 60) * 1000
    return st.proof
  }
  async function session(pf, force) {
    if (st.sess && !force) return
    const k = await loadKey()
    const h = { ...base }; if (pf) h['X-Portal-Browser-Proof'] = pf
    const { kty, crv, x, y } = k.publicJWK
    const r = await fetch('/api/portal/auth/browser-session', { method: 'POST', credentials: 'include', headers: h, body: JSON.stringify({ public_jwk: { kty, crv, x, y } }) })
    const j = await r.json().catch(() => ({}))
    const srv = Number(j.server_time_ms)
    st.skew = Number.isFinite(srv) ? srv - Date.now() : 0
    st.sess = true
  }
  async function call(method, path, body, retried) {
    const pf = await proof(retried)
    await session(pf, retried)
    const u = '/api/portal' + path
    const pathname = new URL(u, location.origin).pathname
    const ts = String(Math.round(Date.now() + st.skew))
    const nb = new Uint8Array(24); crypto.getRandomValues(nb); const nonce = b64u(nb)
    const msg = 'portal-browser-request/v1\n' + method.toUpperCase() + '\n' + pathname + '\n' + ts + '\n' + nonce
    const k = await loadKey()
    const sig = await crypto.subtle.sign({ name: 'ECDSA', hash: 'SHA-256' }, k.privateKey, new TextEncoder().encode(msg))
    const h = { ...base, 'X-Portal-Browser-TS': ts, 'X-Portal-Browser-Nonce': nonce, 'X-Portal-Browser-Sig': b64u(sig) }
    if (pf) h['X-Portal-Browser-Proof'] = pf
    const r = await fetch(u, { method, credentials: 'include', headers: h, body: body == null ? undefined : JSON.stringify(body) })
    const text = await r.text()
    if (!retried && r.status === 403 && /browser_proof/.test(text)) return call(method, path, body, true)
    return { status: r.status, text }
  }
  window.__s115dian = (method, path, body) => call(method, path, body, false)
}'''


def dian_resource_key(media_type: str, tmdb_id: str) -> str:
    raw = bytearray(f"1|tmdb|{media_type}|{tmdb_id}|0".encode("utf-8"))
    mask = [55, 161, 92, 233]
    for index in range(len(raw)):
        raw[index] ^= mask[index % 4]
    return base64.urlsafe_b64encode(bytes(raw)).decode("ascii").rstrip("=")


def _dian_call(browser: CDPBrowser, method: str, path: str, body: Any = None) -> tuple[int, dict]:
    expression = (
        "(async (m, p, b) => await window.__s115dian(m, p, b))("
        + ", ".join(json.dumps(item, ensure_ascii=False) for item in (method, path, body))
        + ")"
    )
    result = browser.evaluate(expression) or {}
    status = int(result.get("status") or 0)
    text = str(result.get("text") or "")
    try:
        payload = json.loads(text) if text else {}
    except Exception:  # noqa: BLE001
        payload = {}
    return status, payload if isinstance(payload, dict) else {}


def _dian_error(status: int, payload: dict) -> str:
    code = str(payload.get("code") or "")
    return str(payload.get("msg") or payload.get("message") or code or f"HTTP {status}")


def _dian_ensure_login(browser: CDPBrowser, email: str, password: str) -> dict:
    status, me_payload = _dian_call(browser, "GET", "/me")
    if status == 200 and str(me_payload.get("code") or "ok") == "ok":
        return me_payload.get("user") or {}
    code = str(me_payload.get("code") or "")
    if status != 401 and code not in {"no_token", "invalid_token", "token_revoked", "unauthorized"}:
        raise RuntimeError(f"癫影账号状态查询失败：{_dian_error(status, me_payload)}")
    if not email or not password:
        raise RuntimeError("未配置癫影邮箱和密码")
    status, policy = _dian_call(browser, "GET", "/auth/policy")
    if status == 200 and policy.get("turnstile_enabled"):
        raise RuntimeError("癫影登录要求人机验证，请在浏览器中完成")
    status, login_payload = _dian_call(browser, "POST", "/auth/login", {"email": email, "password": password})
    if status not in {200, 201} or str(login_payload.get("code") or "ok") != "ok":
        raise RuntimeError(f"癫影登录失败：{_dian_error(status, login_payload)}")
    status, me_payload = _dian_call(browser, "GET", "/me")
    if status != 200 or str(me_payload.get("code") or "ok") != "ok":
        raise RuntimeError("癫影登录后读取账号失败")
    return me_payload.get("user") or {}


def _dian_title(share: dict, fallback: str) -> str:
    name = next((str(share.get(key) or "").strip() for key in ("title_override", "offline_title", "file_name", "resource_title") if str(share.get(key) or "").strip()), "") or fallback
    tags = share.get("tag_decoded") if isinstance(share.get("tag_decoded"), dict) else {}
    extra = []
    low = name.lower()
    for key in ("resolution", "source", "video_codec", "hdr", "audio_codec"):
        value = str(tags.get(key) or "").strip()
        if value and value.lower() not in low:
            extra.append(value)
    if str(share.get("media_type") or "") == "tv":
        seasons = [int(x) for x in str(share.get("seasons_csv") or "").split(",") if str(x).strip().isdigit()]
        if not seasons and int(share.get("season") or 0) > 0:
            seasons = [int(share.get("season") or 0)]
        if seasons:
            mark = f"S{seasons[0]:02d}-S{seasons[-1]:02d}" if len(seasons) > 1 else f"S{seasons[0]:02d}"
            if mark.upper() not in name.upper():
                name = f"[{mark}] {name}"
    return name + ((" " + " ".join(extra)) if extra else "")


def dian_browser_operation(
    email: str,
    password: str,
    media_type: str,
    tmdb_id: str,
    browser_config: dict,
    storage_state: dict | None = None,
    base_url: str = DIAN_BASE,
) -> dict:
    """Signed Dianying API calls inside a real browser page, mirroring dianweb.go."""
    base = str(base_url or DIAN_BASE).rstrip("/")
    browser = None
    try:
        browser = _browser(base, browser_config, storage_state)
        for _ in range(25):
            try:
                title = str(browser.evaluate("document.title", await_promise=False) or "")
            except Exception:  # noqa: BLE001
                title = ""
            if title and not any(marker in title.lower() for marker in ("just a moment", "attention required", "cloudflare")):
                break
            time.sleep(1.0)
        browser.evaluate("(" + DIAN_SIGN_JS + ")()")
        user = _dian_ensure_login(browser, email, password)
        if not media_type and not tmdb_id:
            return {"ok": True, "message": f"癫影登录正常：{user.get('nickname') or email}", "storage_state": browser.storage_snapshot(base)}
        key = dian_resource_key(media_type, str(tmdb_id))
        status, payload = _dian_call(browser, "GET", "/resource-detail?key=" + urllib.parse.quote(key))
        if status != 200 or str(payload.get("code") or "ok") != "ok":
            raise RuntimeError(f"读取癫影资源失败：{_dian_error(status, payload)}")
        resource = payload.get("resource") if isinstance(payload.get("resource"), dict) else {}
        fallback = str(resource.get("title") or "")
        items = []
        for share in payload.get("shares") or []:
            if not isinstance(share, dict) or int(share.get("id") or 0) <= 0:
                continue
            if share.get("status") and share.get("status") != "active":
                continue
            title = _dian_title(share, fallback)
            url = str(share.get("url_115") or share.get("url") or "").strip()
            code = str(share.get("receive_code") or "").strip()
            if not url and share.get("share_code"):
                url = "https://115cdn.com/s/" + str(share.get("share_code"))
                if code:
                    url += "?password=" + urllib.parse.quote(code)
            locked = not bool(url)
            cost = share.get("unlock_cost")
            if locked:
                if cost is not None:
                    title += f" · 待解锁（{cost} 积分）"
                url = base + "/r/" + urllib.parse.quote(key) if key else base + "/"
            item = {
                "title": title,
                "url": url,
                "type": "115" if "115" in url else ("magnet" if url.startswith("magnet:") else "link"),
                "source": "颠影",
                "password": code,
                "size": str(share.get("total_size_human") or ""),
                "date": str(share.get("created_at") or "")[:10],
                "needs_unlock": locked,
                "unlock_points": cost if cost is not None else None,
                "unlock_id": share.get("id"),
                "unlock_key": key,
            }
            items.append(item)
        return {"ok": True, "items": items, "storage_state": browser.storage_snapshot(base)}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "message": f"癫影浏览器操作失败：{exc}", "items": []}
    finally:
        if browser is not None:
            browser.close()


def _re0_visible_selector(browser: CDPBrowser, selector: str) -> bool:
    try:
        return bool(browser.evaluate(
            "((sel) => !!([...document.querySelectorAll(sel)].find(e => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden')))("
            + json.dumps(selector)
            + ")",
            await_promise=False,
        ))
    except Exception:  # noqa: BLE001
        return False


def _re0_on_login_page(browser: CDPBrowser) -> bool:
    """True when the site has sent the page back to its login screen."""
    try:
        path = str(browser.evaluate("location.pathname", await_promise=False) or "")
        if path.rstrip("/") == "/login":
            return True
        return _re0_visible_selector(browser, "input[name='password'], input[type='password']")
    except Exception:  # noqa: BLE001
        return False


def _re0_restore_local_storage(browser: CDPBrowser, state: dict) -> None:
    """Restore only web storage; RE0's auth lives in IndexedDB and cookies must stay fresh."""
    data: dict[str, dict] = {}
    for key in ("local", "session"):
        raw = state.get(key)
        try:
            value = json.loads(raw) if isinstance(raw, str) else raw
        except Exception:  # noqa: BLE001
            value = {}
        data[key] = value if isinstance(value, dict) else {}
    if not data["local"] and not data["session"]:
        return
    try:
        browser.evaluate(
            "(data => { for (const key of Object.keys(data.local)) localStorage.setItem(key, data.local[key]); "
            "for (const key of Object.keys(data.session)) sessionStorage.setItem(key, data.session[key]); return true; })("
            + json.dumps(data, ensure_ascii=False)
            + ")"
        )
    except Exception:  # noqa: BLE001
        pass


def _re0_dialog_open(browser: CDPBrowser) -> bool:
    """True while the site's announcement modal is blocking the page."""
    try:
        return bool(browser.evaluate(
            "(() => [...document.querySelectorAll('[role=\"dialog\"], [role=\"alertdialog\"]')]"
            ".some(el => el.getClientRects().length > 0 && (el.innerText || '').includes('公告')))()",
            await_promise=False,
        ))
    except Exception:  # noqa: BLE001
        return False


def _re0_menu_open(browser: CDPBrowser) -> bool:
    """True while RE0's user menu is open; its check-in item may still be rendering."""
    try:
        return bool(browser.evaluate(
            "(() => [...document.querySelectorAll('button, [role=\"menuitem\"], [role=\"button\"], a')]"
            ".some(el => el.getClientRects().length > 0 && (el.innerText || '').trim() === '退出登录'))()",
            await_promise=False,
        ))
    except Exception:  # noqa: BLE001
        return False


def _re0_login(base: str, username: str, password: str, browser_config: dict, storage_state: dict | None = None) -> tuple[CDPBrowser | None, str]:
    browser = None
    try:
        # RE0 把会话绑定在浏览器 IndexedDB（hdh-secure-bind），换浏览器恢复后会被踢回登录页，所以总是重新登录。
        browser = _browser(base, browser_config)
        if isinstance(storage_state, dict):
            _re0_restore_local_storage(browser, storage_state)
        user_sel = "input[name='username'], input[name='email'], input[type='email'], input[autocomplete='username'], input[placeholder*='邮箱'], input[placeholder*='email'], input[placeholder*='用户名']"
        pass_sel = "input[name='password'], input[type='password']"
        menu_sel = "button[aria-label='打开用户菜单'], button[aria-label='Open user menu']"
        deadline = time.time() + 15
        need_login = False
        confirmed = False
        while time.time() < deadline:
            path = str(browser.evaluate("location.pathname", await_promise=False) or "")
            if path.rstrip("/") == "/login" or _re0_visible_selector(browser, pass_sel):
                need_login = True
                break
            if _re0_visible_selector(browser, menu_sel):
                confirmed = True
                break
            time.sleep(0.4)
        if not need_login and not confirmed:
            title = str(browser.evaluate("document.title", await_promise=False) or "")
            raise RuntimeError(
                "RE0 页面未完成加载或触发站点人机验证"
                + (f"：{title[:80]}" if title else "")
            )
        if need_login:
            if not username or not password:
                raise RuntimeError("未配置 RE0 账号和密码")
            fill_js = """(({userSel, passSel, username, password}) => {
                const setValue = (el, value) => {
                    if (!el) return false;
                    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
                    setter.call(el, value);
                    el.dispatchEvent(new Event('input', {bubbles: true}));
                    el.dispatchEvent(new Event('change', {bubbles: true}));
                    return true;
                };
                const user = document.querySelector(userSel), pass = document.querySelector(passSel);
                return {user: setValue(user, username), pass: setValue(pass, password)};
            })"""
            read_js = """(({userSel, passSel}) => {
                const user = document.querySelector(userSel), pass = document.querySelector(passSel);
                return {user: user ? String(user.value || '') : '', pass: pass ? String(pass.value || '') : ''};
            })"""
            filled = False
            for attempt in range(3):
                result = browser.evaluate(
                    fill_js + "(" + json.dumps({"userSel": user_sel, "passSel": pass_sel, "username": username, "password": password}, ensure_ascii=False) + ")",
                    await_promise=False,
                ) or {}
                if not result.get("user"):
                    raise RuntimeError("RE0 登录页没有找到账号输入框")
                if not result.get("pass"):
                    raise RuntimeError("RE0 登录页没有找到密码输入框")
                time.sleep(0.45)
                values = browser.evaluate(
                    read_js + "(" + json.dumps({"userSel": user_sel, "passSel": pass_sel}) + ")",
                    await_promise=False,
                ) or {}
                if values.get("user") == username and values.get("pass") == password:
                    filled = True
                    break
            if not filled:
                raise RuntimeError("RE0 登录表单填写后没有保留，页面可能改版或浏览器拦截了输入")
            rect = browser.evaluate(
                """(() => {
                    const visible = (el) => el && el.getClientRects().length && getComputedStyle(el).visibility !== 'hidden';
                    const btn = [...document.querySelectorAll("button[type='submit'], button")].find(el => visible(el) && /^\\s*(登录|登 录|Login|Sign in)\\s*$/i.test((el.innerText || '').trim()));
                    if (!btn) return null;
                    const r = btn.getBoundingClientRect();
                    return {x: r.left + r.width / 2, y: r.top + r.height / 2};
                })()""",
                await_promise=False,
            )
            if isinstance(rect, dict) and rect.get("x"):
                x, y = float(rect["x"]), float(rect["y"])
                browser.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y})
                time.sleep(0.08)
                browser.send("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y, "button": "left", "buttons": 1, "clickCount": 1})
                time.sleep(0.08)
                browser.send("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x, "y": y, "button": "left", "buttons": 0, "clickCount": 1})
            else:
                browser.evaluate(
                    """(() => {
                        const visible = (el) => el && el.getClientRects().length && getComputedStyle(el).visibility !== 'hidden';
                        const btn = [...document.querySelectorAll("button[type='submit'], button")].find(el => visible(el) && /^\\s*(登录|登 录|Login|Sign in)\\s*$/i.test((el.innerText || '').trim()));
                        if (btn) btn.click();
                        else { const form = document.querySelector('form'); if (form) form.requestSubmit(); }
                    })()""",
                    await_promise=False,
                )
            deadline = time.time() + 20
            hint = ""
            while time.time() < deadline:
                path = str(browser.evaluate("location.pathname", await_promise=False) or "")
                if path.rstrip("/") != "/login":
                    confirm_deadline = time.time() + 2
                    while time.time() < confirm_deadline:
                        if _re0_on_login_page(browser):
                            raise RuntimeError("RE0 登录后仍被跳回登录页，请检查账号密码或站点验证")
                        if _re0_visible_selector(browser, menu_sel):
                            return browser, "RE0 登录状态正常"
                        time.sleep(0.3)
                    current_path = str(browser.evaluate("location.pathname", await_promise=False) or "")
                    if current_path.rstrip("/") != "/login" and not _re0_on_login_page(browser):
                        return browser, "RE0 登录状态正常"
                    raise RuntimeError("RE0 登录后页面没有保持登录状态，请检查账号密码或站点验证")
                hint = str(browser.evaluate(
                    """(() => {
                        const nodes = [...document.querySelectorAll('[role=alert], [data-slot=toast], .error, [class*=error], [class*=Error]')];
                        return nodes.map(el => (el.innerText || '').trim()).filter(Boolean).join('；');
                    })()""",
                    await_promise=False,
                ) or "")
                if any(word in hint for word in ("错误", "失败", "不正确", "验证码", "不存在", "封禁")):
                    raise RuntimeError("RE0 登录失败：" + hint[:300])
                time.sleep(0.35)
            raise RuntimeError("RE0 登录后仍停留在登录页：" + (hint[:300] if hint else "请检查账号密码或站点验证"))
        return browser, "RE0 登录状态正常"
    except Exception as exc:  # noqa: BLE001
        if browser is not None:
            browser.close()
        return None, str(exc)


def _re0_resolve(value: Any, records: dict, seen: set | None = None, depth: int = 0) -> Any:
    if depth > 60:
        return None
    seen = seen or set()
    if isinstance(value, str) and re.fullmatch(r"\$[0-9a-fA-F]+", value):
        key = value[1:]
        if key in seen or key not in records:
            return None
        return _re0_resolve(records[key], records, seen | {key}, depth + 1)
    if isinstance(value, dict):
        return {key: _re0_resolve(child, records, seen, depth + 1) for key, child in value.items()}
    if isinstance(value, list):
        return [_re0_resolve(child, records, seen, depth + 1) for child in value]
    return value


def _re0_parse_resources(raw: str) -> list[dict]:
    records: dict = {}
    for line in str(raw or "").splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        if not re.fullmatch(r"[0-9a-fA-F]+", key):
            continue
        try:
            records[key] = json.loads(value)
        except Exception:  # noqa: BLE001
            continue
    groups = []
    for key in sorted(records):
        stack = [records[key]]
        while stack:
            node = stack.pop()
            if isinstance(node, list):
                stack.extend(node)
            elif isinstance(node, dict):
                if "groupData" in node:
                    group = _re0_resolve(node.get("groupData"), records)
                    if isinstance(group, dict):
                        groups.append(group)
                stack.extend(node.values())
    rows: list[dict] = []
    seen_slugs: set[str] = set()
    for group in groups:
        values = _re0_resolve(group.get("115"), records)
        if not isinstance(values, list):
            continue
        for item in values:
            if not isinstance(item, dict):
                continue
            pan = str(item.get("website") or "115").lower()
            if pan not in {"115", "ed2k"}:
                continue
            slug = str(item.get("slug") or "")
            if not re.fullmatch(r"[A-Za-z0-9_-]+", slug):
                match = re.search(r"/resource/115/([A-Za-z0-9_-]+)/?$", str(item.get("href") or ""))
                slug = match.group(1) if match else ""
            if not slug or slug in seen_slugs:
                continue
            seen_slugs.add(slug)
            title = str(item.get("remark") or item.get("title") or "未命名").strip()
            resolution = item.get("video_resolution") or item.get("resolution") or []
            if isinstance(resolution, str):
                resolution = [resolution]
            source = item.get("source") or []
            if isinstance(source, str):
                source = [source]
            title += (" " + " ".join(str(x) for x in resolution if x)) + (" " + " ".join(str(x) for x in source if x))
            rows.append({
                "slug": slug,
                "title": title.strip(),
                "pan_type": pan,
                "size": str(item.get("share_size") or item.get("size") or ""),
                "points": item.get("unlock_points"),
                "owned": any(bool(item.get(key)) for key in ("is_unlocked", "unlocked", "is_owned", "already_owned")),
                "created_at": str(item.get("submitted_at") or item.get("created_at") or item.get("posted_at") or ""),
                "url": str(item.get("url") or item.get("full_url") or ""),
                "code": str(item.get("access_code") or ""),
            })
    return rows


def re0_browser_operation(
    base_url: str,
    username: str,
    password: str,
    media_type: str,
    tmdb_id: str,
    browser_config: dict,
    storage_state: dict | None = None,
) -> dict:
    base = str(base_url or "https://re0.me").rstrip("/")
    browser = None
    try:
        browser, message = _re0_login(base, username, password, browser_config, storage_state)
        if browser is None:
            return {"ok": False, "message": message}
        if not media_type or not tmdb_id:
            return {"ok": True, "message": message, "storage_state": browser.storage_snapshot(base)}
        browser.goto(base + f"/tmdb/{urllib.parse.quote(str(media_type))}/{urllib.parse.quote(str(tmdb_id))}", wait_seconds=1.0)
        raw = ""
        deadline = time.time() + 20
        while time.time() < deadline:
            try:
                raw = str(browser.evaluate(
                    """(() => [...document.scripts].flatMap(script => {
                        const text = (script.textContent || '').trim(), prefix = 'self.__next_f.push(';
                        if (!text.startsWith(prefix)) return [];
                        try { const value = JSON.parse(text.slice(prefix.length, text.lastIndexOf(')'))); return value[0] === 1 && typeof value[1] === 'string' ? [value[1]] : []; }
                        catch { return []; }
                    }).join(''))()""",
                    await_promise=False,
                ) or "")
            except Exception:  # noqa: BLE001
                raw = ""
            rows = _re0_parse_resources(raw)
            if rows:
                items = []
                for row in rows:
                    url = row.get("url") or (base + "/resource/115/" + row["slug"])
                    if url and not url.startswith("http"):
                        url = base + "/resource/115/" + row["slug"]
                    title = row["title"]
                    points = row.get("points")
                    if not row.get("owned") and points is not None:
                        title += f" · 待解锁（{points} 积分）"
                    items.append({
                        "title": title,
                        "url": url,
                        "type": "115" if row.get("pan_type") == "115" else "ed2k",
                        "source": "RE0",
                        "password": row.get("code") or "",
                        "size": row.get("size") or "",
                        "date": row.get("created_at") or "",
                        "needs_unlock": not bool(row.get("owned") or row.get("url")),
                        "unlock_points": points if points is not None else None,
                        "unlock_id": "",
                        "unlock_key": row["slug"],
                    })
                return {"ok": True, "items": items, "storage_state": browser.storage_snapshot(base)}
            path = str(browser.evaluate("location.pathname", await_promise=False) or "")
            if path.rstrip("/") == "/login":
                return {"ok": False, "message": "RE0 登录状态已失效，请重新测试连接"}
            time.sleep(0.35)
        return {"ok": True, "items": [], "message": "RE0 页面没有解析出 115 或 ED2K 资源", "storage_state": browser.storage_snapshot(base)}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "message": f"RE0 浏览器操作失败：{exc}", "items": []}
    finally:
        if browser is not None:
            browser.close()


def dian_browser_checkin(
    email: str,
    password: str,
    browser_config: dict,
    storage_state: dict | None = None,
    base_url: str = DIAN_BASE,
) -> dict:
    """Dianying daily normal check-in through the signed browser API."""
    base = str(base_url or DIAN_BASE).rstrip("/")
    browser = None
    try:
        browser = _browser(base, browser_config, storage_state)
        for _ in range(20):
            try:
                title = str(browser.evaluate("document.title", await_promise=False) or "")
            except Exception:  # noqa: BLE001
                title = ""
            if title and not any(marker in title.lower() for marker in ("just a moment", "attention required", "cloudflare")):
                break
            time.sleep(0.8)
        browser.evaluate("(" + DIAN_SIGN_JS + ")()")
        _dian_ensure_login(browser, email, password)
        status, payload = _dian_call(browser, "POST", "/signin", {"mode": "normal"})
        points = ""
        status_me, me_payload = _dian_call(browser, "GET", "/me")
        if status_me == 200 and isinstance(me_payload.get("user"), dict):
            if me_payload["user"].get("points") is not None:
                points = f"，当前积分 {me_payload['user'].get('points')}"
        code = str(payload.get("code") or "ok")
        message = str(payload.get("msg") or payload.get("message") or "")
        if status not in {200, 201} or code not in {"ok", "200", "0"}:
            low = (code + " " + message).lower()
            if any(marker in low for marker in ("already", "已签", "已经签", "conflict")):
                return {"ok": True, "message": "今日已签到" + points, "storage_state": browser.storage_snapshot(base)}
            raise RuntimeError(message or code or f"HTTP {status}")
        award = payload.get("award")
        if isinstance(award, (int, float)):
            award = int(award)
            if award > 0:
                message = f"签到成功，获得 {award} 积分"
            elif award < 0:
                message = f"签到完成，扣了 {-award} 积分"
            else:
                message = "签到完成，本次空签"
        else:
            message = message or "签到成功"
        return {"ok": True, "message": message + points, "storage_state": browser.storage_snapshot(base)}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "message": f"癫影签到失败：{exc}"}
    finally:
        if browser is not None:
            browser.close()


def _parse_re0_checkin_toast(text: str, status: str) -> tuple[bool, str, bool]:
    clean = " ".join(line.strip() for line in str(text or "").splitlines() if line.strip())
    if not clean:
        return False, "", False
    low = clean.lower()
    if any(word in low for word in ("已经签到", "已签到", "签到过", "明天再来", "already checked in", "already checked-in", "already signed in")):
        return True, "今日已签到", True
    if status == "error" or any(word in low for word in ("失败", "错误", "异常", "请先登录", "未登录", "error", "failed")):
        return False, clean, True
    if status == "success" or any(word in low for word in ("签到成功", "check-in successful", "check in successful")):
        return True, clean, True
    return False, "", False


def _re0_current_points(browser: CDPBrowser, base: str) -> int | None:
    """Read the logged-in user's available points from the account page."""
    try:
        browser.goto(base + "/manager/account", wait_seconds=1.0)
        deadline = time.time() + 6
        while time.time() < deadline:
            value = browser.evaluate(
                """(() => {
                    const leaf = [...document.querySelectorAll('*')].find(el => el.children.length === 0 && /^(可用积分|Available points?)$/i.test((el.textContent || '').trim()));
                    if (!leaf) return null;
                    let node = leaf;
                    for (let i = 0; i < 6 && node; i++, node = node.parentElement) {
                        const text = (node.innerText || '').trim();
                        const match = text.match(/([0-9][0-9,]*)/);
                        if (match) return Number(match[1].replace(/,/g, ''));
                    }
                    return null;
                })()""",
                await_promise=False,
            )
            if value is not None:
                return int(value)
            time.sleep(0.4)
    except Exception:  # noqa: BLE001
        return None
    return None


def re0_browser_checkin(
    base_url: str,
    username: str,
    password: str,
    browser_config: dict,
    storage_state: dict | None = None,
    mode: str = "normal",
) -> dict:
    """RE0 daily normal check-in using the real site's user-menu button and toast."""
    base = str(base_url or "https://re0.me").rstrip("/")
    mode = "gamble" if mode == "gamble" else "normal"
    browser = None
    try:
        browser, message = _re0_login(base, username, password, browser_config, storage_state)
        if browser is None:
            return {"ok": False, "message": message}
        time.sleep(0.7)
        if _re0_on_login_page(browser):
            return {
                "ok": False,
                "message": "RE0 登录状态未生效，页面仍停留在登录页；请检查账号密码或站点人机验证",
            }
        browser.evaluate(
            """(() => {
                const visible = (el) => el && el.getClientRects().length && getComputedStyle(el).visibility !== 'hidden';
                const close = [...document.querySelectorAll('button')].find(el => visible(el) && /^(我知道了(\\s*[（(].*?[)）])?|保存并启用推荐|Got it)$/.test((el.innerText || '').trim()));
                if (close) close.click();
                window.__s115Toasts = [];
                const seen = new Map(), selector = '[data-slot="toast"], [role="alert"], [role="alertdialog"], .toast';
                const boxes = () => [...new Set([...document.querySelectorAll(selector)].map(el => el.closest('[data-slot="toast"]') || el))];
                const collect = () => {
                    for (const el of boxes()) {
                        const text = (el.innerText || '').trim();
                        if (!text || !el.getClientRects().length) continue;
                        const status = el.classList.contains('toast--success') ? 'success' : el.classList.contains('toast--danger') ? 'error' : '';
                        seen.set(el, {text, status});
                    }
                    window.__s115Toasts = [...seen.values()];
                };
                window.__s115Obs = new MutationObserver(collect);
                window.__s115Obs.observe(document.body, {childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['class']});
            })()""",
            await_promise=False,
        )
        def real_click(rect: Any) -> bool:
            if not isinstance(rect, dict):
                return False
            try:
                x, y = float(rect.get("x") or 0), float(rect.get("y") or 0)
            except (TypeError, ValueError):
                return False
            if x <= 0 or y <= 0:
                return False
            browser.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x + 4, "y": y + 3})
            time.sleep(0.09)
            browser.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y})
            time.sleep(0.12)
            browser.send("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y, "button": "left", "buttons": 1, "clickCount": 1})
            time.sleep(0.08)
            browser.send("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x, "y": y, "button": "left", "buttons": 0, "clickCount": 1})
            return True

        def checkin_rect() -> Any:
            return browser.evaluate(
                """((mode) => {
                    const visible = (el) => el && el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden' && getComputedStyle(el).display !== 'none';
                    const clean = (el) => ((el.innerText || el.textContent || '').trim().replace(/\\s+/g, ' '));
                    const byIcon = mode === 'normal' ? [...document.querySelectorAll('button:has(path[d^="M11.5 21h-5.5"])')].find(visible) : null;
                    const pattern = mode === 'gamble' ? /^(赌狗签到|赌狗|Gambler check-?in|Gamble)/i : /^(每日签到|Daily check-?in)/i;
                    const byText = [...document.querySelectorAll('button, [role="menuitem"], [role="button"], a')].find(el => visible(el) && pattern.test(clean(el)));
                    const el = byIcon || byText;
                    if (!el) return null;
                    try { el.scrollIntoView({block: 'center', inline: 'center'}); } catch (e) {}
                    const r = el.getBoundingClientRect();
                    return {x: r.left + r.width / 2, y: r.top + r.height / 2, text: clean(el), x1: r.left, y1: r.top, x2: r.right, y2: r.bottom};
                })("""
                + json.dumps(mode)
                + ")",
                await_promise=False,
            )

        def menu_rect() -> Any:
            return browser.evaluate(
                """(() => {
                    const visible = (el) => el && el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden' && getComputedStyle(el).display !== 'none';
                    const desired = ['打开用户菜单', 'Open user menu', '用户菜单', 'User menu'];
                    const candidates = [...document.querySelectorAll('button, [role="button"]')].filter(visible);
                    const menu = candidates.find(el => {
                        const label = (el.getAttribute('aria-label') || el.getAttribute('title') || '').trim();
                        if (desired.some(x => label.toLowerCase() === x.toLowerCase())) return true;
                        return /用户菜单|user menu|打开菜单|open menu|account menu/i.test(label);
                    });
                    if (!menu) return null;
                    const r = menu.getBoundingClientRect();
                    return {x: r.left + r.width / 2, y: r.top + r.height / 2, label: menu.getAttribute('aria-label') || ''};
                })()""",
                await_promise=False,
            )

        def close_dialogs() -> None:
            browser.evaluate(
                """(() => {
                    const visible = (el) => el && el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden';
                    const buttons = [...document.querySelectorAll('button')].filter(visible);
                    const close = buttons.find(el => !el.disabled && (
                        /^(我知道了(\\s*[（(].*?[)）])?|保存并启用推荐|Got it|Save and enable recommendations)$/i.test((el.innerText || '').trim())
                    ));
                    if (close) close.click();
                })()""",
                await_promise=False,
            )

        clicked = False
        menu_opened = False
        last_menu_click = 0.0
        last_checkin_click = 0.0
        deadline = time.time() + 30
        while time.time() < deadline:
            if _re0_on_login_page(browser):
                return {"ok": False, "message": "RE0 登录状态已失效，请重新测试连接"}
            try:
                toasts = browser.evaluate("window.__s115Toasts || []", await_promise=False) or []
            except Exception:  # noqa: BLE001
                toasts = []
            for toast in reversed(toasts):
                if not isinstance(toast, dict):
                    continue
                ok, text, done = _parse_re0_checkin_toast(str(toast.get("text") or ""), str(toast.get("status") or ""))
                if done:
                    if ok and "当前积分" not in text:
                        points = _re0_current_points(browser, base)
                        if points is not None:
                            text = f"{text}，当前积分 {points}"
                    return {
                        "ok": bool(ok),
                        "message": text,
                        "storage_state": browser.storage_snapshot(base),
                    }
            if _re0_dialog_open(browser):
                close_dialogs()
                time.sleep(0.35)
                continue
            close_dialogs()
            target_rect = checkin_rect()
            if target_rect is None:
                if not clicked or time.time() - last_checkin_click >= 5.0:
                    if not _re0_menu_open(browser):
                        menu = menu_rect()
                        if menu is not None and time.time() - last_menu_click >= 1.0:
                            if real_click(menu):
                                menu_opened = True
                                last_menu_click = time.time()
                time.sleep(0.35)
                continue
            if time.time() - last_checkin_click >= 2.0:
                if real_click(target_rect):
                    clicked = True
                    last_checkin_click = time.time()
            time.sleep(0.35)
        if not clicked:
            try:
                title = str(browser.evaluate("document.title", await_promise=False) or "")
                labels = browser.evaluate(
                    """(() => [...document.querySelectorAll('button, [role="menuitem"]')].filter(el => el.getClientRects().length).map(el => ((el.innerText || el.getAttribute('aria-label') || '').trim().replace(/\\s+/g, ' ')).slice(0, 24)).filter(Boolean).slice(0, 18))()""",
                    await_promise=False,
                )
            except Exception:  # noqa: BLE001
                title, labels = "", []
            detail = f"；页面：{title}" if title else ""
            if labels:
                detail += "；可见按钮：" + " / ".join(str(item) for item in labels)
            return {
                "ok": False,
                "message": f"RE0 签到现在：没有找到可点击的「{'赌狗签到' if mode == 'gamble' else '每日签到'}」按钮（用户菜单"
                + ("已打开" if menu_opened else "未找到")
                + "）"
                + detail,
            }
        return {"ok": False, "message": "RE0 签到：等待结果超时，站点可能改版或网络较慢"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "message": f"RE0 签到失败：{exc}"}
    finally:
        if browser is not None:
            browser.close()


def _unlock_result_url(value: object) -> str:
    """Return the first usable 115/magnet/ED2K link from a page value."""
    if isinstance(value, (list, tuple)):
        for item in value:
            found = _unlock_result_url(item)
            if found:
                return found
        return ""
    if not isinstance(value, str):
        return ""
    url = value.strip()
    if not url:
        return ""
    low = url.lower()
    if low.startswith("magnet:?xt=urn:btih:") or low.startswith("ed2k:"):
        return url
    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError:
        return ""
    host = (parsed.hostname or "").lower()
    if (
        parsed.scheme in {"http", "https"}
        and host
        and any(host == item or host.endswith("." + item) for item in ("115.com", "115cdn.com", "115vod.com", "anxia.com"))
        and parsed.path.startswith("/s/")
    ):
        return url
    return ""


def _unlock_links_from_page(browser: CDPBrowser) -> list[str]:
    try:
        values = browser.evaluate(
            r"""(() => {
              const matches = [];
              for (const a of document.querySelectorAll('a[href]')) matches.push(a.href);
              const text = document.body ? document.body.innerText : '';
              matches.push(...(text.match(/(?:magnet:\?xt=urn:btih:[^\s"'<>]+|ed2k:\/\/[^\s"'<>]+|https?:\/\/[^\s"'<>]*(?:115\.com|115cdn\.com|115vod\.com|anxia\.com)\/s\/[^\s"'<>]+)/gi) || []));
              return matches;
            })()""",
            await_promise=False,
        )
    except Exception:  # noqa: BLE001 - page may be navigating
        return []
    if not isinstance(values, list):
        return []
    found: list[str] = []
    for value in values:
        url = _unlock_result_url(value)
        if url and url not in found:
            found.append(url)
    return found


def _unlock_success(browser: CDPBrowser, base: str, url: str, label: str) -> dict:
    try:
        storage = browser.storage_snapshot(base)
    except Exception:  # noqa: BLE001
        storage = {}
    return {"ok": True, "url": url, "message": f"{label}解锁成功", "storage_state": storage}


def re0_browser_unlock(
    base_url: str,
    username: str,
    password: str,
    resource_url: str,
    browser_config: dict,
    storage_state: dict | None = None,
) -> dict:
    """Unlock a RE0 resource page through the site's own confirm button."""
    base = str(base_url or "https://re0.me").rstrip("/")
    raw_url = str(resource_url or "").strip()
    try:
        parsed = urllib.parse.urlsplit(raw_url)
        base_parsed = urllib.parse.urlsplit(base)
        slug = parsed.path[len("/resource/115/"):].strip("/")
    except ValueError:
        return {"ok": False, "message": "RE0 解锁链接格式有误"}
    if (
        parsed.scheme not in {"http", "https"}
        or parsed.netloc.lower() != base_parsed.netloc.lower()
        or not parsed.path.startswith("/resource/115/")
        or not re.fullmatch(r"[A-Za-z0-9_-]+", slug or "")
    ):
        return {"ok": False, "message": "RE0 解锁链接格式有误，只能打开 RE0 本站的 115 资源页"}
    browser = None
    try:
        browser, message = _re0_login(base, username, password, browser_config, storage_state)
        if browser is None:
            return {"ok": False, "message": message}
        browser.goto(base + parsed.path, wait_seconds=1.0)
        click_script = r"""(() => {
          const buttons = [...document.querySelectorAll('button, [role="button"]')];
          const target = buttons.find((el) => {
            const text = (el.textContent || '').replace(/\s+/g, ' ').trim();
            return text.includes('确认解锁') && !el.disabled;
          });
          if (!target) return false;
          target.click();
          return true;
        })()"""
        click_deadline = time.time() + 15
        clicked = False
        while time.time() < click_deadline:
            try:
                clicked = bool(browser.evaluate(click_script, await_promise=False))
            except Exception:  # noqa: BLE001 - page may still be loading
                clicked = False
            if clicked:
                break
            try:
                href = browser.evaluate("location.href", await_promise=False)
            except Exception:  # noqa: BLE001
                href = ""
            link = _unlock_result_url(href)
            if link:
                return _unlock_success(browser, base, link, "RE0 ")
            links = _unlock_links_from_page(browser)
            if links:
                return _unlock_success(browser, base, links[0], "RE0 ")
            time.sleep(0.5)
        if not clicked:
            try:
                href = browser.evaluate("location.href", await_promise=False)
            except Exception:  # noqa: BLE001
                href = ""
            link = _unlock_result_url(href)
            if link:
                return _unlock_success(browser, base, link, "RE0 ")
            return {
                "ok": False,
                "message": "RE0 解锁失败：没有找到「确认解锁」按钮（可能已解锁、积分不足或页面改版）",
                "storage_state": browser.storage_snapshot(base),
            }
        result_deadline = time.time() + 30
        while time.time() < result_deadline:
            try:
                href = browser.evaluate("location.href", await_promise=False)
            except Exception:  # noqa: BLE001
                href = ""
            link = _unlock_result_url(href)
            if link:
                return _unlock_success(browser, base, link, "RE0 ")
            links = _unlock_links_from_page(browser)
            if links:
                return _unlock_success(browser, base, links[0], "RE0 ")
            time.sleep(0.5)
        try:
            text = str(browser.evaluate("document.body.innerText", await_promise=False) or "")
        except Exception:  # noqa: BLE001
            text = ""
        hint = "（积分不足）" if "积分不足" in text else ("（需要人机验证）" if "验证" in text else "")
        return {
            "ok": False,
            "message": f"RE0 解锁未完成{hint}",
            "storage_state": browser.storage_snapshot(base),
        }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "message": f"RE0 解锁失败：{exc}"}
    finally:
        if browser is not None:
            browser.close()


def _dian_share_url(share: dict) -> str:
    url = str(share.get("url_115") or share.get("url") or "").strip()
    code = str(share.get("receive_code") or "").strip()
    if not url and share.get("share_code"):
        url = "https://115cdn.com/s/" + str(share.get("share_code"))
        if code:
            url += "?password=" + urllib.parse.quote(code)
    return url


def _dian_find_share(payload: dict, share_id: int) -> dict | None:
    shares = payload.get("shares") if isinstance(payload, dict) else []
    for share in shares if isinstance(shares, list) else []:
        if not isinstance(share, dict):
            continue
        try:
            if int(share.get("id") or 0) == share_id:
                return share
        except (TypeError, ValueError):
            continue
    return None


def dian_browser_unlock(
    base_url: str,
    email: str,
    password: str,
    resource_key: str,
    share_id: int | str,
    browser_config: dict,
    storage_state: dict | None = None,
) -> dict:
    """Unlock a Dian share by clicking its own 获取 button, then read the unlocked URL."""
    base = str(base_url or "https://m.dian115.com").rstrip("/")
    key = str(resource_key or "").strip()
    try:
        numeric_share_id = int(share_id)
    except (TypeError, ValueError):
        numeric_share_id = 0
    if not re.fullmatch(r"[A-Za-z0-9_-]+", key or "") or numeric_share_id <= 0:
        return {"ok": False, "message": "癫影解锁参数有误"}
    browser = None
    try:
        browser = _browser(base, browser_config, storage_state)
        for _ in range(25):
            try:
                title = str(browser.evaluate("document.title", await_promise=False) or "")
            except Exception:  # noqa: BLE001
                title = ""
            if title and not any(marker in title.lower() for marker in ("just a moment", "attention required", "cloudflare")):
                break
            time.sleep(1.0)
        browser.evaluate("(" + DIAN_SIGN_JS + ")()")
        _dian_ensure_login(browser, email, password)
        detail_path = "/resource-detail?key=" + urllib.parse.quote(key)
        status, payload = _dian_call(browser, "GET", detail_path)
        if status != 200 or str(payload.get("code") or "ok") != "ok":
            raise RuntimeError(f"读取癫影资源失败：{_dian_error(status, payload)}")
        share = _dian_find_share(payload, numeric_share_id)
        if share is None:
            return {"ok": False, "message": "癫影解锁失败：没有找到目标分享"}
        url = _dian_share_url(share)
        if url:
            return _unlock_success(browser, base, url, "癫影")
        resource = payload.get("resource") if isinstance(payload.get("resource"), dict) else {}
        title = _dian_title(share, str(resource.get("title") or ""))
        browser.goto(base + "/r/" + urllib.parse.quote(key), wait_seconds=1.5)
        try:
            browser.evaluate("(" + DIAN_SIGN_JS + ")()")
        except Exception:  # noqa: BLE001
            pass
        click_script = (
            r"""(() => {
              const normalize = (value) => String(value || '').replace(/\s+/g, ' ').trim();
              const title = normalize(__TITLE__);
              const prefix = title.slice(0, Math.min(24, title.length));
              const buttons = [...document.querySelectorAll('button.share-main-action')].filter((el) => {
                const text = normalize(el.textContent);
                return !el.disabled && (text === '获取' || text === '查看');
              });
              let target = buttons.find((button) => {
                const card = button.closest('li') || button.parentElement;
                return card && normalize(card.innerText).includes(prefix);
              });
              if (!target && buttons.length === 1) target = buttons[0];
              if (!target) return false;
              target.click();
              return true;
            })()"""
        ).replace("__TITLE__", json.dumps(title, ensure_ascii=False))
        click_deadline = time.time() + 20
        clicked = False
        while time.time() < click_deadline:
            try:
                clicked = bool(browser.evaluate(click_script, await_promise=False))
            except Exception:  # noqa: BLE001
                clicked = False
            if clicked:
                break
            time.sleep(0.5)
        if not clicked:
            return {
                "ok": False,
                "message": "癫影解锁失败：没有找到目标分享的「获取」按钮（可能已解锁、权限不足或页面改版）",
                "storage_state": browser.storage_snapshot(base),
            }
        result_deadline = time.time() + 40
        while time.time() < result_deadline:
            time.sleep(1.0)
            status, payload = _dian_call(browser, "GET", detail_path)
            if status == 200 and str(payload.get("code") or "ok") == "ok":
                share = _dian_find_share(payload, numeric_share_id)
                url = _dian_share_url(share) if share else ""
                if url:
                    return _unlock_success(browser, base, url, "癫影")
            try:
                text = str(browser.evaluate("document.body.innerText", await_promise=False) or "")
            except Exception:  # noqa: BLE001
                text = ""
            if "积分不足" in text:
                return {"ok": False, "message": "癫影解锁失败：积分不足"}
        try:
            text = str(browser.evaluate("document.body.innerText", await_promise=False) or "")
        except Exception:  # noqa: BLE001
            text = ""
        hint = "（需要人机验证）" if "验证" in text or "turnstile" in text.lower() else ""
        return {
            "ok": False,
            "message": f"癫影解锁未完成{hint}",
            "storage_state": browser.storage_snapshot(base),
        }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "message": f"癫影解锁失败：{exc}"}
    finally:
        if browser is not None:
            browser.close()
