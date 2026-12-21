from __future__ import annotations

import base64
import binascii
import functools
import hmac
import http.cookiejar
import io
import json
import logging
import os
import posixpath
import queue
import re
import secrets
import shutil
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
import urllib.error
import urllib.parse
import urllib.request
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import cloud, emby, emby_delete, notifications, organizer, p115_auth, p115_store, p115_sync, scraper, transfer, subscription_rules
from .cloud import (
    SourceError,
    browse_p115_directories as browse_p115_directories_in_cloud,
    list_p115_entries,
    list_p115_entries_webapi,
    list_source_entries,
    normalize_source_path,
    validate_source_settings,
)
from .config import Config
from .browser_runtime import BrowserRuntime
from .browser_login import (
    fetch_guanying_browser_cookies,
    guanying_browser_login_start,
    guanying_browser_search,
    guanying_browser_verify_captcha,
    verify_browser_login,
)
from .cron import (
    CronError,
    cron_matches,
    cron_next_runs,
    normalize_cron_expression,
)
from .db import connect, init_db, parse_utc, utc_in, utc_now
from .subscription_sources import (
    _guanying_captcha_check,
    _guanying_captcha_fetch,
    _guanying_captcha_info,
    _guanying_login,
    _guanying_opener,
    _resource_type,
    parse_guanying_detail_items,
    parse_guanying_search_results,
    search_pansou,
    search_source,
    search_sukebei_nyaa,
    search_javbus_adult,
    search_javdb_adult,
    USER_AGENT as GUANYING_USER_AGENT,
)
from .source_browser_ops import (
    dian_browser_operation,
    dian_browser_checkin,
    dian_browser_unlock,
    guanying_browser_lookup,
    mukaku_browser_get_captcha,
    mukaku_browser_login,
    mukaku_browser_lookup,
    re0_browser_operation,
    re0_browser_checkin,
    re0_browser_unlock,
)
from .generator import (
    DEFAULT_DATA_EXTENSIONS,
    DEFAULT_EXTENSIONS,
    DEFAULT_IMAGE_EXTENSIONS,
    GenerationError,
    generate_library,
    normalize_extensions,
    normalize_http_url,
    normalize_optional_extensions,
    normalize_patterns,
    normalize_query,
    parse_extensions,
    resolve_under,
    summarize_result,
)
from .security import (
    DUMMY_PASSWORD_HASH,
    SESSION_TTL_SECONDS,
    hash_password,
    new_token,
    token_hash,
    validate_password,
    validate_username,
    verify_password,
)

logger = logging.getLogger("strmbank")

MAX_LOGO_BYTES = 2 * 1024 * 1024
DEFAULT_TMDB_API_BASE = "https://api.themoviedb.org"
DEFAULT_TMDB_IMAGE_BASE = "https://image.tmdb.org"
DEFAULT_TMDB_LANGUAGE = "zh-CN"
DEFAULT_STRM_FORMAT = "pick_code_name"
DEFAULT_STRM_KEEP_EXT = "true"
DEFAULT_STRM_EXIST = "overwrite"
SUBSCRIPTION_NOTIFY_EVENTS = (
    "new_resources",
    "new_subscription",
    "manual_transfer",
    "long_not_found",
)


def _automation_int(
    value: object, default: int, low: int, high: int, label: str, strict: bool
) -> int:
    if isinstance(value, bool):
        value = None
    elif isinstance(value, float):
        value = int(value) if value.is_integer() else None
    elif isinstance(value, str) and re.fullmatch(r"-?\d+", value.strip()):
        value = int(value.strip())
    elif not isinstance(value, int):
        value = None
    if value is None or not low <= value <= high:
        if strict:
            raise ServiceError(f"{label}格式有误", 400, "invalid_subscription_automation")
        return default
    return value


def _automation_float(
    value: object, default: float, low: float, high: float, label: str, strict: bool
) -> float:
    if isinstance(value, bool):
        value = None
    elif isinstance(value, str):
        try:
            value = float(value.strip())
        except ValueError:
            value = None
    elif not isinstance(value, (int, float)):
        value = None
    if value is None or not low <= value <= high:
        if strict:
            raise ServiceError(f"{label}格式有误", 400, "invalid_subscription_automation")
        return default
    return float(value)


def _automation_bool(value: object, default: bool, label: str, strict: bool) -> bool:
    if not isinstance(value, bool):
        if strict:
            raise ServiceError(f"{label}格式有误", 400, "invalid_subscription_automation")
        return default
    return value


def _automation_text(
    value: object, default: str, max_length: int, label: str, strict: bool
) -> str:
    if not isinstance(value, str):
        if strict:
            raise ServiceError(f"{label}格式有误", 400, "invalid_subscription_automation")
        return default
    value = value.strip()
    if len(value) > max_length:
        if strict:
            raise ServiceError(f"{label}过长", 400, "invalid_subscription_automation")
        return value[:max_length]
    return value


class ServiceError(Exception):
    def __init__(self, message: str, status: int = 400, code: str = "bad_request"):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code


def _meta(conn: sqlite3.Connection) -> dict[str, str]:
    return {row["key"]: row["value"] for row in conn.execute("SELECT key, value FROM meta")}


def _set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO meta (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def _service_error(exc: Exception) -> ServiceError:
    if isinstance(exc, ServiceError):
        return exc
    if isinstance(exc, (GenerationError, ValueError)):
        return ServiceError(str(exc))
    return ServiceError("操作未完成，请稍后重试", 500, "internal_error")


def _brief_error(exc: Exception) -> str:
    message = " ".join(str(exc).split())
    return message[:240] or exc.__class__.__name__


def _subscription_settings_locked(method):
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with self._subscription_settings_lock:
            return method(self, *args, **kwargs)

    return wrapper


def _empty_sync_state() -> dict:
    return {
        "id": 1,
        "last_event_id": 0,
        "last_event_time": 0,
        "full_last_at": None,
        "full_last_status": "never",
        "full_last_message": "",
        "full_ok_at": None,
        "incremental_last_at": None,
        "incremental_last_status": "never",
        "incremental_last_message": "",
        "cron_last_run_at": None,
        "updated_at": None,
    }


def _summarize_sync_result(result: dict, full: bool) -> str:
    if not result.get("events"):
        if result.get("scan_mode"):
            return "115 来源目录中未扫描到可同步文件"
        return "自上次同步检查点以来没有新的 115 生活日志事件"
    if result.get("scan_mode"):
        return (
            f"扫描当前目录 {result.get('events', 0)} 个文件，"
            f"新增 {result.get('created', 0)}，更新 {result.get('updated', 0)}，"
            f"跳过 {result.get('skipped', 0)}，删除 {result.get('deleted', 0)}，"
            f"失败 {result.get('failed', 0)}"
        )
    text = (
        f"处理 {result.get('events', 0)} 条事件，"
        f"新增 {result.get('created', 0)}，更新 {result.get('updated', 0)}，"
        f"跳过 {result.get('skipped', 0)}，删除 {result.get('deleted', 0)}，"
        f"失败 {result.get('failed', 0)}"
    )
    if result.get("conflicts"):
        text += f"，重名跳过 {result['conflicts']}"
    return text


class AppService:
    def __init__(self, config: Config):
        self.config = config
        for directory in (
            config.config_dir,
            config.media_root,
            config.logo_dir,
            config.db_dir,
            config.logs_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)
        self._migrate_legacy_database()
        init_db(config.db_path)
        self._migrate_legacy_logo()
        self._migrate_legacy_p115_account()
        self._migrate_legacy_media_paths()
        self._migrate_default_sync_output()
        self.run_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._login_lock = threading.Lock()
        self._login_guard: dict[str, dict] = {}
        self._p115_qr_lock = threading.Lock()
        self._p115_qr_sessions: dict[str, dict] = {}
        self._aliyun_qr_lock = threading.Lock()
        self._aliyun_token_lock = threading.Lock()
        self._aliyun_qr_sessions: dict[str, dict] = {}
        self._link_tasks_lock = threading.Lock()
        self._link_tasks: dict[str, dict] = {}
        self._link_task_poll_interval = 10.0
        self._link_task_timeout = 7200.0
        self._post_transfer_retry_interval = 3.0
        self._post_transfer_retry_count = 20
        self._p115_checkin_lock = threading.Lock()
        self._p115_checkin_last_attempt = 0.0
        self._subscription_captcha_lock = threading.Lock()
        self._subscription_captcha_sessions: dict[str, dict] = {}
        self._subscription_check_lock = threading.Lock()
        self._source_operation_locks = {
            name: threading.RLock() for name in self._subscription_provider_names()
        }
        self._source_health_lock = threading.Lock()
        self._source_health_state_lock = threading.Lock()
        self._subscription_settings_lock = threading.RLock()
        self._source_health_attempts: dict[str, float] = {}
        self.active_library_id: int | None = None
        self.active_run_id: int | None = None
        self.stop_event = threading.Event()
        self._scheduler_thread: threading.Thread | None = None
        self._notification_thread: threading.Thread | None = None
        self._callback_seen: dict[str, float] = {}
        self._callback_seen_lock = threading.Lock()
        self._emby_delete_queue: queue.Queue[dict] = queue.Queue()
        self._emby_delete_worker_lock = threading.Lock()
        self._emby_delete_thread: threading.Thread | None = None
        self.organizer_lock = threading.Lock()
        self.scraper_lock = threading.Lock()
        self._checkin_locks = {
            "re0": self._source_operation_locks["RE0"],
            "dian": self._source_operation_locks["颠影"],
        }
        self._checkin_last_attempt = {"re0": 0.0, "dian": 0.0}
        self._scraper_state_lock = threading.Lock()
        self._scraper_state: dict = {"running": False, "progress": {}}
        self._recover_interrupted()
        self.browser_runtime = BrowserRuntime(
            config.config_dir / "browser",
            on_ready=self._save_builtin_browser_path,
        )
        self._auto_initialize()

    # ------------------------------------------------------------------ database
    def _migrate_legacy_database(self) -> None:
        legacy = (self.config.config_dir / "strmbank.db").resolve()
        target = self.config.db_path.resolve()
        if legacy == target or target.exists() or not legacy.exists():
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        for suffix in ("", "-wal", "-shm"):
            source = Path(str(legacy) + suffix)
            destination = Path(str(target) + suffix)
            if source.exists() and not destination.exists():
                shutil.move(str(source), str(destination))
        logger.info("已将旧数据库从 %s 迁移到 %s", legacy, target)

    def _migrate_legacy_logo(self) -> None:
        legacy_dir = (self.config.config_dir / "logo").resolve()
        target_dir = self.config.logo_dir.resolve()
        if legacy_dir == target_dir:
            return
        try:
            with self.db() as conn:
                filename = str(_meta(conn).get("logo_file") or "").strip()
            if not re.fullmatch(
                r"[A-Za-z0-9][A-Za-z0-9._-]{0,90}\.(?:png|jpg|jpeg|webp|gif)",
                filename,
            ):
                return
            source = legacy_dir / filename
            target = target_dir / filename
            if source.is_file() and not target.exists():
                target_dir.mkdir(parents=True, exist_ok=True)
                shutil.move(str(source), str(target))
            if legacy_dir.is_dir() and not any(legacy_dir.iterdir()):
                legacy_dir.rmdir()
        except OSError:
            logger.warning("迁移旧 Logo 文件失败", exc_info=True)

    @contextmanager
    def db(self):
        conn = connect(self.config.db_path)
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ------------------------------------------------------------------ startup
    def _recover_interrupted(self) -> None:
        with self.db() as conn:
            running = conn.execute(
                "SELECT id FROM runs WHERE status = 'running'"
            ).fetchall()
            if not running:
                return
            now = utc_now()
            conn.execute(
                "UPDATE runs SET status = 'failed', finished_at = ?, "
                "message = '服务重启，任务已中断，请重新执行生成' WHERE status = 'running'",
                (now,),
            )
            conn.execute(
                "UPDATE libraries SET last_status = 'failed', "
                "last_message = '服务重启，任务已中断，请重新执行生成' "
                "WHERE last_status = 'running'"
            )
            logger.warning("已回收 %s 个中断的生成任务", len(running))

    def _auto_initialize(self) -> None:
        with self.db() as conn:
            has_user = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] > 0
        if has_user or not self.config.admin_password:
            return
        username_raw = self.config.admin_username or "admin"
        try:
            username = validate_username(username_raw)
            password = validate_password(self.config.admin_password)
        except (ValueError, GenerationError) as exc:
            logger.warning("首次管理员环境变量未生效：%s", exc)
            return
        gateway = ""
        if self.config.gateway_public_url:
            try:
                gateway = normalize_http_url(self.config.gateway_public_url, "播放网关地址")
            except GenerationError as exc:
                logger.warning("播放网关初始地址未生效：%s", exc)
        now = utc_now()
        try:
            with self.db() as conn:
                if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] > 0:
                    return
                conn.execute(
                    "INSERT INTO users (id, username, password_hash, created_at, updated_at) "
                    "VALUES (1, ?, ?, ?, ?)",
                    (username, hash_password(password), now, now),
                )
                _set_meta(conn, "site_name", "影栈")
                _set_meta(conn, "gateway_public_url", gateway)
                _set_meta(conn, "logo_file", "")
                _set_meta(conn, "created_at", now)
        except sqlite3.IntegrityError:
            return
        logger.info("已根据环境变量创建首次管理员：%s", username)

    def close(self) -> None:
        self.stop_event.set()
        if self._scheduler_thread and self._scheduler_thread.is_alive():
            self._scheduler_thread.join(timeout=3)
        if self._notification_thread and self._notification_thread.is_alive():
            self._notification_thread.join(timeout=2)

    # ------------------------------------------------------------------ public bootstrap
    def bootstrap(self) -> dict:
        with self.db() as conn:
            initialized = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] > 0
            meta = _meta(conn)
        gateway_default = meta.get("gateway_public_url") or self.config.gateway_public_url
        return {
            "initialized": initialized,
            "site_name": meta.get("site_name") or "影栈",
            "logo_url": self._logo_url(meta.get("logo_file", "")),
            "defaults": {
                "username": self.config.admin_username or "admin",
                "gateway_public_url": gateway_default,
                "site_name": "影栈",
            },
        }

    # ------------------------------------------------------------------ setup
    def setup(self, payload: dict) -> None:
        with self.db() as conn:
            if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] > 0:
                raise ServiceError("站点已完成初始化，请直接登录", 409, "already_initialized")
        try:
            username = validate_username(payload.get("username"))
            password = validate_password(payload.get("password"))
        except ValueError as exc:
            raise ServiceError(str(exc)) from exc
        site_name = self._validate_site_name(payload.get("site_name") or "影栈")
        gateway = self._clean_gateway(payload.get("gateway_public_url"))
        now = utc_now()
        try:
            with self.db() as conn:
                if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] > 0:
                    raise ServiceError("站点已完成初始化，请直接登录", 409, "already_initialized")
                conn.execute(
                    "INSERT INTO users (id, username, password_hash, created_at, updated_at) "
                    "VALUES (1, ?, ?, ?, ?)",
                    (username, hash_password(password), now, now),
                )
                _set_meta(conn, "site_name", site_name)
                _set_meta(conn, "gateway_public_url", gateway)
                _set_meta(conn, "logo_file", "")
                _set_meta(conn, "created_at", now)
        except sqlite3.IntegrityError as exc:
            raise ServiceError("站点已完成初始化，请直接登录", 409, "already_initialized") from exc
        logger.info("站点初始化完成，管理员：%s", username)

    # ------------------------------------------------------------------ auth
    def login(self, username: object, password: object, client_ip: str) -> dict:
        if not isinstance(username, str) or not isinstance(password, str):
            raise ServiceError("请输入用户名和密码")
        username = username.strip()[:64]
        guard_key = client_ip or "unknown"
        now_mono = time.monotonic()
        with self._login_lock:
            record = self._login_guard.get(guard_key)
            if record and record["locked_until"] > now_mono:
                remaining = max(1, int(record["locked_until"] - now_mono))
                raise ServiceError(
                    f"登录尝试过于频繁，请 {remaining} 秒后重试", 429, "rate_limited"
                )
            if record and record["locked_until"] and record["locked_until"] <= now_mono:
                self._login_guard.pop(guard_key, None)

        with self.db() as conn:
            user = conn.execute(
                "SELECT username, password_hash FROM users WHERE id = 1"
            ).fetchone()
        candidate = password if len(password) <= 128 else "oversized-password-input"
        if user:
            valid = user["username"] == username and verify_password(
                candidate, user["password_hash"]
            )
        else:
            verify_password(candidate, DUMMY_PASSWORD_HASH)
            valid = False
        if valid and user:
            with self._login_lock:
                self._login_guard.pop(guard_key, None)
            return {"username": user["username"]}

        with self._login_lock:
            record = self._login_guard.get(guard_key) or {
                "failures": 0,
                "locked_until": 0.0,
            }
            record["failures"] += 1
            if record["failures"] >= 8:
                record["failures"] = 0
                record["locked_until"] = time.monotonic() + 300
                self._login_guard[guard_key] = record
                raise ServiceError("登录尝试过于频繁，请 300 秒后重试", 429, "rate_limited")
            self._login_guard[guard_key] = record
        raise ServiceError("用户名或密码有误", 401, "invalid_credentials")

    def create_session(self) -> dict:
        token = new_token(32)
        csrf = new_token(24)
        now = utc_now()
        with self.db() as conn:
            conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
            conn.execute(
                "INSERT INTO sessions (token_hash, csrf_token, created_at, expires_at) "
                "VALUES (?, ?, ?, ?)",
                (token_hash(token), csrf, now, utc_in(SESSION_TTL_SECONDS)),
            )
        return {"token": token, "csrf": csrf}

    def get_session(self, token: str | None) -> dict | None:
        if not token:
            return None
        with self.db() as conn:
            row = conn.execute(
                "SELECT s.csrf_token, s.expires_at, u.username FROM sessions s "
                "JOIN users u ON u.id = 1 WHERE s.token_hash = ?",
                (token_hash(token),),
            ).fetchone()
            if not row:
                return None
            if row["expires_at"] <= utc_now():
                conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash(token),))
                return None
            return {"csrf": row["csrf_token"], "username": row["username"]}

    def logout(self, token: str | None) -> None:
        if not token:
            return
        with self.db() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash(token),))

    def change_password(self, current_password: object, new_password: object) -> None:
        if not isinstance(current_password, str) or not isinstance(new_password, str):
            raise ServiceError("请填写当前密码与新密码")
        with self.db() as conn:
            user = conn.execute(
                "SELECT password_hash FROM users WHERE id = 1"
            ).fetchone()
        if not user or not verify_password(current_password[:256], user["password_hash"]):
            raise ServiceError("当前密码有误", 400, "invalid_current_password")
        try:
            validated = validate_password(new_password)
        except ValueError as exc:
            raise ServiceError(str(exc)) from exc
        if verify_password(validated, user["password_hash"]):
            raise ServiceError("新密码请与当前密码区分")
        now = utc_now()
        with self.db() as conn:
            conn.execute(
                "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = 1",
                (hash_password(validated), now),
            )
            conn.execute("DELETE FROM sessions")

    def update_admin_credentials(
        self,
        current_password: object,
        new_username: object,
        new_password: object = "",
    ) -> str:
        if not isinstance(current_password, str):
            raise ServiceError("请填写当前密码")
        if not isinstance(new_username, str):
            raise ServiceError("管理员账号格式有误")
        if new_password is None:
            new_password = ""
        if not isinstance(new_password, str):
            raise ServiceError("新密码格式有误")
        with self.db() as conn:
            user = conn.execute(
                "SELECT username, password_hash FROM users WHERE id = 1"
            ).fetchone()
        if not user or not verify_password(current_password[:256], user["password_hash"]):
            raise ServiceError("当前密码有误", 400, "invalid_current_password")
        try:
            username = validate_username(new_username.strip() or user["username"])
        except ValueError as exc:
            raise ServiceError(str(exc)) from exc
        password_provided = bool(new_password)
        if password_provided:
            try:
                validated_password = validate_password(new_password)
            except ValueError as exc:
                raise ServiceError(str(exc)) from exc
            if verify_password(validated_password, user["password_hash"]):
                raise ServiceError("新密码请与当前密码区分")
        else:
            validated_password = ""
        if username == user["username"] and not password_provided:
            raise ServiceError("请填写新的管理员账号或密码")
        now = utc_now()
        with self.db() as conn:
            if password_provided:
                conn.execute(
                    "UPDATE users SET username = ?, password_hash = ?, updated_at = ? "
                    "WHERE id = 1",
                    (username, hash_password(validated_password), now),
                )
            else:
                conn.execute(
                    "UPDATE users SET username = ?, updated_at = ? WHERE id = 1",
                    (username, now),
                )
            conn.execute("DELETE FROM sessions")
        return username

    # ------------------------------------------------------------------ settings / logo
    @staticmethod
    def _validate_site_name(value: object) -> str:
        if not isinstance(value, str):
            raise ServiceError("请填写站点名称")
        text = value.strip()
        if not 1 <= len(text) <= 40:
            raise ServiceError("站点名称长度需为 1–40 个字符")
        return text

    @staticmethod
    def _clean_gateway(value: object) -> str:
        raw = str(value or "").strip()
        if not raw:
            return ""
        try:
            return normalize_http_url(raw, "播放网关地址")
        except GenerationError as exc:
            raise ServiceError(str(exc)) from exc

    @staticmethod
    def _clean_tmdb_key(value: object) -> str:
        raw = str(value or "").strip()
        if not raw:
            return ""
        if len(raw) > 512 or any(ch.isspace() for ch in raw):
            raise ServiceError("TMDB API Key 格式有误")
        return raw

    @staticmethod
    def _clean_project_proxy(value: object) -> str:
        raw = str(value or "").strip()
        if not raw:
            return ""
        try:
            return normalize_http_url(raw, "项目代理")
        except GenerationError as exc:
            raise ServiceError(str(exc)) from exc

    @staticmethod
    def _clean_tmdb_api_base(value: object) -> str:
        raw = str(value or "").strip()
        if not raw:
            return DEFAULT_TMDB_API_BASE
        try:
            normalized = normalize_http_url(raw, "TMDB API 域名")
        except GenerationError as exc:
            raise ServiceError(str(exc)) from exc
        if normalized.endswith("/3"):
            normalized = normalized[:-2].rstrip("/")
        return normalized

    @staticmethod
    def _safe_tmdb_api_base(value: object) -> str:
        try:
            return AppService._clean_tmdb_api_base(value)
        except ServiceError:
            return DEFAULT_TMDB_API_BASE

    @staticmethod
    def _clean_tmdb_image_url(value: object) -> str:
        raw = str(value or "").strip()
        if not raw:
            return DEFAULT_TMDB_IMAGE_BASE
        try:
            return normalize_http_url(raw, "TMDB 图片域名")
        except GenerationError as exc:
            raise ServiceError(str(exc)) from exc

    @staticmethod
    def _clean_tmdb_language(value: object) -> str:
        raw = str(value or "").strip()
        if not raw:
            return DEFAULT_TMDB_LANGUAGE
        if len(raw) > 20 or not re.fullmatch(
            r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*", raw
        ):
            raise ServiceError("TMDB 语言格式有误")
        return raw

    @staticmethod
    def _clean_metatube_server(value: object) -> str:
        raw = str(value or "").strip()
        if not raw:
            return ""
        try:
            normalized = normalize_http_url(raw, "MetaTube 服务地址")
        except GenerationError as exc:
            raise ServiceError(str(exc)) from exc
        if normalized.lower().endswith("/v1"):
            normalized = normalized[:-3].rstrip("/")
        return normalized

    @staticmethod
    def _clean_metatube_token(value: object) -> str:
        raw = str(value or "").strip()
        if len(raw) > 512 or "\n" in raw or "\r" in raw:
            raise ServiceError("MetaTube Token 格式有误")
        return raw

    @staticmethod
    def _clean_emby_url(value: object) -> str:
        raw = str(value or "").strip()
        if not raw:
            return ""
        try:
            return normalize_http_url(raw, "Emby 服务器地址")
        except GenerationError as exc:
            raise ServiceError(str(exc)) from exc

    @staticmethod
    def _clean_emby_key(value: object) -> str:
        raw = str(value or "").strip()
        if not raw:
            return ""
        if len(raw) > 512 or any(ch.isspace() for ch in raw):
            raise ServiceError("Emby API Key 格式有误")
        return raw

    @staticmethod
    def _clean_strm_format(value: object) -> str:
        raw = str(value or "").strip()
        if raw not in {"pick_code_name", "pick_code"}:
            raise ServiceError("STRM 直连格式有误")
        return raw

    @staticmethod
    def _clean_strm_keep_ext(value: object) -> str:
        if isinstance(value, bool):
            return "true" if value else "false"
        raw = str(value or "").strip().lower()
        if raw not in {"true", "false"}:
            raise ServiceError("保留文件后缀选项有误")
        return raw

    @staticmethod
    def _clean_strm_exist(value: object) -> str:
        raw = str(value or "").strip()
        if raw not in {"overwrite", "skip"}:
            raise ServiceError("本地已存在时选项有误")
        return raw

    @staticmethod
    def _logo_url(filename: str) -> str | None:
        return f"/logo/{filename}" if filename else None

    # ------------------------------------------------------------------ activity logs
    def add_log(
        self,
        message: object,
        level: str = "info",
        source: str = "system",
        detail: object = "",
        *,
        console: bool = True,
    ) -> None:
        text = str(message or "").strip()[:500]
        if not text:
            return
        level = level if level in {"info", "success", "warning", "error"} else "info"
        source = str(source or "system").strip()[:40] or "system"
        detail_text = str(detail or "").strip()[:1500]
        if console:
            level_no = {
                "success": logging.INFO,
                "info": logging.INFO,
                "warning": logging.WARNING,
                "error": logging.ERROR,
            }[level]
            logging.getLogger("strmbank.activity").log(
                level_no,
                "[%s] %s%s",
                source,
                text,
                f" | {detail_text}" if detail_text else "",
            )
        try:
            with self.db() as conn:
                conn.execute(
                    "INSERT INTO project_logs (created_at, level, source, message, detail) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (utc_now(), level, source, text, detail_text),
                )
                conn.execute(
                    "DELETE FROM project_logs WHERE id NOT IN "
                    "(SELECT id FROM project_logs ORDER BY id DESC LIMIT 1000)"
                )
        except Exception:  # noqa: BLE001
            logger.exception("写入项目日志失败")

    def get_logs(self, limit: int = 200) -> dict:
        try:
            limit = max(1, min(int(limit), 500))
        except (TypeError, ValueError):
            limit = 200
        with self.db() as conn:
            rows = conn.execute(
                "SELECT id, created_at, level, source, message, detail "
                "FROM project_logs ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            total = conn.execute("SELECT COUNT(*) FROM project_logs").fetchone()[0]
        return {"logs": [dict(row) for row in rows], "total": int(total)}

    def clear_logs(self) -> dict:
        with self.db() as conn:
            conn.execute("DELETE FROM project_logs")
        return {"ok": True}

    def get_settings(self, username: str | None = None) -> dict:
        with self.db() as conn:
            meta = _meta(conn)
            if username is None:
                row = conn.execute("SELECT username FROM users WHERE id = 1").fetchone()
                username = row["username"] if row else ""
        logo_file = meta.get("logo_file", "")
        return {
            "site_name": meta.get("site_name") or "影栈",
            "gateway_public_url": meta.get("gateway_public_url", ""),
            "tmdb_api_key": meta.get("tmdb_api_key", ""),
            "tmdb_base_url": self._safe_tmdb_api_base(
                meta.get("tmdb_base_url") or DEFAULT_TMDB_API_BASE
            ),
            "tmdb_image_url": meta.get("tmdb_image_url") or DEFAULT_TMDB_IMAGE_BASE,
            "tmdb_language": meta.get("tmdb_language") or DEFAULT_TMDB_LANGUAGE,
            "metatube_enabled": meta.get("metatube_enabled", "false") == "true",
            "metatube_server": meta.get("metatube_server", ""),
            "metatube_token": meta.get("metatube_token", ""),
            "project_proxy": meta.get("project_proxy", ""),
            "strm_format": meta.get("strm_format") or DEFAULT_STRM_FORMAT,
            "strm_keep_ext": meta.get("strm_keep_ext") or DEFAULT_STRM_KEEP_EXT,
            "strm_exist": meta.get("strm_exist") or DEFAULT_STRM_EXIST,
            "emby_url": meta.get("emby_url", ""),
            "emby_api_key": meta.get("emby_api_key", ""),
            "logo_file": logo_file,
            "logo_url": self._logo_url(logo_file),
            "admin_username": username,
            "web_port": self.config.web_port,
            "gateway_port": self.config.gateway_port,
            "version": self.config.version,
            "paths": {
                "config": str(self.config.config_dir),
                "media": str(self.config.media_root),
                "database": str(self.config.db_dir),
                "logs": str(self.config.logs_dir),
            },
        }

    def remember_gateway_url(
        self, gateway_url: str, legacy_gateway_url: str | None = None
    ) -> None:
        """Auto-detect the gateway origin from the admin request host."""
        if self.config.gateway_public_url or not gateway_url:
            return
        try:
            normalized = normalize_http_url(gateway_url, "播放网关地址")
        except GenerationError:
            return
        legacy = ""
        if legacy_gateway_url:
            try:
                legacy = normalize_http_url(
                    legacy_gateway_url, "播放网关地址"
                )
            except GenerationError:
                legacy = ""
        with self.db() as conn:
            meta = _meta(conn)
            current = meta.get("gateway_public_url", "")
            source = meta.get("gateway_public_url_source", "")
            if source == "manual":
                return
            if current and source != "auto":
                if legacy and current == legacy:
                    pass
                else:
                    _set_meta(conn, "gateway_public_url_source", "manual")
                    return
            if current != normalized or source != "auto":
                _set_meta(conn, "gateway_public_url", normalized)
                _set_meta(conn, "gateway_public_url_source", "auto")
                logger.info("播放网关地址自动识别为：%s", normalized)

    # ------------------------------------------------------------------ 115 account

    def _migrate_legacy_p115_account(self) -> None:
        with self.db() as conn:
            table = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'p115_account'"
            ).fetchone()
            if not table:
                return
            row = conn.execute("SELECT * FROM p115_account WHERE id = 1").fetchone()
            if row and not self._load_p115_record():
                profile: dict = {}
                try:
                    saved = json.loads(row["profile_json"] or "{}")
                    if isinstance(saved, dict):
                        profile.update(saved)
                except (TypeError, json.JSONDecodeError):
                    pass
                for key in ("user_id", "user_name", "avatar", "vip_name"):
                    if row[key]:
                        profile[key] = row[key]
                for key in (
                    "vip_level",
                    "vip_expire",
                    "total_size",
                    "used_size",
                    "remaining_size",
                ):
                    profile[key] = int(row[key] or 0)
                profile["vip_forever"] = bool(row["vip_forever"])
                profile["is_vip"] = bool(
                    profile["vip_level"] > 0 or profile["vip_forever"]
                )
                try:
                    p115_store.save_account(
                        self.config.config_dir,
                        {
                            "version": 1,
                            "cookies": str(row["cookies"]),
                            "app": row["app"] or p115_auth.DEFAULT_APP,
                            "profile": p115_auth.finalize_profile(profile),
                            "created_at": row["created_at"] or utc_now(),
                            "updated_at": row["updated_at"] or utc_now(),
                        },
                    )
                except OSError:
                    logger.exception("迁移旧 115 账号数据失败")
                    return
            conn.execute("DROP TABLE p115_account")

    def _migrate_legacy_media_paths(self) -> None:
        old_prefix = "/app/media"
        media_root = self.config.media_root.resolve()
        if str(media_root) == old_prefix:
            return
        with self.db() as conn:
            for table, column in (
                ("libraries", "output_dir"),
                ("media_sync_config", "output_dir"),
            ):
                rows = conn.execute(
                    f"SELECT id, {column} AS path FROM {table}"
                ).fetchall()
                for row in rows:
                    value = str(row["path"] or "")
                    if value != old_prefix and not value.startswith(old_prefix + "/"):
                        continue
                    relative = value[len(old_prefix):].lstrip("/")
                    mapped = media_root / relative if relative else media_root
                    conn.execute(
                        f"UPDATE {table} SET {column} = ? WHERE id = ?",
                        (str(mapped), row["id"]),
                    )

    def _migrate_default_sync_output(self) -> None:
        media_root = self.config.media_root.resolve()
        old_default = str(media_root / "Sync")
        with self.db() as conn:
            config = conn.execute(
                "SELECT output_dir FROM media_sync_config WHERE id = 1"
            ).fetchone()
            if not config or str(config["output_dir"] or "") != old_default:
                return
            entries = conn.execute(
                "SELECT COUNT(*) FROM media_sync_entries"
            ).fetchone()[0]
            if entries:
                return
            conn.execute(
                "UPDATE media_sync_config SET output_dir = ?, updated_at = ? "
                "WHERE id = 1",
                (str(media_root), utc_now()),
            )

    def _load_p115_record(self) -> dict | None:
        return p115_store.load_account(self.config.config_dir)

    def _p115_account_exists(self) -> bool:
        record = self._load_p115_record()
        return bool(record and record.get("cookies"))

    def p115_cookies(self) -> str:
        record = self._load_p115_record()
        return str(record.get("cookies") or "") if record else ""

    def p115_account_state(self) -> dict:
        with self.db() as conn:
            default_key = _meta(conn).get("p115_login_app") or p115_auth.DEFAULT_APP
        devices = p115_auth.available_devices()
        device_keys = {device["key"] for device in devices}
        default_app = default_key if default_key in device_keys else p115_auth.DEFAULT_APP
        record = self._load_p115_record()
        if not record:
            return {"logged_in": False, "devices": devices, "default_app": default_app}
        profile = p115_auth.finalize_profile(record.get("profile") or {})
        app = str(record.get("app") or default_app)
        if app not in device_keys:
            app = default_app
        total = max(0, int(profile.get("total_size") or 0))
        used = max(0, int(profile.get("used_size") or 0))
        remaining = max(0, int(profile.get("remaining_size") or 0))
        percent = round(used * 100 / total, 1) if total else 0.0
        vip_level = max(0, int(profile.get("vip_level") or 0))
        vip_forever = bool(profile.get("vip_forever"))
        vip_expire = max(0, int(profile.get("vip_expire") or 0))
        return {
            "logged_in": True,
            "devices": devices,
            "default_app": app,
            "app": app,
            "device_label": p115_auth.device_label(app),
            "user_id": profile.get("user_id") or "",
            "user_name": profile.get("user_name") or "115 用户",
            "avatar": profile.get("avatar") or "",
            "vip": {
                "level": vip_level,
                "name": profile.get("vip_name")
                or p115_auth.vip_name(vip_level, vip_forever),
                "is_vip": bool(vip_level > 0 or vip_forever),
                "forever": vip_forever,
                "expire": vip_expire,
                "expire_text": p115_auth.vip_expire_text(
                    vip_expire, vip_forever
                ),
            },
            "capacity": {
                "total": total,
                "used": used,
                "remaining": remaining,
                "used_percent": min(100.0, percent),
                "total_text": p115_auth.format_bytes(total),
                "used_text": p115_auth.format_bytes(used),
                "remaining_text": p115_auth.format_bytes(remaining),
            },
            "created_at": record.get("created_at") or "",
            "updated_at": record.get("updated_at") or "",
            "profile_version": int(profile.get("profile_version") or 0),
        }

    def _save_p115_account(self, cookies: str, app: str, profile: dict) -> dict:
        normalized = p115_auth.finalize_profile(profile)
        normalized["profile_version"] = p115_auth.PROFILE_VERSION
        now = utc_now()
        existing = self._load_p115_record() or {}
        created_at = str(existing.get("created_at") or now)
        record = {
            "version": 1,
            "cookies": " ".join(str(cookies or "").split()),
            "app": app or p115_auth.DEFAULT_APP,
            "profile": normalized,
            "created_at": created_at,
            "updated_at": now,
        }
        p115_store.save_account(self.config.config_dir, record)
        with self.db() as conn:
            _set_meta(conn, "p115_login_app", app or p115_auth.DEFAULT_APP)
        if not existing.get("cookies") or existing.get("cookies") != record["cookies"]:
            self.add_log("115 账号已登录", "success", "p115")
        return self.p115_account_state()

    def start_p115_qr(self, app: object) -> dict:
        try:
            app = p115_auth.validate_app(app)
        except p115_auth.P115AuthError as exc:
            raise ServiceError(str(exc)) from exc
        try:
            login = p115_auth.create_qr_login(app)
        except p115_auth.P115AuthError as exc:
            raise ServiceError(str(exc), 502, "p115_login_failed") from exc
        except Exception as exc:  # noqa: BLE001
            logger.exception("生成 115 登录二维码异常")
            raise ServiceError(
                f"生成 115 登录二维码失败：{_brief_error(exc)}",
                502,
                "p115_login_failed",
            ) from exc
        session_id = uuid.uuid4().hex
        now = time.time()
        with self._p115_qr_lock:
            self._p115_qr_sessions = {
                key: value
                for key, value in self._p115_qr_sessions.items()
                if now - value["created_at"] < 600
            }
            self._p115_qr_sessions[session_id] = {
                "uid": login["uid"],
                "time": login["time"],
                "sign": login["sign"],
                "app": app,
                "created_at": now,
            }
        with self.db() as conn:
            _set_meta(conn, "p115_login_app", app)
        return {
            "session_id": session_id,
            "image": login["image"],
            "app": app,
            "device_label": p115_auth.device_label(app),
            "expires_in": int(login.get("expires_in") or 300),
        }

    def poll_p115_qr(self, session_id: str) -> dict:
        if not re.fullmatch(r"[a-f0-9]{32}", str(session_id or "")):
            raise ServiceError("二维码会话无效，请重新生成", 404, "qr_not_found")
        now = time.time()
        with self._p115_qr_lock:
            session = self._p115_qr_sessions.get(session_id)
            if not session:
                raise ServiceError("二维码会话已失效，请重新生成", 404, "qr_not_found")
            if now - session["created_at"] > 360:
                self._p115_qr_sessions.pop(session_id, None)
                return {"status": "expired", "message": "二维码已过期，请重新生成"}
            session = dict(session)
        try:
            result = p115_auth.poll_qr_login(
                session["uid"], session["time"], session["sign"]
            )
        except p115_auth.P115AuthError as exc:
            raise ServiceError(str(exc), 502, "p115_poll_failed") from exc
        except Exception as exc:  # noqa: BLE001
            logger.exception("查询 115 扫码状态异常")
            raise ServiceError(
                f"查询 115 扫码状态失败：{_brief_error(exc)}",
                502,
                "p115_poll_failed",
            ) from exc
        status = str(result.get("status") or "waiting")
        message = str(result.get("message") or "")
        if status in {"expired", "canceled"}:
            with self._p115_qr_lock:
                self._p115_qr_sessions.pop(session_id, None)
            return {"status": status, "message": message}
        if status != "confirmed":
            return {"status": status, "message": message}
        with self._p115_qr_lock:
            if not self._p115_qr_sessions.pop(session_id, None):
                raise ServiceError("二维码会话已失效，请重新生成", 404, "qr_not_found")
        try:
            login = p115_auth.exchange_qr_login(session["uid"], session["app"])
            profile = p115_auth.fetch_profile(
                login["cookies"], fallback=login.get("profile") or {}
            )
        except p115_auth.P115AuthError as exc:
            raise ServiceError(str(exc), 502, "p115_login_failed") from exc
        except Exception as exc:  # noqa: BLE001
            logger.exception("完成 115 扫码登录异常")
            raise ServiceError(
                f"115 账号登录失败：{_brief_error(exc)}",
                502,
                "p115_login_failed",
            ) from exc
        account = self._save_p115_account(
            login["cookies"], session["app"], profile
        )
        return {"status": "logged_in", "message": "115 账号登录成功", "account": account}

    def refresh_p115_account(self) -> dict:
        record = self._load_p115_record()
        if not record:
            raise ServiceError("请先登录 115 账号", 409, "p115_not_logged_in")
        cookies = str(record.get("cookies") or "")
        if not cookies:
            raise ServiceError("请先登录 115 账号", 409, "p115_not_logged_in")
        saved_profile = record.get("profile")
        fallback = saved_profile if isinstance(saved_profile, dict) else {}
        try:
            if not p115_auth.check_login(cookies):
                raise ServiceError(
                    "115 登录状态已失效，请重新扫码登录", 409, "p115_session_expired"
                )
            profile = p115_auth.fetch_profile(cookies, fallback=fallback)
        except ServiceError:
            raise
        except p115_auth.P115AuthError as exc:
            raise ServiceError(str(exc), 502, "p115_refresh_failed") from exc
        except Exception as exc:  # noqa: BLE001
            logger.exception("刷新 115 账号信息异常")
            raise ServiceError(
                f"刷新 115 账号信息失败：{_brief_error(exc)}",
                502,
                "p115_refresh_failed",
            ) from exc
        return self._save_p115_account(
            cookies, str(record.get("app") or p115_auth.DEFAULT_APP), profile
        )

    def logout_p115_account(self) -> dict:
        with self._p115_qr_lock:
            self._p115_qr_sessions.clear()
        p115_store.delete_account(self.config.config_dir)
        with self.db() as conn:
            conn.execute(
                "UPDATE libraries SET source_password = '' WHERE source_type = 'p115'"
            )
        return self.p115_account_state()

    def list_p115_devices(self) -> list[dict]:
        record = self._load_p115_record()
        cookies = str(record.get("cookies") or "") if record else ""
        if not cookies:
            raise ServiceError("请先登录 115 账号", 409, "p115_not_logged_in")
        app = str(record.get("app") or "") if record else ""
        try:
            return p115_auth.list_login_devices(cookies, app)
        except p115_auth.P115AuthError as exc:
            raise ServiceError(str(exc), 502, "p115_devices_failed") from exc
        except Exception as exc:  # noqa: BLE001
            logger.exception("读取 115 登录设备异常")
            raise ServiceError(
                f"读取 115 登录设备失败：{_brief_error(exc)}",
                502,
                "p115_devices_failed",
            ) from exc

    def logout_p115_device(self, ssoent: object) -> dict:
        record = self._load_p115_record()
        cookies = str(record.get("cookies") or "") if record else ""
        if not cookies:
            raise ServiceError("请先登录 115 账号", 409, "p115_not_logged_in")
        code = str(ssoent or "").strip()
        if not code:
            raise ServiceError("请选择要退出的设备")
        app = str(record.get("app") or "") if record else ""
        try:
            devices = p115_auth.list_login_devices(cookies, app)
            target = next(
                (device for device in devices if device.get("ssoent") == code), None
            )
            if target is None:
                raise ServiceError(
                    "该设备已不在登录列表中，请刷新后重试",
                    404,
                    "p115_device_not_found",
                )
            p115_auth.logout_login_device(cookies, code)
        except ServiceError:
            raise
        except p115_auth.P115AuthError as exc:
            raise ServiceError(str(exc), 502, "p115_device_logout_failed") from exc
        except Exception as exc:  # noqa: BLE001
            logger.exception("退出 115 设备异常")
            raise ServiceError(
                f"退出 115 设备失败：{_brief_error(exc)}",
                502,
                "p115_device_logout_failed",
            ) from exc
        if target.get("is_current"):
            return self.logout_p115_account()
        return self.p115_account_state()

    def update_settings(self, payload: dict) -> dict:
        with self.db() as conn:
            meta = _meta(conn)
            def provided(name: str, default: str) -> object:
                return payload[name] if name in payload else meta.get(name, default)

            gateway_provided = "gateway_public_url" in payload
            current_gateway = meta.get("gateway_public_url", "")
            site_name = self._validate_site_name(provided("site_name", "影栈"))
            gateway = self._clean_gateway(
                provided("gateway_public_url", "")
            )
            tmdb_api_key = self._clean_tmdb_key(provided("tmdb_api_key", ""))
            tmdb_base_url = self._clean_tmdb_api_base(
                provided("tmdb_base_url", DEFAULT_TMDB_API_BASE)
            )
            tmdb_image_url = self._clean_tmdb_image_url(
                provided("tmdb_image_url", DEFAULT_TMDB_IMAGE_BASE)
            )
            tmdb_language = self._clean_tmdb_language(
                provided("tmdb_language", DEFAULT_TMDB_LANGUAGE)
            )
            metatube_enabled = str(
                provided("metatube_enabled", meta.get("metatube_enabled", "false"))
            ).strip().lower() in {"1", "true", "yes", "on"}
            metatube_server = self._clean_metatube_server(
                provided("metatube_server", "")
            )
            metatube_token = self._clean_metatube_token(
                provided("metatube_token", "")
            )
            if metatube_enabled and not metatube_server:
                if "metatube_enabled" in payload:
                    raise ServiceError("启用 MetaTube 后请填写服务地址")
                metatube_enabled = False
            project_proxy = self._clean_project_proxy(
                provided("project_proxy", "")
            )
            strm_format = self._clean_strm_format(
                provided("strm_format", DEFAULT_STRM_FORMAT)
            )
            strm_keep_ext = self._clean_strm_keep_ext(
                provided("strm_keep_ext", DEFAULT_STRM_KEEP_EXT)
            )
            strm_exist = self._clean_strm_exist(
                provided("strm_exist", DEFAULT_STRM_EXIST)
            )
            emby_url = self._clean_emby_url(provided("emby_url", ""))
            emby_api_key = self._clean_emby_key(provided("emby_api_key", ""))
            _set_meta(conn, "site_name", site_name)
            _set_meta(conn, "gateway_public_url", gateway)
            if gateway_provided and gateway != current_gateway:
                _set_meta(
                    conn,
                    "gateway_public_url_source",
                    "manual" if gateway else "auto",
                )
            _set_meta(conn, "tmdb_api_key", tmdb_api_key)
            _set_meta(conn, "tmdb_base_url", tmdb_base_url)
            _set_meta(conn, "tmdb_image_url", tmdb_image_url)
            _set_meta(conn, "tmdb_language", tmdb_language)
            _set_meta(conn, "metatube_enabled", "true" if metatube_enabled else "false")
            _set_meta(conn, "metatube_server", metatube_server)
            _set_meta(conn, "metatube_token", metatube_token)
            _set_meta(conn, "project_proxy", project_proxy)
            _set_meta(conn, "strm_format", strm_format)
            _set_meta(conn, "strm_keep_ext", strm_keep_ext)
            _set_meta(conn, "strm_exist", strm_exist)
            _set_meta(conn, "emby_url", emby_url)
            _set_meta(conn, "emby_api_key", emby_api_key)
        self.add_log("系统设置已更新", "info", "settings")
        return self.get_settings()

    def test_metatube_connection(self, payload: dict) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("提交数据格式有误")
        with self.db() as conn:
            meta = _meta(conn)
        server = self._clean_metatube_server(
            payload.get("metatube_server", meta.get("metatube_server", ""))
        )
        token = self._clean_metatube_token(
            payload.get("metatube_token", meta.get("metatube_token", ""))
        )
        try:
            result = organizer.test_metatube(
                server,
                token,
                str(meta.get("project_proxy") or ""),
            )
        except organizer.OrganizerError as exc:
            raise ServiceError(str(exc), 502, "metatube_test_failed") from exc
        if isinstance(result, dict) and result.get("ok", True):
            with self.db() as conn:
                _set_meta(conn, "metatube_server", server)
                _set_meta(conn, "metatube_token", token)
                _set_meta(conn, "metatube_enabled", "true")
        self.add_log("MetaTube 连接测试成功", "success", "settings")
        return result

    def test_tmdb_connection(self, payload: dict) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("提交的数据格式有误")
        with self.db() as conn:
            meta = _meta(conn)
        api_key = self._clean_tmdb_key(
            payload.get("tmdb_api_key", meta.get("tmdb_api_key", ""))
        )
        if not api_key:
            raise ServiceError("请填写 TMDB API Key")
        base_url = self._clean_tmdb_api_base(
            payload.get("tmdb_base_url", meta.get("tmdb_base_url", DEFAULT_TMDB_API_BASE))
        ).rstrip("/")
        if not base_url.endswith("/3"):
            base_url = f"{base_url}/3"
        language = self._clean_tmdb_language(
            payload.get("tmdb_language", meta.get("tmdb_language", DEFAULT_TMDB_LANGUAGE))
        )
        proxy = self._clean_project_proxy(
            payload.get("project_proxy", meta.get("project_proxy", ""))
        )
        headers = {
            "Accept": "application/json",
            "Accept-Language": language,
            "User-Agent": "Strmbank",
        }
        url = f"{base_url}/configuration"
        if api_key.startswith("eyJ") and api_key.count(".") >= 2:
            headers["Authorization"] = f"Bearer {api_key}"
        else:
            url += "?" + urllib.parse.urlencode({"api_key": api_key})
        handlers = []
        if proxy:
            handlers.append(
                urllib.request.ProxyHandler({"http": proxy, "https": proxy})
            )
        else:
            handlers.append(urllib.request.ProxyHandler({}))
        opener = urllib.request.build_opener(*handlers)
        request = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with opener.open(request, timeout=10) as response:
                status = int(getattr(response, "status", 200))
                body = response.read(1024 * 1024)
        except urllib.error.HTTPError as exc:
            if exc.code in {401, 403}:
                raise ServiceError(
                    "TMDB 认证失败，请检查 API Key", 400, "tmdb_auth_failed"
                ) from exc
            raise ServiceError(
                f"TMDB 请求返回 HTTP {exc.code}", 502, "tmdb_request_failed"
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ServiceError(
                "TMDB 连接失败，请检查网络、项目代理或 API 地址",
                502,
                "tmdb_connect_failed",
            ) from exc
        if status != 200:
            raise ServiceError(
                f"TMDB 请求返回 HTTP {status}", 502, "tmdb_request_failed"
            )
        try:
            data = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ServiceError("TMDB 返回内容格式有误") from exc
        if not isinstance(data, dict):
            raise ServiceError("TMDB 返回内容格式有误")
        return {"ok": True, "message": "TMDB 连接成功"}

    def test_project_proxy(self, payload: dict) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("提交的数据格式有误")
        with self.db() as conn:
            meta = _meta(conn)
        proxy = self._clean_project_proxy(
            payload.get("project_proxy", meta.get("project_proxy", ""))
        )
        if not proxy:
            raise ServiceError("请填写项目代理")
        base_url = self._clean_tmdb_api_base(
            meta.get("tmdb_base_url", DEFAULT_TMDB_API_BASE)
        ).rstrip("/")
        if not base_url.endswith("/3"):
            base_url = f"{base_url}/3"
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({"http": proxy, "https": proxy})
        )
        request = urllib.request.Request(
            f"{base_url}/configuration",
            headers={"Accept": "application/json", "User-Agent": "Strmbank"},
            method="GET",
        )
        try:
            with opener.open(request, timeout=10) as response:
                status = int(getattr(response, "status", 200))
                response.read(1024)
            if status == 200:
                return {"ok": True, "message": "项目代理连接成功"}
        except urllib.error.HTTPError as exc:
            if exc.code in {401, 403}:
                return {"ok": True, "message": "项目代理连接成功（目标服务要求认证）"}
            raise ServiceError(
                f"项目代理连接失败：HTTP {exc.code}", 502, "proxy_test_failed"
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ServiceError(
                "项目代理连接失败，请检查代理地址和网络",
                502,
                "proxy_connect_failed",
            ) from exc
        raise ServiceError(
            f"项目代理连接失败：HTTP {status}", 502, "proxy_test_failed"
        )

    def test_emby_connection(self, payload: dict) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("提交的数据格式有误")
        with self.db() as conn:
            meta = _meta(conn)
        emby_url = self._clean_emby_url(
            payload.get("emby_url", meta.get("emby_url", ""))
        )
        if not emby_url:
            raise ServiceError("请填写 Emby 服务器地址")
        api_key = self._clean_emby_key(
            payload.get("emby_api_key", meta.get("emby_api_key", ""))
        )
        headers = {"Accept": "application/json", "User-Agent": "Strmbank"}
        if api_key:
            headers["X-Emby-Token"] = api_key
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        request = urllib.request.Request(
            f"{emby_url.rstrip('/')}/System/Info",
            headers=headers,
            method="GET",
        )
        try:
            with opener.open(request, timeout=10) as response:
                status = int(getattr(response, "status", 200))
                body = response.read(1024 * 1024)
        except urllib.error.HTTPError as exc:
            if exc.code in {401, 403}:
                raise ServiceError(
                    "Emby 认证失败，请检查 API Key", 400, "emby_auth_failed"
                ) from exc
            raise ServiceError(
                f"Emby 返回 HTTP {exc.code}", 502, "emby_request_failed"
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ServiceError(
                "Emby 连接失败，请检查服务器地址和网络",
                502,
                "emby_connect_failed",
            ) from exc
        if status != 200:
            raise ServiceError(
                f"Emby 返回 HTTP {status}", 502, "emby_request_failed"
            )
        try:
            data = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ServiceError("Emby 返回内容格式有误") from exc
        name = ""
        if isinstance(data, dict):
            name = str(data.get("ServerName") or data.get("ProductName") or "")
        suffix = f"：{name}" if name else ""
        return {"ok": True, "message": f"Emby 连接成功{suffix}"}

    # ------------------------------------------------------------------ notifications
    @staticmethod
    def _notification_paths() -> dict:
        return {
            "wecom_callback": "/wecom/callback",
            "qq_event": "/onebot/event",
            "emby_webhook": "/api/emby/webhook",
        }

    def get_notifications(self) -> dict:
        with self.db() as conn:
            raw = _meta(conn).get("notifications", "")
        return {
            "notifications": notifications.load_notification_config(raw),
            "paths": self._notification_paths(),
        }

    def update_notifications(self, payload: dict) -> dict:
        with self.db() as conn:
            current = notifications.load_notification_config(
                _meta(conn).get("notifications", "")
            )
        try:
            config = notifications.merge_notification_config(current, payload)
        except ValueError as exc:
            raise ServiceError(str(exc)) from exc
        with self.db() as conn:
            _set_meta(
                conn,
                "notifications",
                json.dumps(config, ensure_ascii=False),
            )
        self.add_log("通知配置已更新", "info", "notifications")
        return self.get_notifications()

    def _notification_proxy(self) -> str:
        with self.db() as conn:
            return str(_meta(conn).get("project_proxy", ""))

    def test_notification(self, channel: object, payload: object) -> dict:
        if channel not in {"telegram", "wecom", "qq", "emby"}:
            raise ServiceError("通知通道有误")
        with self.db() as conn:
            current = notifications.load_notification_config(
                _meta(conn).get("notifications", "")
            )
        proxy = self._notification_proxy()
        if channel == "emby":
            results = notifications.dispatch_notifications(
                current,
                "Emby 通知测试",
                "Emby → Strmbank 通知链路正常",
                proxy,
            )
            if not results:
                raise ServiceError("请先启用至少一个通知渠道")
            if not any(item.get("ok") for item in results.values()):
                detail = "；".join(
                    str(item.get("message") or "发送失败")
                    for item in results.values()
                )
                raise ServiceError(f"测试通知发送失败：{detail}", 502)
            self.add_log("Emby 测试通知已发送", "success", "notifications")
            return {"ok": True, "message": "Emby 测试通知已发送", "results": results}
        if not isinstance(payload, dict):
            raise ServiceError("通知配置格式有误")
        section = dict(payload)
        section["enabled"] = True
        try:
            config = notifications.merge_notification_config(
                current, {channel: section}
            )
        except ValueError as exc:
            raise ServiceError(str(exc)) from exc
        text = "Strmbank 通知测试\n这是一条测试消息，说明通知配置可以正常发送。"
        try:
            if channel == "telegram":
                notifications.send_telegram(
                    config["telegram"], text, proxy=proxy
                )
            elif channel == "wecom":
                notifications.send_wecom(config["wecom"], text, proxy=proxy)
            else:
                notifications.send_qq_onebot(config["qq"], text)
        except notifications.NotificationError as exc:
            self.add_log(f"测试通知发送失败：{exc}", "error", "notifications")
            raise ServiceError(str(exc), 502, "notification_failed") from exc
        self.add_log(f"测试通知已发送（{channel}）", "success", "notifications")
        return {"ok": True, "message": "测试通知已发送"}

    def _dispatch_notifications_safely(
        self, config: dict, title: str, content: str, proxy: str
    ) -> None:
        try:
            results = notifications.dispatch_notifications(
                config, title, content, proxy
            )
            failed = [
                f"{channel}: {item.get('message')}"
                for channel, item in results.items()
                if not item.get("ok")
            ]
            if failed:
                logger.warning("通知发送部分失败：%s", "；".join(failed))
                self.add_log(
                    f"通知「{title}」发送部分失败",
                    "warning",
                    "notifications",
                    "；".join(failed)[:1000],
                )
            elif results:
                self.add_log(f"通知已发送：{title}", "success", "notifications")
        except Exception:  # noqa: BLE001
            logger.exception("通知发送异常")
            self.add_log(f"通知发送异常：{title}", "error", "notifications")

    def notify_event(self, title: str, content: str) -> None:
        title_text = str(title or "").strip()
        content_text = str(content or "").strip()
        if (
            title_text == "媒体同步完成"
            and content_text.startswith("增量同步：")
            and "没有新的 115 生活日志事件" in content_text
        ):
            return
        try:
            with self.db() as conn:
                meta = _meta(conn)
            config = notifications.load_notification_config(
                meta.get("notifications", "")
            )
            if not any(
                config[channel].get("enabled")
                for channel in ("telegram", "wecom", "qq")
            ):
                return
            proxy = str(meta.get("project_proxy", ""))
        except Exception:  # noqa: BLE001
            logger.exception("读取通知配置异常")
            return
        threading.Thread(
            target=self._dispatch_notifications_safely,
            args=(config, title, content, proxy),
            name="strmbank-notify",
            daemon=True,
        ).start()

    def _link_target_path(self) -> str:
        aliyun = self.get_aliyun_config().get("config") or {}
        target = str(aliyun.get("target_path") or "").strip()
        if target:
            return target
        organizer_config = self.get_organizer().get("config") or {}
        source_dirs = (organizer_config.get("directories") or {}).get("source_dirs") or []
        return str(source_dirs[0]) if source_dirs else "/影视整理/等待整理"

    def _link_tasks_reply(self) -> str:
        with self._link_tasks_lock:
            tasks = list(self._link_tasks.values())[-10:]
        if not tasks:
            return "暂无转存任务。发送磁力链接、115 分享链接或阿里云盘分享链接即可创建任务。"
        status_labels = {
            "queued": "排队中",
            "running": "进行中",
            "organizing": "整理中",
            "completed": "已完成",
            "failed": "失败",
        }
        lines = ["最近转存任务："]
        for task in reversed(tasks):
            status = status_labels.get(str(task.get("status")), str(task.get("status") or ""))
            message = str(task.get("message") or "")[:80]
            lines.append(
                f"{task.get('label', '链接')} · {status} · {message}"
            )
        return "\n".join(lines)

    def submit_transfer_link(self, parsed: dict) -> str:
        task_id = uuid.uuid4().hex[:12]
        now = datetime.now(timezone.utc).isoformat()
        task = {
            **parsed,
            "id": task_id,
            "target_path": self._link_target_path(),
            "status": "queued",
            "message": "已收到链接，等待处理",
            "created_at": now,
            "updated_at": now,
        }
        with self._link_tasks_lock:
            self._link_tasks[task_id] = task
            if len(self._link_tasks) > 100:
                for key in list(self._link_tasks)[: len(self._link_tasks) - 100]:
                    self._link_tasks.pop(key, None)
        self.add_log(
            f"通知互动收到{task.get('label')}，已提交转存任务 #{task_id}",
            "info",
            "transfer",
        )
        threading.Thread(
            target=self._process_transfer_link_task,
            args=(task_id,),
            name=f"strmbank-transfer-{task_id}",
            daemon=True,
        ).start()
        if task.get("kind") == "115_share":
            return (
                f"已收到{task.get('label')}，正在转存到 115 等待整理目录。"
                "完成后会自动整理并生成 STRM。"
            )
        return (
            f"已收到{task.get('label')}，正在提交 115 云下载任务。"
            "完成后会自动整理并生成 STRM。"
        )

    def _run_post_transfer_pipeline(self) -> dict:
        last_result: dict = {}
        attempts = max(1, int(self._post_transfer_retry_count))
        for attempt in range(attempts):
            try:
                result = self.run_organizer(
                    dry_run=False,
                    context_label="转存完成后的媒体整理",
                )
            except ServiceError as exc:
                if exc.code != "organizer_busy":
                    raise
                if attempt + 1 >= attempts:
                    raise
                if self._post_transfer_retry_interval > 0:
                    time.sleep(self._post_transfer_retry_interval)
                continue
            last_result = result
            last_run = result.get("last_run") or {}
            changed = sum(
                int(last_run.get(key) or 0)
                for key in (
                    "moved",
                    "replaced",
                    "coexisting",
                    "existing_sha1",
                    "existing_synced",
                    "redundant_leftovers",
                )
            )
            if changed > 0 or int(last_run.get("scanned") or 0) > 0:
                return result
            if attempt + 1 < attempts and self._post_transfer_retry_interval > 0:
                time.sleep(self._post_transfer_retry_interval)
        return last_result

    def _process_transfer_link_task(self, task_id: str) -> None:
        with self._link_tasks_lock:
            task = dict(self._link_tasks.get(task_id) or {})
        if not task:
            return

        def update(status: str, message: str) -> None:
            with self._link_tasks_lock:
                current = self._link_tasks.get(task_id)
                if current is not None:
                    current["status"] = status
                    current["message"] = message
                    current["updated_at"] = datetime.now(timezone.utc).isoformat()

        label = str(task.get("label") or "链接")
        try:
            update("running", "正在处理转存任务")
            cookies = self.p115_cookies()
            if not cookies:
                raise transfer.TransferError("请先登录 115 网盘")
            target_path = str(task.get("target_path") or "/影视整理/等待整理")
            kind = str(task.get("kind") or "url")
            if kind == "115_share":
                transfer.transfer_115_share(cookies, task, target_path)
                update("running", "115 分享转存完成，准备整理")
            else:
                created = transfer.create_cloud_task(
                    cookies,
                    str(task.get("url") or ""),
                    target_path,
                    str(task.get("info_hash") or ""),
                )
                task["task_id"] = str(created.get("task_id") or "")
                deadline = time.monotonic() + max(1.0, float(self._link_task_timeout))
                while True:
                    polled = transfer.poll_cloud_task(
                        cookies,
                        str(task.get("task_id") or ""),
                        str(task.get("info_hash") or ""),
                    )
                    status = str(polled.get("status") or "running")
                    if status == "completed":
                        break
                    if status == "failed":
                        raise transfer.TransferError(
                            str(polled.get("message") or "115 云下载失败")
                        )
                    update("running", str(polled.get("message") or "115 云下载进行中"))
                    if time.monotonic() >= deadline:
                        raise transfer.TransferError("等待 115 云下载完成超时")
                    if self._link_task_poll_interval > 0:
                        time.sleep(self._link_task_poll_interval)
            update("organizing", "转存完成，开始整理并生成 STRM")
            result = self._run_post_transfer_pipeline()
            last_run = (result or {}).get("last_run") or {}
            summary = (
                f"扫描 {last_run.get('scanned', 0)}，"
                f"入库 {last_run.get('moved', 0)}，"
                f"冗余 {last_run.get('unrecognized', 0)}"
            )
            update("completed", f"转存完成，自动整理完成：{summary}")
            self.add_log(
                f"转存任务 #{task_id} 已完成：{label} → 自动整理（{summary}）",
                "success",
                "transfer",
            )
            self.notify_event(
                "转存完成",
                f"{label}已转入 115，并自动完成媒体整理：{summary}",
            )
        except Exception as exc:  # noqa: BLE001
            message = str(exc).strip() or exc.__class__.__name__
            update("failed", message[:300])
            self.add_log(
                f"转存任务 #{task_id} 失败：{label} → {message}",
                "error",
                "transfer",
            )
            self.notify_event("转存失败", f"{label}：{message}")

    def notification_command_reply(self, text: str) -> str:
        command = str(text or "").strip()
        lowered = command.lower()
        first, separator, rest = lowered.partition(" ")
        if first.startswith("/") and "@" in first:
            lowered = first.split("@", 1)[0] + (separator + rest if separator else "")
        if lowered in {"帮助", "help", "/help", "菜单", "?"}:
            return (
                "Strmbank 可用指令：\n"
                "帮助 - 查看指令\n"
                "状态 - 查看 115 登录、媒体库与同步状态\n"
                "同步 - 立即执行增量同步\n"
                "全量同步 - 立即执行全量同步\n"
                "任务 - 查看最近转存任务\n"
                "直接发送磁力链接、115 分享链接、阿里云盘分享链接或其他 HTTP/HTTPS/ed2k 链接，"
                "会自动转存或云下载，完成后自动整理并生成 STRM"
            )
        if lowered in {"状态", "status", "/status"}:
            with self.db() as conn:
                libraries = conn.execute(
                    "SELECT COUNT(*) FROM libraries"
                ).fetchone()[0]
                state = conn.execute(
                    "SELECT full_ok_at FROM media_sync_state WHERE id = 1"
                ).fetchone()
            logged_in = bool(self.p115_account_state().get("logged_in"))
            running = "运行中" if self.run_lock.locked() else "空闲"
            full_ok = bool(state and state["full_ok_at"])
            return (
                "Strmbank 状态\n"
                f"115 账号：{'已登录' if logged_in else '未登录'}\n"
                f"媒体库：{libraries} 个\n"
                f"任务状态：{running}\n"
                f"全量同步：{'已完成' if full_ok else '未完成'}"
            )
        if lowered in {"同步", "sync", "/sync"}:
            try:
                self.start_sync("incremental")
            except ServiceError as exc:
                return f"增量同步未启动：{exc.message}"
            return "已开始增量同步。"
        if lowered in {"全量同步", "full", "fullsync", "/full"}:
            try:
                self.start_sync("full")
            except ServiceError as exc:
                return f"全量同步未启动：{exc.message}"
            return "已开始全量同步。"
        if lowered in {"任务", "转存任务", "tasks", "/tasks"}:
            return self._link_tasks_reply()
        parsed_link = transfer.parse_transfer_message(command)
        if parsed_link:
            return self.submit_transfer_link(parsed_link)
        return "未识别的指令，请发送「帮助」查看可用指令。"

    def _send_wecom_reply(self, config: dict, user: str, text: str) -> None:
        try:
            notifications.send_wecom(
                config, text, proxy=self._notification_proxy(), to_user=user
            )
        except Exception:  # noqa: BLE001
            logger.exception("企业微信互动回复发送失败")

    def _claim_callback_message(self, key: str, ttl: float = 600.0) -> bool:
        if not key:
            return True
        now = time.monotonic()
        with self._callback_seen_lock:
            expired = [item for item, seen_at in self._callback_seen.items() if now - seen_at > ttl]
            for item in expired:
                self._callback_seen.pop(item, None)
            if key in self._callback_seen:
                return False
            self._callback_seen[key] = now
            while len(self._callback_seen) > 2000:
                oldest = next(iter(self._callback_seen))
                self._callback_seen.pop(oldest, None)
        return True

    def handle_wecom_callback(
        self, method: str, query: dict[str, str], body: bytes
    ) -> str:
        config = self.get_notifications()["notifications"]["wecom"]
        if not config.get("enabled"):
            raise ServiceError("企业微信通知未启用", 503, "wecom_disabled")
        try:
            if method == "GET":
                return notifications.wecom_verify_callback(config, query)
            message = notifications.wecom_parse_message(config, query, body)
        except notifications.NotificationError as exc:
            raise ServiceError(str(exc), 400, "wecom_callback_failed") from exc
        text = str(message.get("content") or "").strip()
        if not text:
            return ""
        from_user = str(message.get("from_user") or "").strip()
        if from_user:
            message_key = str(message.get("msg_id") or "").strip()
            if not message_key and message.get("create_time"):
                message_key = f"{message.get('create_time')}:{text}"
            if message_key and not self._claim_callback_message(
                f"wecom:{from_user}:{message_key}"
            ):
                return ""
            reply = self.notification_command_reply(text)
            if reply:
                threading.Thread(
                    target=self._send_wecom_reply,
                    args=(config, from_user, reply),
                    name="strmbank-wecom-reply",
                    daemon=True,
                ).start()
        return ""

    def _send_qq_reply(
        self,
        config: dict,
        text: str,
        target_type: str,
        target: str,
    ) -> None:
        try:
            notifications.send_qq_onebot(
                config, text, target_type=target_type, target=target
            )
        except Exception:  # noqa: BLE001
            logger.exception("QQ OneBot 互动回复发送失败")

    def handle_onebot_event(self, token: object, payload: object) -> dict:
        config = self.get_notifications()["notifications"]["qq"]
        if not config.get("enabled"):
            raise ServiceError("QQ 通知未启用", 404, "qq_disabled")
        expected = str(config.get("event_token") or "")
        if not expected or not hmac.compare_digest(str(token or ""), expected):
            raise ServiceError("QQ 事件回调 Token 无效", 401, "invalid_event_token")
        message = notifications.parse_onebot_message(payload)
        if not message:
            return {"ok": True, "ignored": True}
        admin = str(config.get("admin") or "").strip()
        if not admin or str(message.get("user_id") or "") != admin:
            return {"ok": True, "ignored": True}
        message_id = str(message.get("message_id") or "").strip()
        if message_id:
            target_key = str(message.get("group_id") or "") if message.get("message_type") == "group" else "private"
            if not self._claim_callback_message(
                f"onebot:{message.get('message_type')}:{target_key}:{message.get('user_id')}:{message_id}"
            ):
                return {"ok": True, "ignored": True, "duplicate": True}
        reply = self.notification_command_reply(str(message.get("text") or ""))
        if reply:
            target_type = str(message.get("message_type") or "private")
            target = (
                str(message.get("group_id") or "")
                if target_type == "group"
                else str(message.get("user_id") or "")
            )
            if target:
                threading.Thread(
                    target=self._send_qq_reply,
                    args=(config, reply, target_type, target),
                    name="strmbank-qq-reply",
                    daemon=True,
                ).start()
        return {"ok": True, "ignored": False}

    def handle_emby_webhook(self, token: object, payload: object) -> dict:
        config = self.get_notifications()["notifications"]["emby"]
        enabled = bool(config.get("enabled"))
        delete_files = bool(config.get("delete_files"))
        if not enabled and not delete_files:
            raise ServiceError("Emby 通知未启用", 404, "emby_notifications_disabled")
        expected = str(config.get("token") or "")
        if not expected or not hmac.compare_digest(str(token or ""), expected):
            raise ServiceError("Emby Webhook Token 无效", 401, "invalid_emby_token")
        event = notifications.parse_emby_event(payload)
        if not event:
            return {"ok": True, "ignored": True}
        self.add_log(f"收到 Emby 事件：{event['title']}", "info", "emby")
        if enabled:
            self.notify_event(event["title"], event["content"])
        delete_queued = False
        if delete_files and event.get("category") == "deleted":
            self._enqueue_emby_delete(event)
            delete_queued = True
        return {
            "ok": True,
            "ignored": False,
            "category": event["category"],
            "delete_queued": delete_queued,
        }

    def _enqueue_emby_delete(self, event: dict) -> None:
        with self._emby_delete_worker_lock:
            if (
                self._emby_delete_thread is None
                or not self._emby_delete_thread.is_alive()
            ):
                self._emby_delete_thread = threading.Thread(
                    target=self._emby_delete_worker_loop,
                    name="strmbank-emby-delete",
                    daemon=True,
                )
                self._emby_delete_thread.start()
        self._emby_delete_queue.put(event)

    def _emby_delete_worker_loop(self) -> None:
        while not self.stop_event.is_set():
            try:
                event = self._emby_delete_queue.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                self._process_emby_delete_event(event)
            except Exception as exc:  # noqa: BLE001 - background work must not die
                logger.exception("处理 Emby 删除事件失败")
                self.add_log(
                    f"处理 Emby 删除事件失败：{type(exc).__name__}",
                    "error",
                    "emby",
                )
            finally:
                self._emby_delete_queue.task_done()

    @staticmethod
    def _safe_emby_path(root: Path, path: Path) -> Path:
        resolved = path.resolve(strict=False)
        if resolved == root or root not in resolved.parents:
            raise OSError("目标路径不在媒体输出目录内")
        current = path
        while current != root and root in current.parents:
            if current.is_symlink():
                raise OSError("目标路径包含符号链接")
            current = current.parent
        return resolved

    def _delete_emby_local_file(self, root: Path, path: Path) -> None:
        target = self._safe_emby_path(root, path)
        if not target.exists():
            return
        if target.is_symlink() or not target.is_file():
            raise OSError("目标位置不是普通文件")
        target.unlink()

    def _delete_emby_local_directory(self, root: Path, path: Path) -> None:
        target = self._safe_emby_path(root, path)
        if not target.exists():
            return
        if target.is_symlink() or not target.is_dir():
            raise OSError("目标位置不是目录")
        shutil.rmtree(target)

    @staticmethod
    def _prune_emby_parents(root: Path, start: Path) -> None:
        current = start
        while current != root and root in current.parents:
            try:
                current.rmdir()
            except OSError:
                break
            current = current.parent

    def _process_emby_delete_event(self, event: dict) -> None:
        item_type = str(event.get("item_type") or "")
        item_path = str(event.get("path") or "")
        with self.run_lock, self.scraper_lock:
            with self.db() as conn:
                config = conn.execute(
                    "SELECT output_dir, extensions FROM media_sync_config WHERE id = 1"
                ).fetchone()
                entries = [
                    dict(row)
                    for row in conn.execute(
                        "SELECT file_id, output_rel, kind FROM media_sync_entries"
                    )
                ]
            if not config:
                self.add_log("Emby 删除联动跳过：媒体同步尚未配置", "warning", "emby")
                return
            try:
                output_root = self._resolve_sync_output_directory(
                    config["output_dir"]
                )
            except (GenerationError, ValueError) as exc:
                self.add_log(
                    f"Emby 删除联动跳过：同步输出目录不可用（{exc}）",
                    "warning",
                    "emby",
                )
                return
            video_extensions = parse_extensions(str(config["extensions"] or ""))
            plan = emby_delete.plan_emby_delete(
                item_type,
                item_path,
                output_root,
                entries,
                video_extensions,
                season_number=event.get("season_number"),
                item_name=str(event.get("item_name") or ""),
            )
            if plan is None or not plan.entries:
                self.add_log(
                    f"Emby 删除联动未匹配到可清理的同步文件：{item_type} {item_path}",
                    "info",
                    "emby",
                )
                return
            cookies = self.p115_cookies()
            if not cookies:
                self.add_log(
                    "Emby 删除联动跳过：115 账号未登录",
                    "warning",
                    "emby",
                )
                return
            failures = 0
            completed = 0
            for entry in plan.entries:
                file_id = str(entry.get("file_id") or "")
                relative = str(entry.get("output_rel") or "")
                try:
                    cloud.delete_p115_files(cookies, [file_id])
                except Exception as exc:  # noqa: BLE001
                    failures += 1
                    self.add_log(
                        f"Emby 删除联动：115 源文件删除失败（{relative or file_id}）：{exc}",
                        "error",
                        "emby",
                    )
                    continue
                try:
                    self._delete_emby_local_file(output_root, output_root / relative)
                except Exception as exc:  # noqa: BLE001
                    failures += 1
                    self.add_log(
                        f"Emby 删除联动：本地文件删除失败（{relative or file_id}）：{exc}",
                        "error",
                        "emby",
                    )
                    continue
                with self.db() as conn:
                    conn.execute(
                        "DELETE FROM media_sync_entries WHERE file_id = ?",
                        (file_id,),
                    )
                completed += 1
            if failures:
                self.add_log(
                    f"Emby 删除联动部分完成：成功 {completed} 条，失败 {failures} 条；失败项保留本地文件和同步记录",
                    "warning",
                    "emby",
                )
                return
            cleanup_failures = 0
            for path in plan.files:
                try:
                    self._delete_emby_local_file(output_root, path)
                except Exception as exc:  # noqa: BLE001
                    cleanup_failures += 1
                    self.add_log(
                        f"Emby 删除联动：清理附属文件失败（{path}）：{exc}",
                        "warning",
                        "emby",
                    )
            if plan.remove_dir is not None:
                try:
                    self._delete_emby_local_directory(
                        output_root, plan.remove_dir
                    )
                    self._prune_emby_parents(
                        output_root, plan.remove_dir.parent
                    )
                except Exception as exc:  # noqa: BLE001
                    cleanup_failures += 1
                    self.add_log(
                        f"Emby 删除联动：清理目录失败（{plan.remove_dir}）：{exc}",
                        "warning",
                        "emby",
                    )
            elif plan.prune_empty_parents:
                starts = {path.parent for path in plan.files}
                starts.update(
                    (output_root / str(entry.get("output_rel") or "")).parent
                    for entry in plan.entries
                )
                for start in starts:
                    self._prune_emby_parents(output_root, start)
            level = "warning" if cleanup_failures else "success"
            suffix = (
                f"，附属文件/目录清理失败 {cleanup_failures} 处"
                if cleanup_failures
                else ""
            )
            self.add_log(
                f"Emby 删除联动完成：已清理 {completed} 条同步文件和 115 源文件{suffix}",
                level,
                "emby",
            )

    # ------------------------------------------------------------------ media organizer
    ORGANIZER_YAML_FILES = {"category": "category.yaml", "wash": "wash.yaml"}

    def _organizer_yaml_path(self, section: str):
        return self.config.config_dir / self.ORGANIZER_YAML_FILES[section]

    def _load_organizer_config_files(self, raw: str | dict | None = None) -> dict:
        config = organizer.load_organizer_config(raw)
        for section, filename in self.ORGANIZER_YAML_FILES.items():
            path = self._organizer_yaml_path(section)
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                if path.is_file():
                    config[section]["yaml"] = path.read_text(encoding="utf-8")
                else:
                    text = str(config[section].get("yaml") or "")
                    path.write_text(
                        text.rstrip() + "\n" if text.strip() else "",
                        encoding="utf-8",
                    )
            except OSError as exc:
                self.add_log(
                    f"读取或写入 {filename} 失败：{exc}",
                    "warning",
                    "organizer",
                )
        return config

    def _write_organizer_yaml_files(self, config: dict) -> None:
        for section, filename in self.ORGANIZER_YAML_FILES.items():
            path = self._organizer_yaml_path(section)
            text = str(config[section].get("yaml") or "")
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(
                    text.rstrip() + "\n" if text.strip() else "",
                    encoding="utf-8",
                )
            except OSError as exc:
                raise ServiceError(f"保存 {filename} 失败：{exc}", 500, "organizer_yaml_save_failed") from exc

    def get_organizer(self) -> dict:
        with self.db() as conn:
            meta = _meta(conn)
            sync_row = conn.execute(
                "SELECT source_path FROM media_sync_config WHERE id = 1"
            ).fetchone()
        last_run = None
        raw_last = meta.get("organizer_last_run", "")
        if raw_last:
            try:
                parsed_last = json.loads(raw_last)
                if isinstance(parsed_last, dict):
                    last_run = parsed_last
            except json.JSONDecodeError:
                last_run = None
        return {
            "config": self._load_organizer_config_files(
                meta.get("organizer_config", "")
            ),
            "last_run": last_run,
            "variables": organizer.TEMPLATE_VARIABLES,
            "library_root": str(sync_row["source_path"] or "") if sync_row else "",
            "defaults": {
                "category_yaml": organizer.DEFAULT_CATEGORY_YAML,
                "wash_yaml": organizer.DEFAULT_WASH_YAML,
                "rename": organizer.DEFAULT_ORGANIZER_CONFIG["rename"],
            },
        }

    def update_organizer(self, payload: dict) -> dict:
        with self.db() as conn:
            current = self._load_organizer_config_files(
                _meta(conn).get("organizer_config", "")
            )
        try:
            config = organizer.merge_organizer_config(current, payload)
        except ValueError as exc:
            raise ServiceError(str(exc)) from exc
        self._write_organizer_yaml_files(config)
        with self.db() as conn:
            _set_meta(
                conn,
                "organizer_config",
                json.dumps(config, ensure_ascii=False),
            )
        logger.debug("媒体整理配置已更新")
        logger.debug(
            "二级分类 YAML 与洗版 YAML 已保存到 %s",
            self.config.config_dir,
        )
        return self.get_organizer()

    def analyze_organizer_yaml(self, payload: object) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("YAML 检查参数格式有误", 400, "invalid_yaml_check")
        kind = str(payload.get("kind") or "").strip().lower()
        text = payload.get("yaml")
        if kind not in {"category", "wash"}:
            raise ServiceError("不支持的 YAML 类型", 400, "invalid_yaml_kind")
        if len(str(text or "")) > 300000:
            raise ServiceError("YAML 内容过长", 413, "yaml_too_large")
        return organizer.analyze_organizer_yaml(kind, text)

    @staticmethod
    def _subscription_item_payload(
        item: dict,
        media_type: str,
        image_base: str,
    ) -> dict | None:
        if not isinstance(item, dict) or not item.get("id"):
            return None
        title = str(
            item.get("title" if media_type == "movie" else "name")
            or item.get("original_title" if media_type == "movie" else "original_name")
            or ""
        ).strip()
        if not title:
            return None
        original_title = str(
            item.get("original_title" if media_type == "movie" else "original_name")
            or ""
        ).strip()
        date_text = str(
            item.get("release_date" if media_type == "movie" else "first_air_date")
            or ""
        )
        poster_path = str(item.get("poster_path") or "").strip()
        backdrop_path = str(item.get("backdrop_path") or "").strip()
        try:
            rating = round(float(item.get("vote_average") or 0), 1)
        except (TypeError, ValueError):
            rating = 0.0
        return {
            "id": f"{media_type}-{item['id']}",
            "tmdb_id": str(item["id"]),
            "media_type": media_type,
            "title": title,
            "original_title": original_title,
            "year": date_text[:4] if date_text[:4].isdigit() else "",
            "overview": str(item.get("overview") or "").strip(),
            "rating": rating,
            "popularity": float(item.get("popularity") or 0),
            "poster_url": (
                f"{image_base}/t/p/w342{poster_path}"
                if poster_path.startswith("/")
                else poster_path
            ),
            "backdrop_url": (
                f"{image_base}/t/p/w780{backdrop_path}"
                if backdrop_path.startswith("/")
                else backdrop_path
            ),
        }

    def _subscription_tmdb_context(self) -> tuple[dict, str, str, str]:
        settings = self.get_settings()
        if not str(settings.get("tmdb_api_key") or "").strip():
            raise ServiceError(
                "请先在核心设置中填写 TMDB API Key",
                400,
                "tmdb_not_configured",
            )
        return (
            settings,
            str(settings.get("tmdb_language") or "zh-CN"),
            str(settings.get("project_proxy") or ""),
            str(settings.get("tmdb_image_url") or "https://image.tmdb.org").rstrip("/"),
        )

    def _tmdb_subscription_search(self, payload: object) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("订阅搜索参数格式有误", 400, "invalid_subscription_search")
        query = str(payload.get("query") or "").strip()
        media_type = str(payload.get("media_type") or "all").strip().lower()
        if media_type not in {"all", "movie", "tv"}:
            raise ServiceError("订阅类型只支持 all、movie 或 tv", 400, "invalid_subscription_type")
        if not query:
            return {"results": [], "query": "", "media_type": media_type}
        settings, language, proxy, image_base = self._subscription_tmdb_context()
        results: list[dict] = []
        if query.isdigit():
            detail_types = ["movie", "tv"] if media_type == "all" else [media_type]
            for detail_type in detail_types:
                try:
                    data = organizer._tmdb_request(
                        f"/{detail_type}/{query}",
                        {"language": language},
                        settings,
                        proxy,
                    )
                except organizer.OrganizerError:
                    continue
                item = self._subscription_item_payload(data, detail_type, image_base)
                if item:
                    results.append(item)
            return {"results": results, "query": query, "media_type": media_type}
        endpoint = "/search/multi" if media_type == "all" else f"/search/{media_type}"
        try:
            data = organizer._tmdb_request(
                endpoint,
                {
                    "query": query,
                    "language": language,
                    "include_adult": "false",
                    "page": 1,
                },
                settings,
                proxy,
            )
        except organizer.OrganizerError as exc:
            raise ServiceError(
                f"TMDB 搜索失败：{exc}",
                502,
                "tmdb_search_failed",
            ) from exc
        for item in (data.get("results") or [])[:24]:
            if not isinstance(item, dict):
                continue
            item_type = str(item.get("media_type") or media_type)
            if item_type not in {"movie", "tv"}:
                continue
            normalized = self._subscription_item_payload(item, item_type, image_base)
            if normalized:
                results.append(normalized)
        return {"results": results, "query": query, "media_type": media_type}

    def get_subscription_trending(self) -> dict:
        settings, language, proxy, image_base = self._subscription_tmdb_context()
        try:
            data = organizer._tmdb_request(
                "/trending/all/week",
                {"language": language},
                settings,
                proxy,
            )
        except organizer.OrganizerError as exc:
            raise ServiceError(
                f"TMDB 趋势读取失败：{exc}",
                502,
                "tmdb_trending_failed",
            ) from exc
        items: list[dict] = []
        for raw in (data.get("results") or [])[:20]:
            if not isinstance(raw, dict):
                continue
            item_type = str(raw.get("media_type") or "")
            if item_type not in {"movie", "tv"}:
                continue
            normalized = self._subscription_item_payload(raw, item_type, image_base)
            if normalized:
                items.append(normalized)
        aliyun_config = self.get_aliyun_config().get("config") or {}
        return {
            "items": items,
            "total": len(items),
            "target_path": str(aliyun_config.get("target_path") or "/影视整理/等待整理"),
            "period": "本周趋势",
        }

    @staticmethod
    def _subscription_provider_definitions() -> dict:
        return {
            "观影": {
                "description": "观影站内账号登录；站点更换域名后更新站点地址并重新登录。",
                "browser_mode": True,
                "fields": [
            {"key": "base_url", "label": "站点地址", "type": "url", "default": "https://www.xn--wcv59z.com", "placeholder": "https://www.xn--wcv59z.com", "help": "观影经常更换域名，搜索失败时到站点首页查看最新地址。"},
                    {"key": "username", "label": "账号 / 邮箱", "type": "text", "default": "", "placeholder": "用户名 / 邮箱", "help": "观影站内账号，搜索和详情需要登录态。"},
                    {"key": "password", "label": "密码", "type": "password", "secret": True, "default": "", "placeholder": "密码", "help": "观影站内账号密码。"},
                ],
            },
            "不太灵影视": {
                "description": "不太灵影视使用站内账号和密码登录；登录时由浏览器通过安全验证，图形验证码会弹窗由用户输入。",
                "browser_mode": True,
                "fields": [
                    {"key": "base_url", "label": "站点地址", "type": "url", "default": "https://web5.mukaku.com", "placeholder": "https://web5.mukaku.com", "help": "默认地址 web5.mukaku.com；域名失效时可换成 web1-web4 等镜像地址。"},
                    {"key": "username", "label": "账号 / 邮箱", "type": "text", "default": "", "placeholder": "用户名 / 邮箱", "help": "填写不太灵影视站内账号，资源列表需要登录后使用。"},
                    {"key": "password", "label": "密码", "type": "password", "secret": True, "default": "", "placeholder": "密码", "help": "站内登录密码；登录成功后自动保存访问令牌，无需手动填写。"},
                ],
            },
            "RE0": {
                "description": "RE0 资源站点使用网页账号密码登录；登录后可使用资源列表、每日签到和账号积分功能。",
                "browser_mode": True,
                "fields": [
                    {"key": "base_url", "label": "站点地址", "type": "url", "default": "https://re0.me", "placeholder": "https://re0.me", "help": "RE0 站点地址。"},
                    {"key": "username", "label": "账号 / 邮箱", "type": "text", "default": "", "placeholder": "账号 / 邮箱", "help": "RE0 网页登录账号。"},
                    {"key": "password", "label": "密码", "type": "password", "secret": True, "default": "", "placeholder": "密码", "help": "RE0 网页登录密码。"},
                ],
            },
            "颠影": {
                "description": "癫影使用邮箱和密码网页登录；站点地址可配置，资源列表、签到和解锁依赖登录状态。",
                "browser_mode": True,
                "fields": [
                    {"key": "base_url", "label": "站点地址", "type": "url", "default": "https://m.dian115.com", "placeholder": "https://m.dian115.com", "help": "默认为 https://m.dian115.com；站点更换域名时修改这里并重新登录。"},
                    {"key": "email", "label": "邮箱", "type": "text", "default": "", "placeholder": "癫影登录邮箱", "help": "癫影站内账号邮箱。"},
                    {"key": "password", "label": "密码", "type": "password", "secret": True, "default": "", "placeholder": "癫影登录密码", "help": "癫影站内登录密码。"},
                ],
            },
            "盘搜": {
                "description": "盘搜（开源项目 PanSou）聚合搜索实例地址；公开实例可能限流，推荐填写自建实例地址。",
                "browser_mode": False,
                "fields": [
                    {"key": "base_url", "label": "PanSou 实例地址", "type": "url", "default": "https://pansou.app", "placeholder": "https://pansou.app", "help": "公开实例常限流，自建实例可改成自己的地址。"},
                ],
            },
            "TG 频道": {
                "description": "抓取 Telegram 频道公开网页预览（t.me/s/频道）中的资源链接，无需 Telegram API；请求会走核心设置里的项目代理。",
                "browser_mode": False,
                "fields": [
                    {"key": "channels", "label": "频道列表", "type": "textarea", "default": "", "placeholder": "每行一个频道，例如 @channelname 或 channelname", "help": "每行填写一个公开频道；可以带 @，也可以直接填写频道名。网络无法直连 Telegram 时，请先在核心设置配置项目代理。"},
                ],
            },
        }

    @staticmethod
    def _subscription_provider_names() -> tuple[str, ...]:
        return ("观影", "不太灵影视", "RE0", "颠影", "盘搜", "TG 频道")

    @classmethod
    def _subscription_settings_defaults(cls) -> dict:
        definitions = cls._subscription_provider_definitions()
        providers = {}
        for name in cls._subscription_provider_names():
            providers[name] = {"enabled": False}
            for field in definitions[name]["fields"]:
                providers[name][field["key"]] = field.get("default", "")
        return {
            "providers": providers,
            "browser": {
                "executable_path": "",
                "cdp_url": "",
                "user_data_dir": "",
                "headless": True,
                "timeout": 60,
            },
        }

    @classmethod
    def _load_subscription_settings(cls, raw: str) -> dict:
        config = cls._subscription_settings_defaults()
        if not raw:
            return config
        try:
            stored = json.loads(raw)
        except (TypeError, json.JSONDecodeError):
            return config
        providers = stored.get("providers") if isinstance(stored, dict) else None
        if not isinstance(providers, dict):
            return config
        stored_browser = stored.get("browser")
        if isinstance(stored_browser, dict):
            for key in ("executable_path", "cdp_url", "user_data_dir"):
                if key in stored_browser:
                    config["browser"][key] = str(stored_browser.get(key) or "").strip()
            if "headless" in stored_browser:
                config["browser"]["headless"] = bool(stored_browser.get("headless"))
            try:
                timeout = int(stored_browser.get("timeout") or 60)
            except (TypeError, ValueError):
                timeout = 60
            config["browser"]["timeout"] = max(5, min(300, timeout))
        definitions = cls._subscription_provider_definitions()
        for name in cls._subscription_provider_names():
            item = providers.get(name)
            if not isinstance(item, dict):
                continue
            current = config["providers"][name]
            current["enabled"] = bool(item.get("enabled"))
            for field in definitions[name]["fields"]:
                key = field["key"]
                value = item.get(key)
                if value in (None, "") and key == "token":
                    value = item.get("api_key")
                if value is None:
                    continue
                if field["type"] == "checkbox":
                    current[key] = bool(value)
                else:
                    current[key] = str(value).strip()
            if name == "不太灵影视":
                # The access token is obtained by account login; it is not a user-facing field.
                for internal_key in ("token", "token_at"):
                    if item.get(internal_key):
                        current[internal_key] = str(item.get(internal_key))
            for internal_key in ("logged_in", "logged_in_at"):
                if item.get(internal_key):
                    current[internal_key] = item.get(internal_key)
        return config

    @staticmethod
    def _subscription_automation_defaults() -> dict:
        return {
            "check": {
                "enabled": False,
                "cron": "0 * * * *",
            },
            "filters": {
                "use_wash": True,
                "top_n": 0,
                "chinese_subs": False,
                "min_size_gb": 0.0,
                "max_size_gb": 0.0,
                "exclude_words": "CAM,TS,TC,HDTC,枪版,抢先版",
                "custom_priority": "简繁英,中文字幕,中字,简体中文,繁体中文,简中,繁中,双语字幕,中英双字",
            },
            "notify": {
                "events": ["new_resources", "new_subscription", "manual_transfer", "long_not_found"]
            },
            "transfer": {
                "auto_transfer": False,
                "auto_unlock": False,
                "max_unlock_points": 0,
            },
            "limits": {
                "max_subscriptions": 10,
                "max_resources": 50,
                "resource_delay_seconds": 5,
            },
        }

    @classmethod
    def _merge_subscription_automation(cls, base: object, override: object) -> dict:
        defaults = cls._subscription_automation_defaults()
        base = base if isinstance(base, dict) else {}
        override = override if isinstance(override, dict) else {}
        merged: dict = {}
        for section, fields in defaults.items():
            base_section = base.get(section) if isinstance(base.get(section), dict) else {}
            override_section = override.get(section) if isinstance(override.get(section), dict) else {}
            merged[section] = {}
            for key, default in fields.items():
                value = base_section.get(key, default)
                if key in override_section:
                    value = override_section[key]
                merged[section][key] = value
            if (
                section == "filters"
                and "use_wash" not in base_section
                and "use_wash" not in override_section
            ):
                merged[section]["use_wash"] = (
                    str(base_section.get("priority") or "") == "wash"
                )
        return merged

    @classmethod
    def _normalize_subscription_automation(cls, raw: object, *, strict: bool) -> dict:
        defaults = cls._subscription_automation_defaults()
        raw = raw if isinstance(raw, dict) else {}

        def section(name: str) -> dict:
            value = raw.get(name)
            return value if isinstance(value, dict) else {}

        check = section("check")
        filters = section("filters")
        notify = section("notify")
        transfer = section("transfer")
        limits = section("limits")
        d_check = defaults["check"]
        d_filters = defaults["filters"]
        d_notify = defaults["notify"]
        d_transfer = defaults["transfer"]
        d_limits = defaults["limits"]

        min_size = _automation_float(
            filters.get("min_size_gb", d_filters["min_size_gb"]),
            d_filters["min_size_gb"],
            0.0,
            1000.0,
            "单个视频大小下限",
            strict,
        )
        max_size = _automation_float(
            filters.get("max_size_gb", d_filters["max_size_gb"]),
            d_filters["max_size_gb"],
            0.0,
            1000.0,
            "单个视频大小上限",
            strict,
        )
        if min_size > 0 and max_size > 0 and min_size > max_size:
            if strict:
                raise ServiceError(
                    "单个视频大小下限不能大于上限", 400, "invalid_subscription_automation"
                )
            min_size = d_filters["min_size_gb"]
            max_size = d_filters["max_size_gb"]

        raw_events = notify.get("events", d_notify["events"])
        events: list[str] = []
        if not isinstance(raw_events, list):
            if strict:
                raise ServiceError("通知事件格式有误", 400, "invalid_subscription_automation")
            raw_events = []
        for event in raw_events:
            if not isinstance(event, str) or event not in SUBSCRIPTION_NOTIFY_EVENTS:
                if strict:
                    raise ServiceError("通知事件格式有误", 400, "invalid_subscription_automation")
                continue
            if event not in events:
                events.append(event)

        try:
            cron_expression = normalize_cron_expression(
                check.get("cron", d_check["cron"])
            )
        except CronError as exc:
            if strict:
                raise ServiceError(
                    str(exc), 400, "invalid_subscription_automation"
                ) from exc
            cron_expression = d_check["cron"]
        check_enabled = _automation_bool(
            check.get("enabled", d_check["enabled"]),
            d_check["enabled"],
            "定时检查开关",
            strict,
        )
        if check_enabled and not cron_expression:
            if strict:
                raise ServiceError(
                    "开启定时检查时需要填写 Cron 表达式",
                    400,
                    "invalid_subscription_automation",
                )

        return {
            "check": {
                "enabled": check_enabled,
                "cron": cron_expression,
            },
            "filters": {
                "use_wash": True,
                "top_n": _automation_int(
                    filters.get("top_n", d_filters["top_n"]),
                    d_filters["top_n"],
                    0,
                    100,
                    "只要命中前 N 条",
                    strict,
                ),
                "chinese_subs": False,
                "min_size_gb": min_size,
                "max_size_gb": max_size,
                "exclude_words": _automation_text(
                    filters.get("exclude_words", d_filters["exclude_words"]),
                    d_filters["exclude_words"],
                    500,
                    "排除词",
                    strict,
                ),
                "custom_priority": _automation_text(
                    filters.get("custom_priority", d_filters["custom_priority"]),
                    d_filters["custom_priority"],
                    500,
                    "自定义优先级",
                    strict,
                )
                or d_filters["custom_priority"],
            },
            "notify": {"events": events},
            "transfer": {
                "auto_transfer": _automation_bool(
                    transfer.get("auto_transfer", d_transfer["auto_transfer"]),
                    d_transfer["auto_transfer"],
                    "自动提交 115 开关",
                    strict,
                ),
                "auto_unlock": _automation_bool(
                    transfer.get("auto_unlock", d_transfer["auto_unlock"]),
                    d_transfer["auto_unlock"],
                    "自动解锁开关",
                    strict,
                ),
                "max_unlock_points": _automation_int(
                    transfer.get("max_unlock_points", d_transfer["max_unlock_points"]),
                    d_transfer["max_unlock_points"],
                    0,
                    1000,
                    "单条资源最多积分",
                    strict,
                ),
            },
            "limits": {
                "max_subscriptions": _automation_int(
                    limits.get("max_subscriptions", d_limits["max_subscriptions"]),
                    d_limits["max_subscriptions"],
                    1,
                    100,
                    "一轮最多检查订阅数",
                    strict,
                ),
                "max_resources": _automation_int(
                    limits.get("max_resources", d_limits["max_resources"]),
                    d_limits["max_resources"],
                    1,
                    500,
                    "一轮最多试资源数",
                    strict,
                ),
                "resource_delay_seconds": _automation_int(
                    limits.get("resource_delay_seconds", d_limits["resource_delay_seconds"]),
                    d_limits["resource_delay_seconds"],
                    0,
                    60,
                    "资源之间歇",
                    strict,
                ),
            },
        }

    def get_subscription_automation_settings(self) -> dict:
        with self.db() as conn:
            raw = _meta(conn).get("subscription_automation_settings", "")
        try:
            stored = json.loads(raw) if raw else {}
        except (TypeError, json.JSONDecodeError):
            stored = {}
        merged = self._merge_subscription_automation(stored, {})
        return self._normalize_subscription_automation(merged, strict=False)

    def update_subscription_automation_settings(self, payload: object) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("订阅设置参数格式有误", 400, "invalid_subscription_automation")
        for section in self._subscription_automation_defaults():
            if section in payload and not isinstance(payload[section], dict):
                raise ServiceError("订阅设置参数格式有误", 400, "invalid_subscription_automation")
        current = self.get_subscription_automation_settings()
        merged = self._merge_subscription_automation(current, payload)
        normalized = self._normalize_subscription_automation(merged, strict=True)
        with self.db() as conn:
            _set_meta(
                conn,
                "subscription_automation_settings",
                json.dumps(normalized, ensure_ascii=False),
            )
        return normalized

    def _notify_subscription(
        self, automation: dict, event: str, title: str, content: str
    ) -> None:
        events = ((automation or {}).get("notify") or {}).get("events") or []
        if event in events:
            self.notify_event(title, content)

    def _subscription_wash_strategy(self, media_type: str) -> dict | None:
        with self.db() as conn:
            config = self._load_organizer_config_files(
                _meta(conn).get("organizer_config", "")
            )
        wash_yaml = str((config.get("wash") or {}).get("yaml") or "")
        try:
            strategies = organizer.parse_wash_yaml(wash_yaml)
        except ValueError as exc:
            self.add_log(
                "订阅洗版策略解析失败，回退基础排序",
                "warning",
                "subscription",
                str(exc),
            )
            return None
        return subscription_rules.select_wash_strategy(
            strategies, media_type
        )

    def _load_subscription_states(self) -> dict:
        with self.db() as conn:
            raw = _meta(conn).get("subscription_check_states", "")
        try:
            stored = json.loads(raw) if raw else {}
        except (TypeError, json.JSONDecodeError):
            return {}
        return stored if isinstance(stored, dict) else {}

    def _mark_subscription_seen(self, subscription_id: str, urls: list[str]) -> None:
        if not subscription_id:
            return
        state = dict(self._load_subscription_states().get(subscription_id) or {})
        seen = [url for url in state.get("seen_urls") or [] if isinstance(url, str)]
        for value in urls:
            url = str(value or "").strip()
            if url and url not in seen:
                seen.append(url)
        state["seen_urls"] = seen[-200:]
        self._save_subscription_state(subscription_id, state)

    def _save_subscription_state(self, subscription_id: str, state: dict) -> None:
        with self.db() as conn:
            raw = _meta(conn).get("subscription_check_states", "")
            try:
                stored = json.loads(raw) if raw else {}
            except (TypeError, json.JSONDecodeError):
                stored = {}
            if not isinstance(stored, dict):
                stored = {}
            stored[subscription_id] = state
            _set_meta(
                conn,
                "subscription_check_states",
                json.dumps(stored, ensure_ascii=False),
            )

    def _source_health_defaults(self) -> dict[str, dict]:
        return {
            name: {
                "enabled": False,
                "cron": "0 4 * * *",
                "last_run_at": "",
                "last_attempt_at": 0.0,
                "last_ok": None,
                "last_status": "",
                "last_message": "",
                "failure_notified": False,
            }
            for name in self._subscription_provider_names()
        }

    def _load_source_health(self) -> dict[str, dict]:
        with self.db() as conn:
            raw = _meta(conn).get("subscription_source_health", "")
        try:
            stored = json.loads(raw) if raw else {}
        except (TypeError, json.JSONDecodeError):
            stored = {}
        if not isinstance(stored, dict):
            stored = {}
        result = self._source_health_defaults()
        for name, defaults in result.items():
            row = stored.get(name)
            if not isinstance(row, dict):
                continue
            state = dict(defaults)
            state["enabled"] = bool(row.get("enabled", defaults["enabled"]))
            state["cron"] = str(row.get("cron", defaults["cron"]) or "")
            state["last_run_at"] = str(row.get("last_run_at") or "")
            try:
                state["last_attempt_at"] = float(row.get("last_attempt_at") or 0.0)
            except (TypeError, ValueError):
                state["last_attempt_at"] = 0.0
            raw_ok = row.get("last_ok")
            state["last_ok"] = raw_ok if raw_ok in (True, False) else None
            state["last_status"] = str(row.get("last_status") or "")
            state["last_message"] = str(row.get("last_message") or "")
            state["failure_notified"] = bool(row.get("failure_notified", False))
            result[name] = state
        return result

    def _save_source_health(self, data: dict) -> None:
        with self.db() as conn:
            _set_meta(
                conn,
                "subscription_source_health",
                json.dumps(data, ensure_ascii=False),
            )

    def _source_health_cron_next_runs(self, expression: str) -> list[str]:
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

    def get_source_health(self) -> dict:
        sources = {}
        for name, state in self._load_source_health().items():
            sources[name] = {
                "enabled": bool(state["enabled"]),
                "cron": state["cron"],
                "cron_next_runs": self._source_health_cron_next_runs(state["cron"]),
                "last_run_at": state["last_run_at"],
                "last_ok": state["last_ok"],
                "last_status": state["last_status"],
                "last_message": state["last_message"],
            }
        return {"sources": sources}

    def update_source_health(self, payload: object) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("来源自检配置格式有误", 400, "invalid_source_health")
        source = str(payload.get("source") or "").strip()
        if source not in self._subscription_provider_names():
            raise ServiceError("未知的订阅来源", 400, "invalid_source_health_source")
        with self._source_health_state_lock:
            data = self._load_source_health()
            state = data[source]
            changed = False
            if "enabled" in payload:
                enabled = payload.get("enabled")
                if not isinstance(enabled, bool):
                    raise ServiceError("来源自检开关格式有误", 400, "invalid_source_health")
                if state["enabled"] != enabled:
                    state["enabled"] = enabled
                    changed = True
            if "cron" in payload:
                try:
                    cron = normalize_cron_expression(payload.get("cron"))
                except CronError as exc:
                    raise ServiceError(
                        f"来源自检 Cron 表达式格式有误：{exc}",
                        400,
                        "invalid_source_health_cron",
                    ) from exc
                if state["cron"] != cron:
                    state["cron"] = cron
                    changed = True
            if state["enabled"] and not state["cron"]:
                raise ServiceError("启用来源自检时 Cron 不能为空", 400, "invalid_source_health_cron")
            if changed:
                state["last_run_at"] = utc_now()
            self._save_source_health(data)
        return self.get_source_health()

    def _note_source_health_manual_success(self, name: str) -> None:
        if name not in self._subscription_provider_names():
            return
        with self._source_health_state_lock:
            data = self._load_source_health()
            state = data[name]
            state.update(
                {
                    "last_run_at": utc_now(),
                    "last_ok": True,
                    "last_status": "ok",
                    "last_message": "手动登录验证通过",
                    "failure_notified": False,
                }
            )
            self._save_source_health(data)

    def _source_health_failure_status(self, message: str) -> str:
        low = str(message or "").lower()
        markers = (
            "验证",
            "captcha",
            "turnstile",
            "cloudflare",
            "人机",
            "登录",
            "未配置",
            "需要",
            "token",
            "授权",
            "滑块",
            "401",
            "403",
        )
        return "warning" if any(marker in low for marker in markers) else "error"

    def _probe_source_health(self, name: str, provider: dict) -> dict:
        if name in {"盘搜", "TG 频道", "RE0", "颠影"}:
            try:
                result = self._test_subscription_provider_impl({"name": name})
            except Exception as exc:  # noqa: BLE001
                return {
                    "ok": False,
                    "status": self._source_health_failure_status(str(exc)),
                    "message": str(exc),
                }
            if result.get("ok"):
                return {
                    "ok": True,
                    "status": "ok",
                    "message": str(result.get("message") or "站点和登录状态正常"),
                }
            message = str(result.get("message") or "来源自检失败")
            return {
                "ok": False,
                "status": self._source_health_failure_status(message),
                "message": message,
            }
        if name == "观影":
            browser_config = self._guanying_browser_config()
            if not browser_config:
                return {
                    "ok": False,
                    "status": "warning",
                    "message": "缺少浏览器配置，无法自检",
                }
            base = str(provider.get("base_url") or "").rstrip("/")
            username = str(provider.get("username") or "")
            if not base:
                return {
                    "ok": False,
                    "status": "warning",
                    "message": "未配置观影站点地址",
                }
            session = self._load_guanying_browser_session(base, username)
            if not session:
                return {
                    "ok": False,
                    "status": "warning",
                    "message": "观影尚未保存浏览器会话，请手动登录",
                }
            lookup = guanying_browser_lookup(
                base,
                "测试",
                "",
                "",
                "",
                "",
                session,
                browser_config,
            )
            if lookup.get("session_expired"):
                return {
                    "ok": False,
                    "status": "warning",
                    "message": "观影登录状态已失效，请重新登录",
                }
            if not lookup.get("ok"):
                message = str(lookup.get("message") or "观影站点探测失败")
                return {
                    "ok": False,
                    "status": self._source_health_failure_status(message),
                    "message": message,
                }
            self._mark_provider_logged_in("观影")
            return {"ok": True, "status": "ok", "message": "观影站点和登录状态正常"}
        if name == "不太灵影视":
            token = str(provider.get("token") or "").strip()
            if not token:
                return {
                    "ok": False,
                    "status": "warning",
                    "message": "不太灵尚未保存登录 Token，请手动登录",
                }
            result = search_source("不太灵影视", provider, "测试")
            if str(result.get("status") or "") in {"ok", "empty"}:
                self._mark_provider_logged_in("不太灵影视")
                return {"ok": True, "status": "ok", "message": "不太灵站点和 Token 状态正常"}
            message = str(result.get("message") or "不太灵探测失败")
            return {
                "ok": False,
                "status": self._source_health_failure_status(message),
                "message": message,
            }
        return {"ok": False, "status": "error", "message": "未知来源"}

    def _source_health_due(self, now: datetime | None = None) -> list[str]:
        now_local = now or datetime.now().astimezone()
        if now_local.tzinfo is None:
            now_local = now_local.replace(tzinfo=datetime.now().astimezone().tzinfo)
        with self.db() as conn:
            raw = _meta(conn).get("subscription_provider_settings", "")
        config = self._load_subscription_settings(raw)
        health = self._load_source_health()
        due: list[str] = []
        missing_last_run: list[str] = []
        for name in self._subscription_provider_names():
            provider = config["providers"].get(name) or {}
            state = health[name]
            if not state.get("enabled") or not provider.get("enabled"):
                continue
            expression = str(state.get("cron") or "")
            if not expression:
                continue
            try:
                normalized = normalize_cron_expression(expression)
            except CronError:
                continue
            last = parse_utc(state.get("last_run_at"))
            if last is None:
                missing_last_run.append(name)
                continue
            try:
                runs = cron_next_runs(normalized, last.astimezone(), 1)
            except CronError:
                continue
            if runs and runs[0] <= now_local:
                due.append(name)
        if missing_last_run:
            with self._source_health_state_lock:
                data = self._load_source_health()
                for name in missing_last_run:
                    data[name]["last_run_at"] = utc_now()
                self._save_source_health(data)
        return due

    def _run_source_health_check(self, name: str) -> None:
        if name not in self._subscription_provider_names():
            return
        with self.db() as conn:
            raw = _meta(conn).get("subscription_provider_settings", "")
        config = self._load_subscription_settings(raw)
        provider = config["providers"].get(name) or {}
        state = self._load_source_health().get(name) or {}
        if not state.get("enabled") or not provider.get("enabled"):
            return
        lock = self._source_operation_locks.get(name)
        if lock is not None:
            lock.acquire()
        try:
            result = self._probe_source_health(name, provider)
        except Exception as exc:  # noqa: BLE001
            result = {
                "ok": False,
                "status": "error",
                "message": str(exc),
            }
        finally:
            if lock is not None:
                lock.release()
        ok = bool(result.get("ok"))
        status = str(result.get("status") or ("ok" if ok else "error"))
        message = str(result.get("message") or ("正常" if ok else "自检失败"))
        with self._source_health_state_lock:
            data = self._load_source_health()
            current = data[name]
            previous_ok = current.get("last_ok")
            was_notified = bool(current.get("failure_notified"))
            current.update(
                {
                    "last_run_at": utc_now(),
                    "last_attempt_at": time.time(),
                    "last_ok": ok,
                    "last_status": status,
                    "last_message": message,
                }
            )
            should_notify = (not ok) and (not was_notified)
            if ok:
                current["failure_notified"] = False
            elif should_notify:
                current["failure_notified"] = True
            self._save_source_health(data)
        if should_notify:
            self.add_log(
                f"来源自检异常：{name}",
                "warning" if status == "warning" else "error",
                "subscription",
                f"{message}\n请到 订阅设置 → 订阅源 手动处理。",
            )
            self.notify_event(
                f"来源自检异常：{name}",
                f"{message}\n请到 订阅设置 → 订阅源 手动处理。",
            )
        elif ok and previous_ok is False:
            self.add_log(
                f"来源自检恢复：{name}",
                "info",
                "subscription",
                message,
            )

    def _source_health_tick(self, now: datetime | None = None) -> None:
        if not self._source_health_lock.acquire(blocking=False):
            return
        try:
            due = self._source_health_due(now)
            if not due:
                self._source_health_lock.release()
                return
            name = due[0]
            started_at = utc_now()
            attempt_at = time.time()
            with self._source_health_state_lock:
                data = self._load_source_health()
                data[name]["last_run_at"] = started_at
                data[name]["last_attempt_at"] = attempt_at
                self._save_source_health(data)

            def worker(source_name: str = name) -> None:
                try:
                    self._run_source_health_check(source_name)
                finally:
                    self._source_health_lock.release()

            threading.Thread(
                target=worker,
                name="strmbank-source-health",
                daemon=True,
            ).start()
        except Exception:
            self._source_health_lock.release()
            raise

    def _check_subscription_once(
        self,
        subscription: dict,
        state: dict,
        automation: dict,
        now: datetime,
        limit_resources: int,
    ) -> tuple[dict, int]:
        state = dict(state or {})
        title = str(subscription.get("title") or "订阅")
        now_iso = now.isoformat()
        data = self.get_subscription_detail({"id": str(subscription.get("id") or "")})
        sources = data.get("sources") if isinstance(data, dict) else []
        source_list = (
            [source for source in sources if isinstance(source, dict)]
            if isinstance(sources, list)
            else []
        )
        searched = any(
            str(source.get("status") or "") in {"ok", "empty"}
            for source in source_list
        )
        if not searched:
            state["last_check_at"] = now_iso
            state["last_result"] = "error"
            state["last_message"] = "没有可用的资源来源：未启用或查询失败"
            self.add_log(
                f"订阅检查：{title}",
                "warning",
                "subscription",
                "没有可用的资源来源（未启用或查询失败）",
            )
            return state, 0
        raw_items: list[dict] = []
        for source in source_list:
            if str(source.get("status") or "") not in {"ok", "empty"}:
                continue
            for item in source.get("items") or []:
                if isinstance(item, dict):
                    raw_items.append(item)
        filters = automation.get("filters") or {}
        wash_strategy = None
        if filters.get("use_wash") is True or str(
            filters.get("priority") or ""
        ) == "wash":
            wash_strategy = self._subscription_wash_strategy(
                str(subscription.get("media_type") or "")
            )
        filtered = subscription_rules.filter_and_rank(
            raw_items,
            filters,
            wash_strategy=wash_strategy,
            subscription=subscription,
        )
        if str(subscription.get("media_type") or "").lower() == "tv":
            episode_markers = {
                str(value) for value in state.get("seen_episodes") or [] if str(value)
            }
            for item in filtered:
                if isinstance(item, dict):
                    episode_markers.update(
                        self._extract_tv_episode_markers(
                            f"{item.get('title') or ''} {item.get('name') or ''}"
                        )
                    )
            state["seen_episodes"] = sorted(episode_markers)
        limit = int(limit_resources or 0)
        seen = [url for url in state.get("seen_urls") or [] if isinstance(url, str)]
        new_items: list[dict] = []
        for item in filtered:
            url = str(item.get("url") or "")
            if not url or url in seen:
                continue
            new_items.append(item)
            if limit > 0 and len(new_items) >= limit:
                break
        state["last_check_at"] = now_iso
        transfer_settings = automation.get("transfer") or {}
        auto_transfer = bool(transfer_settings.get("auto_transfer"))
        extra_seen: list[str] = []
        attention: list[dict] = []
        if filtered:
            state["last_result"] = "ok"
            state["last_message"] = f"找到 {len(filtered)} 条资源"
            state["missing_since"] = ""
            state["notified_missing"] = False
            if new_items:
                if not auto_transfer:
                    top = "\n".join(
                        f"- {str(item.get('title') or '')[:80]}" for item in new_items[:5]
                    )
                    self.add_log(
                        f"订阅检查：{title}",
                        "info",
                        "subscription",
                        f"发现 {len(new_items)} 条新资源",
                    )
                    self._notify_subscription(
                        automation,
                        "new_resources",
                        f"订阅有新资源：{title}",
                        f"找到 {len(new_items)} 条新资源：\n{top}",
                    )
                elif not self.p115_cookies():
                    attention.extend(new_items)
                    self.add_log(
                        f"订阅检查：{title}",
                        "warning",
                        "subscription",
                        "115 未登录，跳过自动转存",
                    )
                else:
                    auto_unlock = bool(transfer_settings.get("auto_unlock"))
                    max_points = int(transfer_settings.get("max_unlock_points") or 0)
                    for item in new_items:
                        item_url = str(item.get("url") or "")
                        item_title = str(item.get("title") or "").strip()
                        clean_title = (
                            re.sub(r"\s*·\s*待解锁.*$", "", item_title).strip()
                            or item_title
                            or title
                        )
                        if item.get("needs_unlock"):
                            source = str(item.get("source") or "")
                            cost_raw = item.get("unlock_points")
                            try:
                                cost = int(cost_raw) if cost_raw is not None else None
                            except (TypeError, ValueError):
                                cost = None
                            if (
                                source not in {"RE0", "颠影"}
                                or not auto_unlock
                                or cost is None
                                or cost < 0
                                or (cost > 0 and cost > max_points)
                            ):
                                attention.append(item)
                                continue
                            try:
                                unlocked = self._unlock_item_from_source(source, item)
                            except ServiceError as exc:
                                self.add_log(
                                    f"订阅自动解锁失败：{title}",
                                    "warning",
                                    "subscription",
                                    f"{source}：{exc.message}",
                                )
                                attention.append(item)
                                continue
                            if not unlocked.get("ok"):
                                self.add_log(
                                    f"订阅自动解锁失败：{title}",
                                    "warning",
                                    "subscription",
                                    f"{source}：{unlocked.get('message') or '解锁失败'}",
                                )
                                attention.append(item)
                                continue
                            unlocked_url = str(unlocked.get("url") or "").strip()
                            if not unlocked_url:
                                attention.append(item)
                                continue
                            self.add_log(
                                f"{source} 自动解锁：{clean_title[:60]}",
                                "info",
                                "subscription",
                                "自动解锁后提交 115"
                                + (f"（约 {cost} 积分）" if cost else ""),
                            )
                            try:
                                self.submit_subscription_resource(
                                    {
                                        "url": unlocked_url,
                                        "password": str(item.get("password") or ""),
                                        "title": clean_title,
                                        "subscription_id": str(subscription.get("id") or ""),
                                    },
                                    mark_seen=False,
                                )
                            except ServiceError as exc:
                                self.add_log(
                                    f"订阅自动转存失败：{title}",
                                    "warning",
                                    "subscription",
                                    f"{source}：{exc.message}",
                                )
                                attention.append(item)
                                continue
                            extra_seen.append(unlocked_url)
                        else:
                            try:
                                self.submit_subscription_resource(
                                    {
                                        "url": item_url,
                                        "password": str(item.get("password") or ""),
                                        "title": clean_title,
                                        "subscription_id": str(subscription.get("id") or ""),
                                    },
                                    mark_seen=False,
                                )
                            except ServiceError as exc:
                                self.add_log(
                                    f"订阅自动转存失败：{title}",
                                    "warning",
                                    "subscription",
                                    exc.message,
                                )
                                attention.append(item)
                if auto_transfer:
                    if attention:
                        top = "\n".join(
                            f"- {str(item.get('title') or '')[:80]}"
                            for item in attention[:5]
                        )
                        submitted_count = len(new_items) - len(attention)
                        self.add_log(
                            f"订阅检查：{title}",
                            "warning",
                            "subscription",
                            f"自动转存 {submitted_count} 条，未处理 {len(attention)} 条",
                        )
                        self._notify_subscription(
                            automation,
                            "new_resources",
                            f"订阅有新资源：{title}",
                            f"有 {len(attention)} 条新资源未自动转存：\n{top}",
                        )
                    else:
                        self.add_log(
                            f"订阅检查：{title}",
                            "info",
                            "subscription",
                            f"自动转存 {len(new_items)} 条",
                        )
                seen.extend(str(item.get("url") or "") for item in new_items)
                seen.extend(extra_seen)
            state["seen_urls"] = seen[-200:]
        else:
            state["last_result"] = "empty"
            state["last_message"] = "没有找到资源"
            missing_since = parse_utc(state.get("missing_since"))
            if missing_since is None:
                state["missing_since"] = now_iso
                missing_since = now
            if (
                now - missing_since >= timedelta(days=7)
                and not state.get("notified_missing")
            ):
                state["notified_missing"] = True
                self.add_log(
                    f"订阅检查：{title}",
                    "warning",
                    "subscription",
                    "已经连续 7 天没有找到资源",
                )
                self._notify_subscription(
                    automation,
                    "long_not_found",
                    f"长期找不到：{title}",
                    "已经连续 7 天没有找到匹配资源。",
                )
        return state, len(new_items)

    def _subscription_check_round(self, automation: dict) -> None:
        if not self._subscription_check_lock.acquire(blocking=False):
            return
        try:
            now = datetime.now(timezone.utc)
            subscriptions = [
                item
                for item in (self.get_subscriptions().get("items") or [])
                if not item.get("completed")
            ]
            states = self._load_subscription_states()
            subscriptions.sort(
                key=lambda item: (
                    parse_utc(item.get("last_check_at"))
                    or datetime.min.replace(tzinfo=timezone.utc),
                    str(item.get("id") or ""),
                )
            )
            limits = (automation.get("limits") or {})
            max_subscriptions = int(limits.get("max_subscriptions") or 10)
            budget = int(limits.get("max_resources") or 50)
            delay = int(limits.get("resource_delay_seconds") or 0)
            batch = subscriptions[:max_subscriptions]
            for index, subscription in enumerate(batch):
                if budget <= 0:
                    break
                subscription_id = str(subscription.get("id") or "")
                try:
                    state, used = self._check_subscription_once(
                        subscription,
                        states.get(subscription_id) or {},
                        automation,
                        now,
                        budget,
                    )
                    budget -= used
                except Exception as exc:  # noqa: BLE001 - one failure must not stop the round
                    logger.exception("订阅自动检查失败：%s", subscription.get("title"))
                    state = dict(states.get(subscription_id) or {})
                    state.update(
                        {
                            "last_check_at": now.isoformat(),
                            "last_result": "error",
                            "last_message": str(exc)[:200],
                        }
                    )
                states[subscription_id] = state
                self._save_subscription_state(subscription_id, state)
                if delay > 0 and index < len(batch) - 1:
                    time.sleep(delay)
        finally:
            self._subscription_check_lock.release()

    def _claim_subscription_check_cron(self, now: datetime) -> bool:
        check = (
            self.get_subscription_automation_settings().get("check") or {}
        )
        if not check.get("enabled"):
            return False
        try:
            expression = normalize_cron_expression(check.get("cron"))
        except CronError:
            return False
        if not expression:
            return False
        local_now = now.astimezone()
        if not cron_matches(expression, local_now):
            return False
        minute_key = local_now.strftime("%Y-%m-%dT%H:%M")
        with self.db() as conn:
            if (
                _meta(conn).get("subscription_check_cron_last_run_at")
                == minute_key
            ):
                return False
            _set_meta(
                conn,
                "subscription_check_cron_last_run_at",
                minute_key,
            )
        return True

    def _subscription_check_tick(self, now: datetime | None = None) -> None:
        if self._subscription_check_lock.locked():
            return
        now = now or datetime.now().astimezone()
        if not self._claim_subscription_check_cron(now):
            return
        automation = self.get_subscription_automation_settings()
        threading.Thread(
            target=self._subscription_check_round,
            args=(automation,),
            name="strmbank-subscription-check",
            daemon=True,
        ).start()

    def get_subscription_settings(self) -> dict:
        with self.db() as conn:
            raw = _meta(conn).get("subscription_provider_settings", "")
            session_keys = ("guanying_browser_session", "re0_browser_session", "dian_browser_session")
            stored_sessions = {key: _meta(conn).get(key, "") for key in session_keys}
        config = self._load_subscription_settings(raw)
        definitions = self._subscription_provider_definitions()

        def has_session(key: str, base: str = "", username: str = "") -> bool:
            try:
                payload = json.loads(stored_sessions.get(key) or "{}")
            except Exception:  # noqa: BLE001
                return False
            if not isinstance(payload, dict) or not isinstance(payload.get("storage_state"), dict):
                return False
            if base and str(payload.get("base") or "").rstrip("/") != str(base).rstrip("/"):
                return False
            if username and str(payload.get("username") or "") not in {"", username}:
                return False
            return True

        providers = []
        for name in self._subscription_provider_names():
            item = config["providers"][name]
            fields = []
            for field in definitions[name]["fields"]:
                key = field["key"]
                secret = bool(field.get("secret"))
                value = item.get(key, field.get("default", ""))
                if not secret and not str(value or "").strip() and field.get("default"):
                    value = field["default"]
                fields.append(
                    {
                        "key": key,
                        "label": field.get("label", key),
                        "type": field.get("type", "text"),
                        "placeholder": field.get("placeholder", ""),
                        "help": field.get("help", ""),
                        "secret": secret,
                        "value": "" if secret else value,
                        "saved": bool(value) if secret else False,
                    }
                )
            logged_in = False
            saved_login = bool(item.get("logged_in"))
            if name == "观影":
                logged_in = saved_login and has_session(
                    "guanying_browser_session",
                    str(item.get("base_url") or "").rstrip("/"),
                    str(item.get("username") or ""),
                )
            elif name == "不太灵影视":
                logged_in = saved_login and bool(str(item.get("token") or "").strip())
            elif name == "RE0":
                logged_in = saved_login and has_session(
                    "re0_browser_session", str(item.get("base_url") or "https://re0.me").rstrip("/")
                )
            elif name == "颠影":
                logged_in = saved_login and has_session(
                    "dian_browser_session",
                    str(item.get("base_url") or "https://m.dian115.com").rstrip("/"),
                )
            elif name in {"盘搜", "TG 频道"}:
                logged_in = bool(item.get("logged_in"))
            providers.append(
                {
                    "name": name,
                    "enabled": bool(item.get("enabled")),
                    "logged_in": logged_in,
                    "description": definitions[name]["description"],
                    "browser_mode": bool(definitions[name].get("browser_mode")),
                    "fields": fields,
                }
            )
        return {"providers": providers, "browser": config["browser"]}

    @_subscription_settings_locked
    def update_subscription_settings(self, payload: object) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("订阅设置格式有误", 400, "invalid_subscription_settings")
        incoming = payload.get("providers")
        if not isinstance(incoming, dict):
            raise ServiceError("订阅设置缺少影视来源配置", 400, "invalid_subscription_settings")
        definitions = self._subscription_provider_definitions()
        with self.db() as conn:
            config = self._load_subscription_settings(
                _meta(conn).get("subscription_provider_settings", "")
            )
            incoming_browser = payload.get("browser")
            if isinstance(incoming_browser, dict):
                for key in ("executable_path", "cdp_url", "user_data_dir"):
                    if key in incoming_browser:
                        config["browser"][key] = str(incoming_browser.get(key) or "").strip()
                if "headless" in incoming_browser:
                    config["browser"]["headless"] = bool(incoming_browser.get("headless"))
                if "timeout" in incoming_browser:
                    try:
                        timeout = int(incoming_browser.get("timeout") or 60)
                    except (TypeError, ValueError) as exc:
                        raise ServiceError(
                            "浏览器超时时间需填写数字", 400, "invalid_browser_timeout"
                        ) from exc
                    config["browser"]["timeout"] = max(5, min(300, timeout))
            for name in self._subscription_provider_names():
                item = incoming.get(name)
                if not isinstance(item, dict):
                    continue
                if isinstance(item.get("fields"), dict):
                    item = {**item, **item["fields"]}
                current = config["providers"][name]
                if "enabled" in item:
                    current["enabled"] = bool(item.get("enabled"))
                credential_changed = False
                for field in definitions[name]["fields"]:
                    key = field["key"]
                    if field["type"] == "checkbox":
                        if key in item:
                            current[key] = bool(item.get(key))
                        continue
                    if key not in item and f"clear_{key}" not in item:
                        continue
                    if field.get("secret"):
                        if item.get(f"clear_{key}"):
                            if str(current.get(key) or ""):
                                credential_changed = True
                            current[key] = ""
                        elif str(item.get(key) or "").strip():
                            new_value = str(item.get(key)).strip()
                            if new_value != str(current.get(key) or ""):
                                credential_changed = True
                            current[key] = new_value
                    else:
                        new_value = str(item.get(key) or "").strip()
                        if new_value != str(current.get(key) or ""):
                            credential_changed = True
                        current[key] = new_value
                if credential_changed:
                    current["logged_in"] = False
                    current["logged_in_at"] = ""
                    if name == "不太灵影视":
                        current["token"] = ""
                    session_key = {
                        "观影": "guanying_browser_session",
                        "RE0": "re0_browser_session",
                        "颠影": "dian_browser_session",
                    }.get(name)
                    if session_key:
                        _set_meta(conn, session_key, "")
            _set_meta(
                conn,
                "subscription_provider_settings",
                json.dumps(config, ensure_ascii=False),
            )
        result = self.get_subscription_settings()
        enabled = [
            provider["name"]
            for provider in result.get("providers") or []
            if provider.get("enabled")
        ]
        self.add_log(
            "订阅设置已保存",
            "success",
            "subscription",
            "已启用来源：" + ("、".join(enabled) if enabled else "无"),
        )
        return result

    def check_subscription_browser(self) -> dict:
        with self.db() as conn:
            config = self._load_subscription_settings(
                _meta(conn).get("subscription_provider_settings", "")
            )
        browser = config.get("browser") or {}
        executable = str(browser.get("executable_path") or "").strip()
        cdp_url = str(browser.get("cdp_url") or "").strip()
        builtin = self.browser_runtime.installed_path()
        candidates = []
        if executable:
            candidates.append(executable)
        if builtin:
            candidates.append(builtin)
        for name in (
            "chrome",
            "google-chrome",
            "chromium",
            "chromium-browser",
            "msedge",
            "microsoft-edge",
        ):
            found = shutil.which(name)
            if found:
                candidates.append(found)
        detected = candidates[0] if candidates else ""
        available = bool(cdp_url or detected)
        if cdp_url:
            message = f"已配置浏览器调试地址：{cdp_url}"
        elif builtin and not executable:
            message = f"内置浏览器已就绪：{builtin}"
        elif detected:
            message = f"检测到浏览器：{detected}"
        else:
            message = "未检测到可用浏览器，请填写浏览器程序路径或 CDP 地址"
        return {
            "available": available,
            "executable": detected,
            "cdp_url": cdp_url,
            "headless": bool(browser.get("headless", True)),
            "timeout": int(browser.get("timeout") or 60),
            "message": message,
        }

    @staticmethod
    def subscription_browser_platform_error() -> str:
        return "内置浏览器当前仅提供 Linux x64 / arm64 版本"

    def get_subscription_browser_status(self) -> dict:
        return self.browser_runtime.status()

    def start_subscription_browser_download(self) -> dict:
        return self.browser_runtime.start_download()

    @_subscription_settings_locked
    def _save_builtin_browser_path(self, executable_path: str) -> None:
        if not executable_path:
            return
        with self.db() as conn:
            config = self._load_subscription_settings(
                _meta(conn).get("subscription_provider_settings", "")
            )
            if not str(config["browser"].get("executable_path") or "").strip():
                config["browser"]["executable_path"] = executable_path
                _set_meta(
                    conn,
                    "subscription_provider_settings",
                    json.dumps(config, ensure_ascii=False),
                )

    @staticmethod
    def _subscription_test_url(value: str) -> str:
        url = str(value or "").strip()
        if not url:
            return ""
        if not re.match(r"^https?://", url, flags=re.I):
            url = "https://" + url
        try:
            parsed = urllib.parse.urlsplit(url)
            hostname = (parsed.hostname or "").encode("idna").decode("ascii")
            if not hostname:
                return ""
            netloc = hostname + (f":{parsed.port}" if parsed.port else "")
            path = urllib.parse.quote(parsed.path or "/", safe="/%:@")
            query = urllib.parse.quote(parsed.query, safe="=&%:@/?+")
            return urllib.parse.urlunsplit(
                (parsed.scheme.lower(), netloc, path, query, "")
            ).rstrip("/")
        except Exception:  # noqa: BLE001
            return ""

    def test_subscription_provider(self, payload: object) -> dict:
        name = str(payload.get("name") or "未知来源") if isinstance(payload, dict) else "未知来源"
        lock = self._source_operation_locks.get(name)
        if lock is not None:
            lock.acquire()
        try:
            self.add_log(f"正在登录资源来源：{name}", "info", "subscription")
            try:
                result = self._test_subscription_provider_impl(payload)
            except Exception as exc:
                self.add_log(f"{name} 登录失败：{exc}", "error", "subscription", detail=str(exc))
                raise
            message = str(result.get("message") or "")
            if result.get("ok"):
                self.add_log(f"{name} 登录成功：{message}", "success", "subscription")
                self._note_source_health_manual_success(name)
            elif result.get("need_captcha"):
                self.add_log(f"{name} 等待手动完成验证", "warning", "subscription", detail=message)
            else:
                self.add_log(f"{name} 登录失败：{message}", "error", "subscription", detail=message)
            return result
        finally:
            if lock is not None:
                lock.release()

    def _test_subscription_provider_impl(self, payload: object) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("来源测试参数格式有误", 400, "invalid_subscription_test")
        name = str(payload.get("name") or "").strip()
        definitions = self._subscription_provider_definitions()
        if name not in definitions:
            raise ServiceError("未知的订阅来源", 400, "invalid_subscription_provider")
        incoming = payload.get("fields")
        if not isinstance(incoming, dict):
            incoming = {}
        with self.db() as conn:
            config = self._load_subscription_settings(
                _meta(conn).get("subscription_provider_settings", "")
            )
        current = config["providers"][name]
        for field in definitions[name]["fields"]:
            key = field["key"]
            if key not in incoming:
                continue
            if field["type"] == "checkbox":
                current[key] = bool(incoming.get(key))
            elif field.get("secret"):
                if str(incoming.get(key) or "").strip():
                    current[key] = str(incoming.get(key)).strip()
            else:
                current[key] = str(incoming.get(key) or "").strip()
        browser_config = config.get("browser") or {}
        incoming_browser = payload.get("browser")
        if isinstance(incoming_browser, dict):
            for key in ("executable_path", "cdp_url", "user_data_dir"):
                if key in incoming_browser:
                    browser_config[key] = str(incoming_browser.get(key) or "").strip()
            if "headless" in incoming_browser:
                browser_config["headless"] = bool(incoming_browser.get("headless"))
            try:
                browser_config["timeout"] = max(
                    5, min(300, int(incoming_browser.get("timeout") or browser_config.get("timeout") or 60))
                )
            except (TypeError, ValueError):
                pass

        proxy = ""
        if name == "TG 频道":
            try:
                proxy = str(self.get_settings().get("project_proxy") or "").strip()
            except Exception:  # noqa: BLE001
                proxy = ""

        if name == "观影":
            base = self._subscription_test_url(str(current.get("base_url") or ""))
            if not base:
                return {"ok": False, "message": "请先填写观影站点地址"}
            browser_config = self._guanying_browser_config()
            if browser_config:
                browser_result = guanying_browser_login_start(
                    base,
                    str(current.get("username") or ""),
                    str(current.get("password") or ""),
                    browser_config,
                )
                if browser_result.get("need_captcha"):
                    return self._store_guanying_browser_captcha(
                        browser_result,
                        base,
                        str(current.get("username") or ""),
                        str(current.get("password") or ""),
                    )
                if browser_result.get("ok") and browser_result.get("storage_state"):
                    self._save_guanying_browser_session(
                        base,
                        str(current.get("username") or ""),
                        browser_result.get("storage_state"),
                    )
                if browser_result.get("ok"):
                    self._save_provider_credentials(
                        "观影",
                        {
                            "base_url": base,
                            "username": current.get("username") or "",
                            "password": current.get("password") or "",
                        },
                    )
                return {
                    "ok": bool(browser_result.get("ok")),
                    "message": str(browser_result.get("message") or "观影登录失败"),
                }
            ok, message, opener = _guanying_login(
                base,
                str(current.get("username") or ""),
                str(current.get("password") or ""),
            )
            if ok:
                return {"ok": True, "message": message}
            captcha_result = self._create_guanying_captcha(
                base,
                str(current.get("username") or ""),
                str(current.get("password") or ""),
                opener=opener,
            )
            if captcha_result.get("need_captcha"):
                captcha_result["message"] = "请按顺序点击观影验证码图片，然后点击“验证并登录”"
                return captcha_result
            extra = str(captcha_result.get("message") or "").strip()
            return {"ok": False, "message": f"{message}；{extra}" if extra and extra != message else message}
        if name == "盘搜":
            base = str(current.get("base_url") or "https://pansou.app")
            result = search_pansou(base, "测试")
            if result["status"] in {"ok", "empty"}:
                self._mark_provider_logged_in("盘搜")
                return {"ok": True, "message": "PanSou 搜索接口可正常调用"}
            return {"ok": False, "message": result.get("message") or "PanSou 接口测试失败"}
        if name == "不太灵影视":
            username = str(current.get("username") or "").strip()
            password = str(current.get("password") or "").strip()
            if not username or not password:
                return {"ok": False, "message": "请填写不太灵影视账号和密码"}
            return self._start_mukaku_login(
                str(current.get("base_url") or "https://web5.mukaku.com"),
                username,
                password,
            )
        if name in {"RE0", "颠影"}:
            check_browser = self._guanying_browser_config()
            if not check_browser:
                return {
                    "ok": False,
                    "message": f"{name} 需要浏览器模拟，请先下载内置浏览器或填写浏览器程序路径 / CDP 地址",
                }
            if name == "RE0":
                base = str(current.get("base_url") or "https://re0.me").rstrip("/")
                result = re0_browser_operation(
                    base,
                    str(current.get("username") or ""),
                    str(current.get("password") or ""),
                    "",
                    "",
                    check_browser,
                    self._load_named_browser_session("re0_browser_session", base),
                )
                if result.get("ok") and result.get("storage_state"):
                    self._save_named_browser_session("re0_browser_session", result["storage_state"], base)
                if result.get("ok"):
                    self._save_provider_credentials(
                        "RE0",
                        {
                            "base_url": base,
                            "username": current.get("username") or "",
                            "password": current.get("password") or "",
                        },
                    )
                return {"ok": bool(result.get("ok")), "message": str(result.get("message") or "RE0 登录失败")}
            dian_base = self._subscription_test_url(str(current.get("base_url") or "https://m.dian115.com"))
            result = dian_browser_operation(
                str(current.get("email") or current.get("username") or ""),
                str(current.get("password") or ""),
                "",
                "",
                check_browser,
                self._load_named_browser_session("dian_browser_session", dian_base),
                base_url=dian_base,
            )
            if result.get("ok") and result.get("storage_state"):
                self._save_named_browser_session("dian_browser_session", result["storage_state"], dian_base)
            if result.get("ok"):
                self._save_provider_credentials(
                    "颠影",
                    {
                        "base_url": dian_base,
                        "email": current.get("email") or current.get("username") or "",
                        "password": current.get("password") or "",
                    },
                )
            return {"ok": bool(result.get("ok")), "message": str(result.get("message") or "颠影登录失败")}
        if name == "TG 频道":
            channels = [
                line.strip().lstrip("@")
                for line in str(current.get("channels") or "").splitlines()
                if line.strip()
            ]
            if not channels:
                return {"ok": False, "message": "请先填写至少一个 Telegram 公开频道"}
            url = f"https://t.me/s/{urllib.parse.quote(channels[0])}"
            label = f"频道 @{channels[0]}"
        elif name == "颠影":
            url = "https://m.dian115.com/"
            label = "颠影站点"
        else:
            base = current.get("base_url") or (definitions[name]["fields"][0].get("default") or "")
            url = self._subscription_test_url(base)
            label = name
            if not url:
                return {"ok": False, "message": f"请先填写{name}站点地址"}

        if name in {"RE0", "颠影"}:
            browser_ready = bool(browser_config.get("cdp_url"))
            if not browser_ready:
                executable = str(browser_config.get("executable_path") or "").strip()
                if executable or self.browser_runtime.installed_path():
                    browser_ready = True
            if not browser_ready:
                for candidate in (
                    browser_config.get("executable_path"),
                    self.browser_runtime.installed_path(),
                    shutil.which("google-chrome"),
                    shutil.which("chromium"),
                    shutil.which("chrome"),
                ):
                    if candidate:
                        browser_ready = True
                        break
            if not browser_ready:
                return {
                    "ok": False,
                    "message": f"{label}需要浏览器模拟，请先下载内置浏览器或填写浏览器程序路径 / CDP 地址",
                }

        try:
            request = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                    "Accept": "text/html,application/json,*/*",
                },
                method="GET",
            )
            open_fn = urllib.request.urlopen
            if name == "TG 频道" and proxy:
                open_fn = urllib.request.build_opener(
                    urllib.request.ProxyHandler({"http": proxy, "https": proxy})
                ).open
            with open_fn(request, timeout=8) as response:
                status = int(getattr(response, "status", 200) or 200)
                response.read(4096)
        except urllib.error.HTTPError as exc:
            if exc.code >= 500:
                return {"ok": False, "message": f"{label}站点返回 HTTP {exc.code}"}
            return {
                "ok": True,
                "message": f"{label}站点已响应（HTTP {exc.code}），可继续配置登录信息",
            }
        except Exception as exc:  # noqa: BLE001
            hint = (
                "；如当前网络无法直连 Telegram，请先在核心设置配置项目代理"
                if name == "TG 频道" and not proxy
                else ""
            )
            return {"ok": False, "message": f"{label}连接失败：{exc}{hint}"}
        if name in {"RE0", "颠影"}:
            message = f"{label}可访问，浏览器环境已就绪；登录状态将在浏览器模拟时验证"
        elif name == "TG 频道":
            message = f"{label}公开预览可访问"
        else:
            message = f"{label}站点可访问（HTTP {status}）"
        if name in {"盘搜", "TG 频道"}:
            self._mark_provider_logged_in(name)
        return {"ok": True, "message": message, "url": url, "status": status}

    def _ensure_guanying_browser_verified(self, opener, base: str) -> None:
        try:
            jar = next(
                handler.cookiejar
                for handler in opener.handlers
                if hasattr(handler, "cookiejar")
            )
        except (AttributeError, StopIteration):
            return
        values = getattr(jar, "_values", None)
        if not isinstance(values, dict) or values.get("browser_verified"):
            return
        with self.db() as conn:
            config = self._load_subscription_settings(
                _meta(conn).get("subscription_provider_settings", "")
            )
        browser_config = dict(config.get("browser") or {})
        executable = (
            str(browser_config.get("executable_path") or "").strip()
            or self.browser_runtime.installed_path()
        )
        cdp_url = str(browser_config.get("cdp_url") or "").strip()
        if not executable and not cdp_url:
            return
        if executable:
            browser_config["executable_path"] = executable
        result = fetch_guanying_browser_cookies(
            base, browser_config, GUANYING_USER_AGENT
        )
        if result.get("ok"):
            values.update(result.get("cookies") or {})

    def _guanying_browser_config(self) -> dict:
        try:
            with self.db() as conn:
                config = self._load_subscription_settings(
                    _meta(conn).get("subscription_provider_settings", "")
                )
        except Exception:  # noqa: BLE001
            return {}
        browser_config = dict(config.get("browser") or {})
        executable = (
            str(browser_config.get("executable_path") or "").strip()
            or self.browser_runtime.installed_path()
        )
        cdp_url = str(browser_config.get("cdp_url") or "").strip()
        if not executable and not cdp_url:
            return {}
        if executable:
            browser_config["executable_path"] = executable
        try:
            proxy = str(self.get_settings().get("project_proxy") or "").strip()
        except Exception:  # noqa: BLE001
            proxy = ""
        if proxy:
            browser_config["proxy"] = proxy
        return browser_config

    @_subscription_settings_locked
    def _save_guanying_browser_session(self, base: str, username: str, state: object) -> None:
        if not isinstance(state, dict) or not state.get("cookies"):
            return
        payload = {
            "base": str(base or "").rstrip("/"),
            "username": str(username or ""),
            "storage_state": state,
            "created_at": time.time(),
        }
        try:
            with self.db() as conn:
                _set_meta(conn, "guanying_browser_session", json.dumps(payload, ensure_ascii=False))
                raw_settings = _meta(conn).get("subscription_provider_settings", "")
                config = self._load_subscription_settings(raw_settings)
                provider = config["providers"].get("观影")
                if isinstance(provider, dict):
                    provider["base_url"] = payload["base"]
                    provider["username"] = payload["username"]
                    _set_meta(
                        conn,
                        "subscription_provider_settings",
                        json.dumps(config, ensure_ascii=False),
                    )
        except Exception:  # noqa: BLE001
            logger.debug("保留观影浏览器会话失败", exc_info=True)

    def _load_guanying_browser_session(self, base: str, username: str) -> dict:
        try:
            with self.db() as conn:
                raw = _meta(conn).get("guanying_browser_session", "")
            payload = json.loads(raw) if raw else {}
        except Exception:  # noqa: BLE001
            return {}
        if not isinstance(payload, dict):
            return {}
        if str(payload.get("base") or "").rstrip("/") != str(base or "").rstrip("/"):
            return {}
        if str(payload.get("username") or "") != str(username or ""):
            return {}
        if time.time() - float(payload.get("created_at") or 0) > 7 * 86400:
            return {}
        state = payload.get("storage_state")
        return state if isinstance(state, dict) and state.get("cookies") else {}

    @_subscription_settings_locked
    def _save_named_browser_session(self, key: str, state: object, base: str = "") -> None:
        if not isinstance(state, dict) or not state.get("cookies"):
            return
        try:
            with self.db() as conn:
                _set_meta(
                    conn,
                    key,
                    json.dumps({"base": str(base or "").rstrip("/"), "storage_state": state, "created_at": time.time()}, ensure_ascii=False),
                )
                if key in {"re0_browser_session", "dian_browser_session"}:
                    provider_name = "RE0" if key == "re0_browser_session" else "颠影"
                    config = self._load_subscription_settings(
                        _meta(conn).get("subscription_provider_settings", "")
                    )
                    provider = config["providers"].get(provider_name)
                    if isinstance(provider, dict) and base:
                        provider["base_url"] = str(base).rstrip("/")
                        _set_meta(
                            conn,
                            "subscription_provider_settings",
                            json.dumps(config, ensure_ascii=False),
                        )
        except Exception:  # noqa: BLE001
            logger.debug("保存浏览器会话失败：%s", key, exc_info=True)

    def _load_named_browser_session(self, key: str, base: str = "") -> dict:
        try:
            with self.db() as conn:
                raw = _meta(conn).get(key, "")
            payload = json.loads(raw) if raw else {}
        except Exception:  # noqa: BLE001
            return {}
        if not isinstance(payload, dict):
            return {}
        stored_base = str(payload.get("base") or "").rstrip("/")
        if base and stored_base and stored_base != str(base).rstrip("/"):
            return {}
        state = payload.get("storage_state")
        return state if isinstance(state, dict) and state.get("cookies") else {}

    def _guanying_provider_search(
        self,
        provider: dict,
        query: str,
        *,
        original_title: str = "",
        media_type: str = "",
        tmdb_id: str = "",
        year: str = "",
    ) -> dict:
        base = self._subscription_test_url(str(provider.get("base_url") or ""))
        username = str(provider.get("username") or "")
        browser_config = self._guanying_browser_config()
        if browser_config:
            state = self._load_guanying_browser_session(base, username)
            if not state:
                return {
                    "status": "error",
                    "message": "观影尚未完成浏览器登录，请点击测试连接并完成验证码登录",
                    "items": [],
                }
            if media_type in {"movie", "tv"} and tmdb_id:
                result = guanying_browser_lookup(
                    base, query, original_title, media_type, str(tmdb_id), str(year or ""), state, browser_config
                )
                if not result.get("ok"):
                    return {"status": "error", "message": str(result.get("message") or "观影查询失败"), "items": []}
                if not result.get("found"):
                    return {"status": "empty", "message": str(result.get("message") or "观影没有找到匹配影片"), "items": []}
                items = parse_guanying_detail_items(result.get("detail") or {}, str(result.get("base") or base))
                if not items:
                    return {"status": "empty", "message": "观影影片清单暂无资源", "items": []}
                return {"status": "ok", "message": f"找到 {len(items)} 条观影资源", "items": items}
            result = search_source("观影", provider, query)
            return result
        return search_source("观影", provider, query)

    def _mukaku_provider_search(
        self,
        provider: dict,
        query: str,
        *,
        original_title: str = "",
        media_type: str = "",
        tmdb_id: str = "",
        year: str = "",
    ) -> dict:
        browser_config = self._guanying_browser_config()
        if not browser_config:
            return search_source("不太灵影视", provider, query, browser_ready=False)
        token = str(provider.get("token") or "").strip()
        if not token:
            try:
                with self.db() as conn:
                    stored = self._load_subscription_settings(
                        _meta(conn).get("subscription_provider_settings", "")
                    )
                token = str((stored["providers"].get("不太灵影视") or {}).get("token") or "").strip()
            except Exception:  # noqa: BLE001
                token = ""
        result = mukaku_browser_lookup(
            str(provider.get("base_url") or "https://web5.mukaku.com"),
            query,
            original_title,
            media_type,
            str(tmdb_id or ""),
            str(year or ""),
            token,
            browser_config,
            self._load_named_browser_session("mukaku_browser_session", str(provider.get("base_url") or "")),
        )
        if not result.get("ok"):
            return {"status": "error", "message": str(result.get("message") or "不太灵查询失败"), "items": []}
        if result.get("storage_state"):
            self._save_named_browser_session(
                "mukaku_browser_session",
                result["storage_state"],
                str(provider.get("base_url") or "https://web5.mukaku.com"),
            )
        if not result.get("found"):
            return {"status": "empty", "message": str(result.get("message") or "不太灵没有找到匹配影片"), "items": []}
        items = []
        for row in result.get("items") or []:
            link = str(row.get("link") or "").strip()
            if not link:
                continue
            items.append({
                "title": str(row.get("seed_name") or link),
                "url": link,
                "type": _resource_type(link),
                "source": "不太灵影视",
                "password": str(row.get("code") or ""),
                "size": "",
                "date": "",
            })
        if not items:
            return {"status": "empty", "message": f"站内影片：{result.get('title') or ''}，没有读取到资源，确认 VIP Token 仍有效", "items": []}
        return {"status": "ok", "message": f"找到 {len(items)} 条不太灵影视资源", "items": items}

    def _store_guanying_browser_captcha(
        self, result: dict, base: str, username: str, password: str
    ) -> dict:
        captcha = dict(result.get("captcha") or {})
        captcha_id = secrets.token_urlsafe(18)
        now = time.time()
        with self._subscription_captcha_lock:
            for key in list(self._subscription_captcha_sessions):
                if now - self._subscription_captcha_sessions[key].get("created_at", 0) > 600:
                    self._subscription_captcha_sessions.pop(key, None)
            self._subscription_captcha_sessions[captcha_id] = {
                "mode": "browser",
                "storage_state": result.get("storage_state") or {},
                "base": base,
                "username": username,
                "password": password,
                "created_at": now,
                "image_width": int(captcha.get("width") or 350),
                "image_height": int(captcha.get("height") or 200),
            }
        captcha["id"] = captcha_id
        return {
            "ok": False,
            "need_captcha": True,
            "captcha": captcha,
            "message": str(result.get("message") or "请完成观影验证码"),
        }

    @_subscription_settings_locked
    def _save_mukaku_token(self, base: str, username: str, token: str) -> None:
        if not token:
            return
        with self.db() as conn:
            config = self._load_subscription_settings(
                _meta(conn).get("subscription_provider_settings", "")
            )
            provider = config["providers"]["不太灵影视"]
            provider["base_url"] = str(base or provider.get("base_url") or "https://web5.mukaku.com").rstrip("/")
            provider["username"] = str(username or "")
            provider["token"] = str(token)
            provider["token_at"] = utc_now()
            _set_meta(
                conn,
                "subscription_provider_settings",
                json.dumps(config, ensure_ascii=False),
            )

    @_subscription_settings_locked
    def _mark_provider_logged_in(self, name: str) -> None:
        try:
            with self.db() as conn:
                config = self._load_subscription_settings(
                    _meta(conn).get("subscription_provider_settings", "")
                )
                provider = config["providers"].get(name)
                if not isinstance(provider, dict):
                    return
                provider["logged_in"] = True
                provider["logged_in_at"] = utc_now()
                _set_meta(
                    conn,
                    "subscription_provider_settings",
                    json.dumps(config, ensure_ascii=False),
                )
        except Exception:  # noqa: BLE001
            logger.debug("记录来源登录状态失败：%s", name, exc_info=True)

    @_subscription_settings_locked
    def _save_provider_credentials(self, name: str, values: dict) -> None:
        definitions = self._subscription_provider_definitions()
        if name not in definitions:
            return
        try:
            with self.db() as conn:
                config = self._load_subscription_settings(
                    _meta(conn).get("subscription_provider_settings", "")
                )
                provider = config["providers"].get(name)
                if not isinstance(provider, dict):
                    return
                for field in definitions[name]["fields"]:
                    key = field["key"]
                    if field.get("type") == "checkbox" or key not in values:
                        continue
                    value = str(values.get(key) or "").strip()
                    if value:
                        provider[key] = value
                provider["logged_in"] = True
                provider["logged_in_at"] = utc_now()
                _set_meta(
                    conn,
                    "subscription_provider_settings",
                    json.dumps(config, ensure_ascii=False),
                )
        except Exception:  # noqa: BLE001
            logger.debug("保存来源登录凭据失败：%s", name, exc_info=True)

    def _start_mukaku_login(
        self,
        base: str,
        username: str,
        password: str,
        *,
        storage_state: dict | None = None,
    ) -> dict:
        if not username or not password:
            return {"ok": False, "message": "请填写不太灵影视账号和密码"}
        browser_config = self._guanying_browser_config()
        if not browser_config:
            return {"ok": False, "message": "不太灵影视登录需要浏览器，请先下载内置浏览器或填写浏览器程序路径"}
        result = mukaku_browser_get_captcha(base, browser_config, storage_state)
        if not result.get("ok"):
            return {"ok": False, "need_captcha": False, "message": str(result.get("message") or "获取不太灵图形验证码失败")}
        captcha_id = secrets.token_urlsafe(18)
        now = time.time()
        with self._subscription_captcha_lock:
            for key in list(self._subscription_captcha_sessions):
                if now - self._subscription_captcha_sessions[key].get("created_at", 0) > 600:
                    self._subscription_captcha_sessions.pop(key, None)
            self._subscription_captcha_sessions[captcha_id] = {
                "mode": "mukaku",
                "base": str(base or "https://web5.mukaku.com").rstrip("/"),
                "username": username,
                "password": password,
                "captcha_key": result.get("key") or "",
                "storage_state": result.get("storage_state") or {},
                "created_at": now,
            }
        return {
            "ok": False,
            "need_captcha": True,
            "message": "不太灵影视登录需要图形验证码，请输入验证码完成登录",
            "captcha": {
                "id": captcha_id,
                "type": "image",
                "image": result.get("image") or "",
                "title": "不太灵影视登录验证",
                "message": "请输入下方图形验证码",
            },
        }

    def _create_guanying_captcha(
        self,
        base: str,
        username: str,
        password: str,
        *,
        opener=None,
        captcha_id: str = "",
    ) -> dict:
        if opener is None:
            opener = _guanying_opener(base)
        self._ensure_guanying_browser_verified(opener, base)
        ok, captcha = _guanying_captcha_fetch(opener, base)
        if not ok:
            return {"ok": False, "need_captcha": False, "message": str(captcha)}
        captcha_id = captcha_id or secrets.token_urlsafe(18)
        now = time.time()
        with self._subscription_captcha_lock:
            for key in list(self._subscription_captcha_sessions):
                if now - self._subscription_captcha_sessions[key].get("created_at", 0) > 600:
                    self._subscription_captcha_sessions.pop(key, None)
            self._subscription_captcha_sessions[captcha_id] = {
                "opener": opener,
                "base": base,
                "username": username,
                "password": password,
                "created_at": now,
                "image_width": int(captcha.get("width") or 350),
                "image_height": int(captcha.get("height") or 200),
            }
        captcha = dict(captcha)
        captcha["id"] = captcha_id
        return {
            "ok": False,
            "need_captcha": True,
            "captcha": captcha,
            "message": "请输入观影验证码",
        }

    def _captcha_source_name(self, payload: object) -> str:
        captcha_id = str(payload.get("captcha_id") or "") if isinstance(payload, dict) else ""
        with self._subscription_captcha_lock:
            session = self._subscription_captcha_sessions.get(captcha_id)
        return "不太灵影视" if session and session.get("mode") == "mukaku" else "观影"

    def start_guanying_captcha(self, payload: object) -> dict:
        source = self._captcha_source_name(payload)
        with self._source_operation_locks[source]:
            return self._start_guanying_captcha_logged(payload, source)

    def _start_guanying_captcha_logged(self, payload: object, source: str) -> dict:
        try:
            result = self._start_guanying_captcha_impl(payload)
        except Exception as exc:
            self.add_log(f"刷新登录验证码失败：{exc}", "error", "subscription", detail=str(exc))
            raise
        if result.get("need_captcha"):
            self.add_log("已刷新登录验证码，等待手动完成验证", "info", "subscription")
        elif result.get("ok"):
            self.add_log(f"登录成功：{result.get('message') or '验证通过'}", "success", "subscription")
            self._note_source_health_manual_success(source)
        else:
            self.add_log(f"刷新登录验证码失败：{result.get('message') or '未知原因'}", "warning", "subscription")
        return result

    def _start_guanying_captcha_impl(self, payload: object) -> dict:
        if not isinstance(payload, dict):
            payload = {}
        existing_id = str(payload.get("captcha_id") or "").strip()
        with self._subscription_captcha_lock:
            existing = self._subscription_captcha_sessions.get(existing_id)
        if existing and existing.get("mode") == "mukaku":
            with self._subscription_captcha_lock:
                self._subscription_captcha_sessions.pop(existing_id, None)
            return self._start_mukaku_login(
                existing["base"], existing["username"], existing["password"]
            )
        incoming = payload.get("fields") if isinstance(payload.get("fields"), dict) else {}
        with self.db() as conn:
            config = self._load_subscription_settings(
                _meta(conn).get("subscription_provider_settings", "")
            )
        current = config["providers"].get("观影") or {}
        for key in ("base_url", "username", "password"):
            if key in incoming and str(incoming.get(key) or "").strip():
                if key == "password" or not str(current.get(key) or "").strip():
                    current[key] = str(incoming.get(key)).strip()
        base = self._subscription_test_url(str(current.get("base_url") or ""))
        if not base:
            return {"ok": False, "need_captcha": False, "message": "请先填写观影站点地址"}
        with self._subscription_captcha_lock:
            existing = self._subscription_captcha_sessions.get(existing_id)
        if existing and existing.get("base") == base:
            if existing.get("mode") == "browser":
                browser_config = self._guanying_browser_config()
                if browser_config:
                    refreshed = guanying_browser_login_start(
                        base, existing["username"], existing["password"], browser_config
                    )
                    with self._subscription_captcha_lock:
                        self._subscription_captcha_sessions.pop(existing_id, None)
                    if refreshed.get("need_captcha"):
                        return self._store_guanying_browser_captcha(
                            refreshed, base, existing["username"], existing["password"]
                        )
                    if refreshed.get("ok") and refreshed.get("storage_state"):
                        self._save_guanying_browser_session(base, existing["username"], refreshed.get("storage_state"))
                    if refreshed.get("ok"):
                        self._save_provider_credentials(
                            "观影",
                            {
                                "base_url": base,
                                "username": existing["username"],
                                "password": existing["password"],
                            },
                        )
                    return {"ok": bool(refreshed.get("ok")), "message": str(refreshed.get("message") or "观影登录失败")}
            return self._create_guanying_captcha(
                base,
                existing["username"],
                existing["password"],
                opener=existing["opener"],
                captcha_id=existing_id,
            )
        return self._create_guanying_captcha(
            base,
            str(current.get("username") or ""),
            str(current.get("password") or ""),
        )

    def verify_guanying_captcha(self, payload: object) -> dict:
        captcha_id = str(payload.get("captcha_id") or "") if isinstance(payload, dict) else ""
        with self._subscription_captcha_lock:
            session = self._subscription_captcha_sessions.get(captcha_id)
        label = (
            "不太灵影视"
            if session and session.get("mode") == "mukaku"
            else "观影"
        )
        with self._source_operation_locks[label]:
            return self._verify_guanying_captcha_logged(payload, label)

    def _verify_guanying_captcha_logged(self, payload: object, label: str) -> dict:
        self.add_log(f"正在验证 {label} 登录验证码", "info", "subscription")
        try:
            result = self._verify_guanying_captcha_impl(payload)
        except Exception as exc:
            self.add_log(f"{label} 验证码验证失败：{exc}", "error", "subscription", detail=str(exc))
            raise
        message = str(result.get("message") or "")
        if result.get("ok"):
            self.add_log(f"{label} 登录成功：{message}", "success", "subscription")
            self._note_source_health_manual_success(label)
        elif result.get("need_captcha"):
            self.add_log(f"{label} 验证码未通过：{message}", "warning", "subscription")
        else:
            self.add_log(f"{label} 验证码验证失败：{message}", "error", "subscription")
        return result

    def _verify_guanying_captcha_impl(self, payload: object) -> dict:
        if not isinstance(payload, dict):
            payload = {}
        captcha_id = str(payload.get("captcha_id") or "").strip()
        with self._subscription_captcha_lock:
            session = self._subscription_captcha_sessions.get(captcha_id)
        if not session or time.time() - session.get("created_at", 0) > 600:
            return {"ok": False, "need_captcha": False, "message": "验证码已过期，请重新点击测试连接获取验证码"}
        if session.get("mode") == "mukaku":
            code = str(payload.get("code") or payload.get("captcha_text") or "").strip()
            if not code:
                return {"ok": False, "need_captcha": True, "message": "请输入图形验证码"}
            browser_config = self._guanying_browser_config()
            with self._subscription_captcha_lock:
                self._subscription_captcha_sessions.pop(captcha_id, None)
            if not browser_config:
                return {"ok": False, "need_captcha": False, "message": "浏览器登录组件未就绪，请先下载内置浏览器"}
            result = mukaku_browser_login(
                session["base"],
                session["username"],
                session["password"],
                code,
                session.get("captcha_key") or "",
                browser_config,
                session.get("storage_state") or {},
            )
            if result.get("ok"):
                self._save_mukaku_token(session["base"], session["username"], str(result.get("token") or ""))
                self._save_provider_credentials(
                    "不太灵影视",
                    {
                        "base_url": session["base"],
                        "username": session["username"],
                        "password": session["password"],
                    },
                )
                return {"ok": True, "message": str(result.get("message") or "不太灵影视账号登录通过")}
            fresh = self._start_mukaku_login(session["base"], session["username"], session["password"])
            fresh["message"] = str(result.get("message") or "图形验证码校验未通过")
            if fresh.get("need_captcha"):
                fresh["captcha"]["message"] = fresh["message"]
            return fresh
        points = payload.get("points")
        if not isinstance(points, list) or not points:
            return {"ok": False, "need_captcha": True, "message": "请先点击验证码文字"}
        if session.get("mode") == "browser":
            browser_config = self._guanying_browser_config()
            if not browser_config:
                return {"ok": False, "need_captcha": False, "message": "浏览器登录组件未就绪，请先下载内置浏览器"}
            result = guanying_browser_verify_captcha(
                session["base"],
                session.get("storage_state") or {},
                session["username"],
                session["password"],
                points,
                browser_config,
            )
            if result.get("ok"):
                with self._subscription_captcha_lock:
                    self._subscription_captcha_sessions.pop(captcha_id, None)
                if result.get("storage_state"):
                    self._save_guanying_browser_session(
                        session["base"], session["username"], result.get("storage_state")
                    )
                self._save_provider_credentials(
                    "观影",
                    {
                        "base_url": session["base"],
                        "username": session["username"],
                        "password": session["password"],
                    },
                )
            return result
        # The site draws the image into a 350x200 canvas and validates the
        # click coordinates in that canvas coordinate space.
        info = _guanying_captcha_info(points)
        ok, message = _guanying_captcha_check(session["opener"], session["base"], info)
        if not ok:
            return {"ok": False, "need_captcha": True, "message": message}
        login_ok, login_message, _ = _guanying_login(
            session["base"],
            session["username"],
            session["password"],
            opener=session["opener"],
            code=info,
            allow_pow=False,
        )
        if login_ok:
            with self._subscription_captcha_lock:
                self._subscription_captcha_sessions.pop(captcha_id, None)
            return {"ok": True, "message": "观影账号登录通过"}
        return {"ok": False, "need_captcha": True, "message": login_message}

    @staticmethod
    def _checkin_meta_key(source: str) -> str:
        return "re0_checkin_config" if source == "re0" else "dian_checkin_config"

    def _load_checkin_config(self, source: str) -> dict:
        key = self._checkin_meta_key(source)
        try:
            with self.db() as conn:
                raw = _meta(conn).get(key, "")
            payload = json.loads(raw) if raw else {}
        except Exception:  # noqa: BLE001
            payload = {}
        base = {"enabled": False, "cron": "0 8 * * *", "mode": "normal", "last_done": "", "last_result": "", "last_result_at": ""}
        if isinstance(payload, dict):
            for name in base:
                if name in payload:
                    base[name] = payload[name]
            if not str(payload.get("cron") or "").strip():
                legacy_time = str(payload.get("time") or "").strip()
                match = re.fullmatch(r"([01]\d|2[0-3]):([0-5]\d)", legacy_time)
                if match:
                    base["cron"] = f"{int(match.group(2))} {int(match.group(1))} * * *"
        return base

    def _save_checkin_result(self, source: str, *, result: str, ok: bool, done_date: str = "") -> None:
        config = self._load_checkin_config(source)
        config["mode"] = "gamble" if config.get("mode") == "gamble" else "normal"
        config["last_result"] = str(result or "")
        config["last_result_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        if ok:
            config["last_done"] = done_date or datetime.now().strftime("%Y-%m-%d")
        with self.db() as conn:
            _set_meta(conn, self._checkin_meta_key(source), json.dumps(config, ensure_ascii=False))

    def _checkin_blocked(self, source: str) -> str:
        with self.db() as conn:
            config = self._load_subscription_settings(
                _meta(conn).get("subscription_provider_settings", "")
            )
        provider = config["providers"].get("RE0" if source == "re0" else "颠影") or {}
        if source == "re0":
            if not str(provider.get("username") or "") or not str(provider.get("password") or ""):
                return "未配置 RE0 账号和密码"
        elif not str(provider.get("email") or provider.get("username") or "") or not str(provider.get("password") or ""):
            return "未配置颠影账号和密码"
        if not self._guanying_browser_config():
            return "未找到可用浏览器，请确认内置浏览器已安装"
        return ""

    def get_source_checkins(self) -> dict:
        now = datetime.now()
        today = now.strftime("%Y-%m-%d")
        result = {}
        for source in ("re0", "dian"):
            config = self._load_checkin_config(source)
            result[source] = {
                **config,
                "done_today": config.get("last_done") == today,
                "cron": str(config.get("cron") or "0 8 * * *"),
                "cron_next_runs": self._checkin_cron_next_runs(
                    str(config.get("cron") or "")
                ),
                "mode": str(config.get("mode") or "normal"),
                "blocked": self._checkin_blocked(source),
            }
        return result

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

    def update_source_checkin(self, payload: object) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("签到设置格式有误", 400, "invalid_checkin_settings")
        source = str(payload.get("source") or "").strip()
        if source not in {"re0", "dian"}:
            raise ServiceError("未知的签到来源", 400, "invalid_checkin_source")
        config = self._load_checkin_config(source)
        if "enabled" in payload:
            config["enabled"] = bool(payload.get("enabled"))
        if "cron" not in payload and "time" in payload:
            raise ServiceError(
                "签到时间已改为 Cron 表达式，请刷新页面后重试",
                400,
                "invalid_checkin_cron",
            )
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
        if "mode" in payload:
            mode = str(payload.get("mode") or "normal").strip().lower()
            if source == "re0" and mode in {"normal", "gamble"}:
                config["mode"] = mode
            elif source == "dian" and mode == "normal":
                config["mode"] = "normal"
            else:
                raise ServiceError("签到方式有误", 400, "invalid_checkin_mode")
        with self.db() as conn:
            _set_meta(conn, self._checkin_meta_key(source), json.dumps(config, ensure_ascii=False))
        self._checkin_last_attempt[source] = 0.0
        return self.get_source_checkins()

    def _execute_checkin_locked(self, source: str, *, scheduled: bool = False) -> dict:
        checkin_config = self._load_checkin_config(source)
        label = "RE0" if source == "re0" else "癫影"
        mode_label = "（赌狗）" if source == "re0" and checkin_config.get("mode") == "gamble" else ""
        action = "赌狗签到" if source == "re0" and checkin_config.get("mode") == "gamble" else "签到"
        self.add_log(
            f"{label} 开始{action}（{'定时' if scheduled else '手动'}）",
            "info",
            "checkin",
        )
        try:
            blocked = self._checkin_blocked(source)
            if blocked:
                result = {"ok": False, "message": blocked}
            else:
                with self.db() as conn:
                    config = self._load_subscription_settings(
                        _meta(conn).get("subscription_provider_settings", "")
                    )
                provider = config["providers"].get("RE0" if source == "re0" else "颠影") or {}
                browser_config = self._guanying_browser_config()
                if source == "re0":
                    base = str(provider.get("base_url") or "https://re0.me").rstrip("/")
                    result = re0_browser_checkin(
                        base,
                        str(provider.get("username") or ""),
                        str(provider.get("password") or ""),
                        browser_config,
                        self._load_named_browser_session("re0_browser_session", base),
                        mode=str(checkin_config.get("mode") or "normal"),
                    )
                    if result.get("storage_state"):
                        self._save_named_browser_session("re0_browser_session", result["storage_state"], base)
                else:
                    dian_base = self._subscription_test_url(
                        str(provider.get("base_url") or "https://m.dian115.com")
                    )
                    result = dian_browser_checkin(
                        str(provider.get("email") or provider.get("username") or ""),
                        str(provider.get("password") or ""),
                        browser_config,
                        self._load_named_browser_session("dian_browser_session", dian_base),
                        base_url=dian_base,
                    )
                    if result.get("storage_state"):
                        self._save_named_browser_session("dian_browser_session", result["storage_state"], dian_base)
            ok = bool(result.get("ok"))
            message = str(result.get("message") or ("签到成功" if ok else "签到失败"))
            self._save_checkin_result(source, result=message, ok=ok)
            self.add_log(f"{label}签到{mode_label}：{message}", "success" if ok else "error", "checkin")
            if scheduled:
                self.notify_event(f"{label}签到{mode_label}{'成功' if ok else '失败'}", message)
            return {"ok": ok, "message": message}
        finally:
            pass

    def run_source_checkin(self, payload: object) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("签到参数格式有误", 400, "invalid_checkin_request")
        source = str(payload.get("source") or "").strip()
        if source not in {"re0", "dian"}:
            raise ServiceError("未知的签到来源", 400, "invalid_checkin_source")
        label = "RE0" if source == "re0" else "癫影"
        lock = self._checkin_locks[source]
        if not lock.acquire(blocking=False):
            self.add_log(f"{label} 正在执行登录/自检/查询，跳过本次手动签到", "warning", "checkin")
            return {"ok": False, "message": "该来源正在执行登录/自检/查询，请稍后再试"}
        try:
            return self._execute_checkin_locked(source, scheduled=False)
        finally:
            lock.release()

    def _scheduled_checkins_tick(self) -> None:
        now = datetime.now()
        today = now.strftime("%Y-%m-%d")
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

            def worker(src: str = source) -> None:
                try:
                    self._execute_checkin_locked(src, scheduled=True)
                finally:
                    self._checkin_locks[src].release()

            threading.Thread(target=worker, name=f"strmbank-checkin-{source}", daemon=True).start()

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

    def get_subscription_detail(self, payload: object) -> dict:
        if not isinstance(payload, dict):
            payload = {}
        subscription_id = str(payload.get("id") or "").strip()
        if not subscription_id:
            raise ServiceError("缺少订阅编号", 400, "invalid_subscription_id")
        items = self.get_subscriptions().get("items") or []
        subscription = next(
            (item for item in items if str(item.get("id") or "") == subscription_id),
            None,
        )
        if not subscription:
            title = str(payload.get("title") or "").strip()
            media_type = str(payload.get("media_type") or "").strip()
            tmdb_id = str(payload.get("tmdb_id") or "").strip()
            if not media_type and "-" in subscription_id:
                media_type, tmdb_id = subscription_id.split("-", 1)
            if not title and not tmdb_id:
                raise ServiceError("订阅条目不存在或已经取消订阅", 404, "subscription_not_found")
            subscription = {
                "id": subscription_id,
                "title": title,
                "original_title": str(payload.get("original_title") or "").strip(),
                "overview": str(payload.get("overview") or "").strip(),
                "year": str(payload.get("year") or "").strip(),
                "media_type": media_type,
                "tmdb_id": tmdb_id,
                "subscribed": False,
                "poster_url": str(payload.get("poster_url") or "").strip(),
            }
        with self.db() as conn:
            config = self._load_subscription_settings(
                _meta(conn).get("subscription_provider_settings", "")
            )
        query = str(subscription.get("title") or "").strip()
        original_title = str(subscription.get("original_title") or "").strip()
        media_type = str(subscription.get("media_type") or "").strip().lower()
        lookup_media_type = "movie" if media_type == "adult" else media_type
        tmdb_id = str(subscription.get("tmdb_id") or "").strip()
        year = str(subscription.get("year") or "").strip()
        definitions = self._subscription_provider_definitions()
        browser_config = config.get("browser") or {}
        browser_ready = bool(
            browser_config.get("cdp_url")
            or browser_config.get("executable_path")
            or self.browser_runtime.installed_path()
        )
        try:
            project_proxy = str(self.get_settings().get("project_proxy") or "").strip()
        except Exception:  # noqa: BLE001
            project_proxy = ""
        adult_sources = (
            self.get_adult_subscription_sources() if media_type == "adult" else None
        )

        def lookup(name: str) -> dict:
            if name == "Sukebei Nyaa":
                if not adult_sources or not adult_sources.get("nyaa_enabled"):
                    return {
                        "name": name,
                        "enabled": False,
                        "status": "disabled",
                        "message": "Sukebei Nyaa 订阅源尚未启用",
                        "items": [],
                    }
                result = search_sukebei_nyaa(
                    str(adult_sources.get("nyaa_base_url") or "https://sukebei.nyaa.si"),
                    query,
                    proxy=project_proxy,
                )
                return {
                    "name": name,
                    "enabled": True,
                    "status": result.get("status", "empty"),
                    "message": result.get("message", ""),
                    "items": result.get("items") or [],
                }
            provider = config["providers"].get(name) or {}
            if not provider.get("enabled"):
                return {
                    "name": name,
                    "enabled": False,
                    "status": "disabled",
                    "message": "该来源尚未启用",
                    "items": [],
                }
            if (
                media_type == "adult"
                and adult_sources is not None
                and not adult_sources.get("use_existing_sources", True)
            ):
                return {
                    "name": name,
                    "enabled": False,
                    "status": "disabled",
                    "message": "小姐姐订阅源设置中已关闭普通订阅源",
                    "items": [],
                }
            if name == "观影":
                with self._source_operation_locks["观影"]:
                    result = self._guanying_provider_search(
                        provider, query, original_title=original_title, media_type=lookup_media_type, tmdb_id=tmdb_id, year=year
                    )
            elif name == "不太灵影视":
                with self._source_operation_locks["不太灵影视"]:
                    result = self._mukaku_provider_search(
                        provider, query, original_title=original_title, media_type=lookup_media_type, tmdb_id=tmdb_id, year=year
                    )
            elif name in {"RE0", "颠影"}:
                browser_config = self._guanying_browser_config()
                if not browser_config:
                    result = {"status": "error", "message": f"{name} 需要内置浏览器，请先下载内置浏览器或填写程序路径", "items": []}
                elif name == "RE0":
                    base = str(provider.get("base_url") or "https://re0.me").rstrip("/")
                    with self._source_operation_locks[name]:
                        operation = re0_browser_operation(
                            base,
                            str(provider.get("username") or ""),
                            str(provider.get("password") or ""),
                            lookup_media_type,
                            tmdb_id,
                            browser_config,
                            self._load_named_browser_session("re0_browser_session", base),
                        )
                    if operation.get("ok") and operation.get("storage_state"):
                        self._save_named_browser_session("re0_browser_session", operation["storage_state"], base)
                    items = operation.get("items") or []
                    result = {
                        "status": "ok" if operation.get("ok") and items else ("empty" if operation.get("ok") else "error"),
                        "message": operation.get("message") or (f"找到 {len(items)} 条 RE0 资源" if operation.get("ok") else "RE0 查询失败"),
                        "items": items,
                    }
                else:
                    dian_base = self._subscription_test_url(
                        str(provider.get("base_url") or "https://m.dian115.com")
                    )
                    with self._source_operation_locks[name]:
                        operation = dian_browser_operation(
                            str(provider.get("email") or provider.get("username") or ""),
                            str(provider.get("password") or ""),
                            lookup_media_type,
                            tmdb_id,
                            browser_config,
                            self._load_named_browser_session("dian_browser_session", dian_base),
                            base_url=dian_base,
                        )
                    if operation.get("ok") and operation.get("storage_state"):
                        self._save_named_browser_session("dian_browser_session", operation["storage_state"], dian_base)
                    items = operation.get("items") or []
                    result = {
                        "status": "ok" if operation.get("ok") and items else ("empty" if operation.get("ok") else "error"),
                        "message": operation.get("message") or (f"找到 {len(items)} 条颠影资源" if operation.get("ok") else "颠影查询失败"),
                        "items": items,
                    }
            else:
                result = search_source(
                    name,
                    provider,
                    query,
                    browser_ready=browser_ready,
                    proxy=project_proxy,
                )
            return {
                "name": name,
                "enabled": True,
                "status": result.get("status", "empty"),
                "message": result.get("message", ""),
                "items": result.get("items") or [],
            }

        requested_source = str(payload.get("source") or "").strip()
        all_names = list(self._subscription_provider_names())
        if media_type == "adult" and adult_sources is not None:
            if not adult_sources.get("use_existing_sources", True):
                all_names = []
            if adult_sources.get("nyaa_enabled"):
                all_names.append("Sukebei Nyaa")
        names = [requested_source] if requested_source in all_names else all_names
        with ThreadPoolExecutor(max_workers=min(4, max(1, len(names)))) as pool:
            sources = list(pool.map(lookup, names))
        total = sum(len(source["items"]) for source in sources)
        failed = [source for source in sources if source.get("status") == "error"]
        if failed:
            self.add_log(
                f"影视详情查询部分失败：{query}" + (f"（{requested_source}）" if requested_source in all_names else ""),
                "warning",
                "subscription",
                "\n".join(
                    f"{source.get('name') or '未知来源'}：{source.get('message') or '查询失败'}"
                    for source in failed
                ),
            )
        else:
            self.add_log(
                f"影视详情查询完成：{query}"
                + (f"（{requested_source}）" if requested_source in all_names else "")
                + f"，共 {total} 条资源",
                "info",
                "subscription",
            )
        return {
            "subscription": subscription,
            "query": query,
            "total": total,
            "sources": sources,
        }

    def submit_subscription_resource(self, payload: object, *, mark_seen: bool = True) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("转存参数格式有误", 400, "invalid_resource_transfer")
        url = str(payload.get("url") or "").strip()
        password = str(payload.get("password") or "").strip()
        title = str(payload.get("title") or "").strip()
        if not url:
            raise ServiceError("缺少资源链接", 400, "resource_url_required")
        low = url.lower()
        if low.startswith("magnet:"):
            parsed = transfer.parse_transfer_message(url)
            if not parsed:
                raise ServiceError("磁力链接格式有误", 400, "invalid_magnet")
        elif low.startswith("ed2k:"):
            parsed = {
                "kind": "ed2k",
                "label": "ED2K 链接",
                "url": url,
                "share_code": "",
                "receive_code": "",
                "info_hash": "",
            }
        else:
            host = (urllib.parse.urlsplit(url).hostname or "").lower()
            is_115 = any(host == item or host.endswith("." + item) for item in ("115.com", "115cdn.com", "115vod.com", "anxia.com"))
            if not is_115:
                raise ServiceError("该资源不是 115 分享链接或磁力链接，请先到来源站解锁并获取链接", 400, "resource_not_transferable")
            text = url + (f" 提取码 {password}" if password and not transfer._extract_receive_code(url, url) else "")
            parsed = transfer.parse_transfer_message(text)
            if not parsed or parsed.get("kind") != "115_share":
                parts = [part for part in urllib.parse.urlsplit(url).path.split("/") if part]
                share_code = parts[1] if len(parts) >= 2 and parts[0] == "s" else ""
                if not share_code:
                    raise ServiceError("115 分享链接格式有误", 400, "invalid_115_share")
                parsed = {
                    "kind": "115_share",
                    "label": "115 分享链接",
                    "url": url,
                    "share_code": share_code,
                    "receive_code": password,
                    "info_hash": "",
                }
            elif password and not parsed.get("receive_code"):
                parsed["receive_code"] = password
        if not self.p115_cookies():
            raise ServiceError("请先登录 115 网盘，再进行转存或磁力下载", 409, "p115_not_logged_in")
        message = self.submit_transfer_link(parsed)
        self.add_log(
            f"影视资源已提交 115：{title[:60] or parsed.get('label') or '资源'}",
            "info",
            "subscription",
            f"{parsed.get('label') or parsed.get('kind')}：{url[:300]}",
        )
        subscription_id = str(payload.get("subscription_id") or "").strip()
        if subscription_id:
            subscription_ids = {
                str(item.get("id") or "")
                for item in (self.get_subscriptions().get("items") or [])
            }
            if subscription_id in subscription_ids:
                self._notify_subscription(
                    self.get_subscription_automation_settings(),
                    "manual_transfer",
                    f"已提交资源：{title[:60] or parsed.get('label') or '资源'}",
                    f"{parsed.get('label') or parsed.get('kind')}：{url[:300]}",
                )
                if mark_seen:
                    self._mark_subscription_seen(subscription_id, [url])
        return {"ok": True, "message": message, "kind": parsed.get("kind") or ""}

    def _unlock_item_from_source(self, source: str, payload: dict) -> dict:
        if source not in {"RE0", "颠影"}:
            raise ServiceError("只支持解锁 RE0 或 颠影 的锁定资源", 400, "invalid_unlock_source")
        with self._source_operation_locks[source]:
            return self._unlock_item_from_source_impl(source, payload)

    def _unlock_item_from_source_impl(self, source: str, payload: dict) -> dict:
        if source not in {"RE0", "颠影"}:
            raise ServiceError("只支持解锁 RE0 或 颠影 的锁定资源", 400, "invalid_unlock_source")
        with self.db() as conn:
            config = self._load_subscription_settings(
                _meta(conn).get("subscription_provider_settings", "")
            )
        provider = config["providers"].get(source) or {}
        if not provider.get("enabled"):
            raise ServiceError(f"{source} 来源未启用，请先在订阅源中启用", 400, "source_disabled")
        browser_config = self._guanying_browser_config()
        if not browser_config:
            raise ServiceError(f"{source} 解锁需要内置浏览器，请先下载内置浏览器或填写程序路径", 400, "browser_not_ready")
        if source == "RE0":
            base = str(provider.get("base_url") or "https://re0.me").rstrip("/")
            session_key = "re0_browser_session"
            result = re0_browser_unlock(
                base,
                str(provider.get("username") or ""),
                str(provider.get("password") or ""),
                str(payload.get("url") or ""),
                browser_config,
                self._load_named_browser_session(session_key, base),
            )
        else:
            base = str(provider.get("base_url") or "https://m.dian115.com").rstrip("/")
            session_key = "dian_browser_session"
            result = dian_browser_unlock(
                base,
                str(provider.get("email") or provider.get("username") or ""),
                str(provider.get("password") or ""),
                str(payload.get("unlock_key") or ""),
                payload.get("unlock_id"),
                browser_config,
                self._load_named_browser_session(session_key, base),
            )
        if result.get("storage_state"):
            self._save_named_browser_session(session_key, result["storage_state"], base)
        return result

    def unlock_subscription_resource(self, payload: object) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("解锁参数格式有误", 400, "invalid_unlock_request")
        source = str(payload.get("source") or "").strip()
        if source not in {"RE0", "颠影"}:
            raise ServiceError("只支持解锁 RE0 或 颠影 的锁定资源", 400, "invalid_unlock_source")
        if not self.p115_cookies():
            raise ServiceError("请先登录 115 网盘，再进行解锁并转存", 409, "p115_not_logged_in")
        title = str(payload.get("title") or "").strip()
        clean_title = re.sub(r"\s*·\s*待解锁.*$", "", title).strip() or title or "资源"
        subscription_id = str(payload.get("subscription_id") or "").strip()
        result = self._unlock_item_from_source(source, payload)
        if not result.get("ok"):
            raise ServiceError(
                str(result.get("message") or f"{source} 解锁失败"), 400, "source_unlock_failed"
            )
        unlocked_url = str(result.get("url") or "").strip()
        if not unlocked_url:
            raise ServiceError(f"{source} 解锁成功但没有拿到可用链接", 502, "source_unlock_no_url")
        if subscription_id:
            self._mark_subscription_seen(subscription_id, [str(payload.get("url") or "")])
        points = str(payload.get("unlock_points") or "").strip()
        self.add_log(
            f"{source} 资源解锁成功：{clean_title[:60]}",
            "info",
            "subscription",
            "解锁后提交 115" + (f"（约 {points} 积分）" if points and points != "0" else ""),
        )
        try:
            submitted = self.submit_subscription_resource(
                {
                    "url": unlocked_url,
                    "password": str(payload.get("password") or ""),
                    "title": clean_title,
                    "subscription_id": subscription_id,
                }
            )
        except ServiceError as exc:
            self.add_log(
                f"{source} 资源已解锁但提交 115 失败：{clean_title[:60]}",
                "error",
                "subscription",
                exc.message,
            )
            raise ServiceError(
                f"解锁成功，但提交 115 失败：{exc.message}", exc.status, exc.code
            ) from exc
        message = str(submitted.get("message") or "已提交 115").strip()
        return {
            "ok": True,
            "message": f"解锁并提交成功：{message}",
            "url": unlocked_url,
            "kind": submitted.get("kind") or "",
        }

    def discover_subscriptions(self, payload: object) -> dict:
        if not isinstance(payload, dict):
            payload = {}
        media_type = str(payload.get("media_type") or "all").strip().lower()
        if media_type not in {"all", "movie", "tv"}:
            media_type = "all"
        genre = str(payload.get("genre") or "").strip().lower()
        country = str(payload.get("country") or "").strip().upper()
        year = str(payload.get("year") or "").strip()
        original_language = str(payload.get("language") or "").strip().lower()
        if genre and genre != genre.lower():
            genre = genre.lower()
        if country in {"OVERSEAS", "WEST", "ASIA"}:
            country = country.lower()
        sort = str(payload.get("sort") or "popularity").strip().lower()
        settings, language, proxy, image_base = self._subscription_tmdb_context()
        genre_map = {
            "action": {"movie": "28", "tv": "10759"},
            "adventure": {"movie": "12", "tv": "10759"},
            "animation": {"movie": "16", "tv": "16"},
            "comedy": {"movie": "35", "tv": "35"},
            "crime": {"movie": "80", "tv": "80"},
            "documentary": {"movie": "99", "tv": "99"},
            "drama": {"movie": "18", "tv": "18"},
            "family": {"movie": "10751", "tv": "10751"},
            "fantasy": {"movie": "14", "tv": "10765"},
            "history": {"movie": "36", "tv": ""},
            "horror": {"movie": "27", "tv": ""},
            "mystery": {"movie": "9648", "tv": "9648"},
            "romance": {"movie": "10749", "tv": ""},
            "scifi": {"movie": "878", "tv": "10765"},
            "thriller": {"movie": "53", "tv": ""},
            "war": {"movie": "10752", "tv": "10768"},
            "music": {"movie": "10402", "tv": ""},
            "western": {"movie": "37", "tv": "37"},
            "kids": {"movie": "", "tv": "10762"},
            "reality": {"movie": "", "tv": "10764"},
            "talk": {"movie": "", "tv": "10767"},
            "soap": {"movie": "", "tv": "10766"},
            "news": {"movie": "", "tv": "10763"},
        }
        country_groups = {
            "overseas": ["US", "GB", "FR", "DE", "IT", "ES", "CA", "AU", "RU", "IN", "TH", "KR", "JP", "BR", "SE"],
            "west": ["US", "GB", "FR", "DE", "IT", "ES", "CA", "AU", "SE"],
            "asia": ["CN", "HK", "TW", "JP", "KR", "IN", "TH"],
        }
        sort_map = {
            "popularity": {
                "movie": "popularity.desc",
                "tv": "popularity.desc",
            },
            "rating": {
                "movie": "vote_average.desc",
                "tv": "vote_average.desc",
            },
            "newest": {
                "movie": "primary_release_date.desc",
                "tv": "first_air_date.desc",
            },
        }
        if sort not in sort_map:
            sort = "popularity"
        try:
            page = int(payload.get("page") or 1)
        except (TypeError, ValueError):
            page = 1
        page = max(1, min(page, 500))
        wanted_types = ["movie", "tv"] if media_type == "all" else [media_type]
        combined: list[dict] = []
        max_pages = 1
        total_available = 0
        for item_type in wanted_types:
            params: dict[str, Any] = {
                "language": language,
                "include_adult": "false",
                "page": page,
                "sort_by": sort_map[sort][item_type],
            }
            if sort == "rating":
                params["vote_count.gte"] = 50
            genre_id = genre_map.get(genre, {}).get(item_type, "") if genre else ""
            if genre and not genre_id:
                continue
            if genre_id:
                params["with_genres"] = genre_id
            if original_language and re.fullmatch(r"[a-z]{2,3}", original_language):
                params["with_original_language"] = original_language
            if country:
                params["with_origin_country"] = ",".join(country_groups.get(country, [country]))
            if year:
                if re.fullmatch(r"(?:19|20)\d{2}-(?:19|20)\d{2}", year):
                    start, end = year.split("-", 1)
                    if item_type == "movie":
                        params["primary_release_date.gte"] = f"{start}-01-01"
                        params["primary_release_date.lte"] = f"{end}-12-31"
                    else:
                        params["first_air_date.gte"] = f"{start}-01-01"
                        params["first_air_date.lte"] = f"{end}-12-31"
                elif re.fullmatch(r"(?:19|20)\d{2}", year):
                    params[
                        "primary_release_year" if item_type == "movie" else "first_air_date_year"
                    ] = year
            try:
                data = organizer._tmdb_request(
                    f"/discover/{item_type}", params, settings, proxy
                )
            except organizer.OrganizerError as exc:
                raise ServiceError(
                    f"TMDB 分类筛选失败：{exc}",
                    502,
                    "tmdb_discover_failed",
                ) from exc
            try:
                max_pages = max(max_pages, int(data.get("total_pages") or 1))
            except (TypeError, ValueError):
                pass
            try:
                total_available += max(0, int(data.get("total_results") or 0))
            except (TypeError, ValueError):
                pass
            for raw in data.get("results") or []:
                normalized = self._subscription_item_payload(raw, item_type, image_base)
                if normalized:
                    combined.append(normalized)
        if sort == "rating":
            combined.sort(key=lambda item: item.get("rating") or 0, reverse=True)
        elif sort == "newest":
            combined.sort(key=lambda item: item.get("year") or "", reverse=True)
        else:
            combined.sort(key=lambda item: item.get("popularity") or 0, reverse=True)
        return {
            "results": combined,
            "total": len(combined),
            "total_available": total_available,
            "page": page,
            "total_pages": min(max_pages, 500),
            "has_more": page < min(max_pages, 500),
            "media_type": media_type,
            "filters": {
                "genre": genre,
                "country": country,
                "year": year,
                "sort": sort,
            },
        }

    @staticmethod
    def _extract_tv_episode_markers(text: object) -> list[str]:
        source = str(text or "")
        if not source:
            return []
        markers: set[str] = set()
        for match in re.finditer(
            r"(?i)(?<![a-z0-9])s(\d{1,2})[ ._-]?e(\d{1,3})(?:\s*(?:-|~|—|–|至)\s*e?(\d{1,3}))?",
            source,
        ):
            season = int(match.group(1))
            start = int(match.group(2))
            end = int(match.group(3) or start)
            if season < 0 or season > 50 or start < 1 or end < start or end > 500:
                continue
            for episode in range(start, end + 1):
                markers.add(f"S{season:02d}E{episode:02d}")
        seasons = [int(value) for value in re.findall(r"第\s*(\d{1,2})\s*季", source)]
        season_numbers = seasons or [1]
        episodes = [int(value) for value in re.findall(r"第\s*(\d{1,4})\s*集", source)]
        full_counts = [int(value) for value in re.findall(r"(?:全|共)\s*(\d{1,4})\s*集", source)]
        full_counts.extend(int(value) for value in re.findall(r"(\d{1,4})\s*集全", source))
        for season in season_numbers:
            if season < 0 or season > 50:
                continue
            for episode in episodes:
                if 1 <= episode <= 500:
                    markers.add(f"S{season:02d}E{episode:02d}")
            for count in full_counts:
                for episode in range(1, min(count, 500) + 1):
                    markers.add(f"S{season:02d}E{episode:02d}")
        return sorted(markers)

    @staticmethod
    def _subscription_progress(
        media_type: str, state: dict, check_enabled: bool
    ) -> dict:
        last_check_at = str(state.get("last_check_at") or "")
        last_result = str(state.get("last_result") or "")
        if last_check_at and last_result == "error":
            status, label, tone = "error", "检查异常", "red"
        elif last_check_at and last_result == "empty":
            status, label, tone = "empty", "暂未找到资源", "amber"
        elif last_check_at and last_result == "ok":
            status = "tracking"
            if check_enabled:
                label = "追更中" if media_type == "tv" else "资源监控中"
            else:
                label = "已有资源"
            tone = "green"
        elif not check_enabled:
            status, label, tone = "paused", "自动检查未启用", "muted"
        elif not last_check_at:
            status, label, tone = "waiting", "等待首次检查", "amber"
        else:
            status, label, tone = "idle", "等待检查", "muted"
        seen_episodes = sorted(
            {str(value) for value in state.get("seen_episodes") or [] if str(value)}
        )
        seasons: dict[int, list[int]] = {}
        for marker in seen_episodes:
            match = re.fullmatch(r"S(\d{1,2})E(\d{1,3})", marker)
            if not match:
                continue
            seasons.setdefault(int(match.group(1)), []).append(int(match.group(2)))
        season_rows = [
            {
                "season": season,
                "episodes": [
                    {"episode": episode, "label": f"S{season:02d}E{episode:02d}"}
                    for episode in sorted(set(values))
                ],
            }
            for season, values in sorted(seasons.items())
        ]
        latest = ""
        if seen_episodes:
            latest = max(
                (
                    (int(match.group(1)), int(match.group(2)), value)
                    for value in seen_episodes
                    if (match := re.fullmatch(r"S(\d{1,2})E(\d{1,3})", value))
                ),
                default=(0, 0, ""),
            )[2]
        return {
            "status": status,
            "status_label": label,
            "tone": tone,
            "check_enabled": check_enabled,
            "episode_count": len(seen_episodes),
            "episodes": seen_episodes,
            "latest": latest,
            "seasons": season_rows,
            "last_check_at": last_check_at,
            "last_check_result": last_result,
            "last_check_message": str(state.get("last_message") or ""),
        }

    def get_subscriptions(self) -> dict:
        with self.db() as conn:
            raw = _meta(conn).get("media_subscriptions", "[]")
        try:
            stored = json.loads(raw)
        except (TypeError, json.JSONDecodeError):
            stored = []
        states = self._load_subscription_states()
        automation = self.get_subscription_automation_settings()
        check_enabled = bool((automation.get("check") or {}).get("enabled"))
        items: list[dict] = []
        if isinstance(stored, list):
            for item in stored:
                if not isinstance(item, dict):
                    continue
                tmdb_id = str(item.get("tmdb_id") or "").strip()
                media_type = str(item.get("media_type") or "movie").strip().lower()
                title = str(item.get("title") or "").strip()
                adult_code = str(item.get("code") or tmdb_id or "").strip()
                if media_type == "adult":
                    if not adult_code or not title:
                        continue
                elif not tmdb_id or media_type not in {"movie", "tv"} or not title:
                    continue
                adult_id = "adult-" + re.sub(
                    r"[^a-z0-9]+", "-", adult_code.lower()
                ).strip("-")
                subscription_id = str(item.get("id") or "").strip() or (
                    adult_id if media_type == "adult" else f"{media_type}-{tmdb_id}"
                )
                state = states.get(subscription_id) or {}
                items.append(
                    {
                        "id": subscription_id,
                        "tmdb_id": tmdb_id,
                        "media_type": media_type,
                        "title": title,
                        "original_title": str(item.get("original_title") or "").strip(),
                        "year": str(item.get("year") or "").strip(),
                        "overview": str(item.get("overview") or "").strip(),
                        "poster_url": str(item.get("poster_url") or "").strip(),
                        "subscribed_at": str(item.get("subscribed_at") or "").strip(),
                        "completed": bool(item.get("completed")),
                        "completed_at": str(item.get("completed_at") or "").strip(),
                        "code": adult_code if media_type == "adult" else "",
                        "actress": str(item.get("actress") or "").strip(),
                        "studio": str(item.get("studio") or "").strip(),
                        "release_date": str(item.get("release_date") or "").strip(),
                        "series": str(item.get("series") or "").strip(),
                        "genres": [
                            str(value)
                            for value in (item.get("genres") or [])
                            if str(value).strip()
                        ]
                        if isinstance(item.get("genres"), list)
                        else [],
                        "last_check_at": str(state.get("last_check_at") or ""),
                        "last_check_result": str(state.get("last_result") or ""),
                        "last_check_message": str(state.get("last_message") or ""),
                        "progress": self._subscription_progress(
                            media_type, state, check_enabled
                        ),
                    }
                )
        settings = self.get_settings()
        return {
            "items": items,
            "total": len(items),
            "tmdb_configured": bool(str(settings.get("tmdb_api_key") or "").strip()),
            "automation": automation,
            "adult_sources": self.get_adult_subscription_sources(),
        }

    def check_subscription_now(self, payload: object) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("订阅检查参数格式有误", 400, "invalid_subscription_check")
        subscription_id = str(payload.get("id") or "").strip()
        if not subscription_id:
            raise ServiceError("缺少订阅编号", 400, "invalid_subscription_id")
        item = next(
            (
                row
                for row in self.get_subscriptions().get("items") or []
                if str(row.get("id") or "") == subscription_id
            ),
            None,
        )
        if not item:
            raise ServiceError("订阅不存在或已经取消", 404, "subscription_not_found")
        if not self._subscription_check_lock.acquire(blocking=False):
            raise ServiceError("已有订阅检查正在运行，请稍后再试", 409, "subscription_check_busy")
        try:
            automation = self.get_subscription_automation_settings()
            state = dict(self._load_subscription_states().get(subscription_id) or {})
            budget = max(1, int((automation.get("limits") or {}).get("max_resources") or 50))
            try:
                state, _ = self._check_subscription_once(
                    item, state, automation, datetime.now(timezone.utc), budget
                )
            except Exception as exc:  # noqa: BLE001
                state.update(
                    {
                        "last_check_at": datetime.now(timezone.utc).isoformat(),
                        "last_result": "error",
                        "last_message": str(exc)[:200],
                    }
                )
                self._save_subscription_state(subscription_id, state)
                raise ServiceError(f"订阅检查失败：{str(exc)[:200]}", 502, "subscription_check_failed") from exc
            self._save_subscription_state(subscription_id, state)
        finally:
            if self._subscription_check_lock.locked():
                self._subscription_check_lock.release()
        return {
            "ok": True,
            "message": f"{item.get('title') or '订阅'} 检查完成",
            "subscriptions": self.get_subscriptions(),
        }

    def add_adult_subscription(self, payload: object) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("订阅参数格式有误", 400, "invalid_subscription")
        raw_code = str(payload.get("code") or "").strip()
        code = organizer._normalize_adult_code(raw_code)
        if not code or len(code) > 64 or not re.fullmatch(r"[A-Z0-9]+(?:-[A-Z0-9]+)*", code):
            raise ServiceError(
                "请输入正确的番号，例如 SSIS-123 或 FC2-PPV-1234567",
                400,
                "invalid_adult_code",
            )
        subscription_id = "adult-" + code.lower()
        settings = self.get_settings()
        try:
            metadata = organizer._metatube_lookup(
                {"code": code},
                settings,
                str(settings.get("project_proxy") or ""),
            )
        except Exception:  # noqa: BLE001 - subscription can still be saved by code
            metadata = {}
        provided = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
        for key in (
            "title",
            "original_title",
            "actress",
            "studio",
            "series",
            "release_date",
            "year",
            "poster_url",
            "genres",
            "adult_censored",
        ):
            value = provided.get(key)
            if value not in (None, "", []) and not metadata.get(key):
                metadata[key] = value
        title = str(metadata.get("title") or code).strip()
        metadata_found = bool(metadata)
        with self.db() as conn:
            meta = _meta(conn)
            try:
                existing = json.loads(meta.get("media_subscriptions", "[]"))
            except (TypeError, json.JSONDecodeError):
                existing = []
            items = existing if isinstance(existing, list) else []
            already = any(
                isinstance(item, dict)
                and str(item.get("media_type") or "") == "adult"
                and (
                    str(item.get("id") or "") == subscription_id
                    or str(item.get("code") or "").upper() == code
                )
                for item in items
            )
            if not already:
                items.append(
                    {
                        "id": subscription_id,
                        "tmdb_id": code,
                        "media_type": "adult",
                        "code": code,
                        "title": code,
                        "original_title": title,
                        "year": str(metadata.get("year") or ""),
                        "release_date": str(metadata.get("release_date") or ""),
                        "overview": " · ".join(
                            value
                            for value in (
                                str(metadata.get("actress") or "").strip(),
                                str(metadata.get("studio") or "").strip(),
                                str(metadata.get("series") or "").strip(),
                            )
                            if value
                        ),
                        "poster_url": str(
                            metadata.get("poster_url")
                            or metadata.get("cover_url")
                            or ""
                        ).strip(),
                        "actress": str(metadata.get("actress") or "").strip(),
                        "studio": str(metadata.get("studio") or "").strip(),
                        "series": str(metadata.get("series") or "").strip(),
                        "genres": list(metadata.get("genres") or []),
                        "subscribed_at": datetime.now(timezone.utc).isoformat(),
                    }
                )
                _set_meta(
                    conn,
                    "media_subscriptions",
                    json.dumps(items, ensure_ascii=False),
                )
        result = self.get_subscriptions()
        result["already_subscribed"] = already
        result["metadata_found"] = metadata_found
        return result

    @staticmethod
    def _adult_subscription_source_defaults() -> dict:
        return {
            "use_existing_sources": True,
            "javbus_enabled": True,
            "javbus_base_url": "https://www.javbus.com",
            "javdb_enabled": True,
            "javdb_base_url": "https://javdb.com",
            "nyaa_enabled": False,
            "nyaa_base_url": "https://sukebei.nyaa.si",
        }

    def get_adult_subscription_sources(self) -> dict:
        with self.db() as conn:
            raw = _meta(conn).get("adult_subscription_sources", "")
        config = self._adult_subscription_source_defaults()
        try:
            stored = json.loads(raw) if raw else {}
        except (TypeError, json.JSONDecodeError):
            stored = {}
        if isinstance(stored, dict):
            if "use_existing_sources" in stored:
                config["use_existing_sources"] = bool(stored.get("use_existing_sources"))
            if "nyaa_enabled" in stored:
                config["nyaa_enabled"] = bool(stored.get("nyaa_enabled"))
            for key in (
                "javbus_enabled",
                "javdb_enabled",
                "javbus_base_url",
                "javdb_base_url",
                "nyaa_base_url",
            ):
                if key in stored:
                    config[key] = stored[key]
        return config

    def update_adult_subscription_sources(self, payload: object) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("小姐姐订阅源设置格式有误", 400, "invalid_adult_sources")
        current = self.get_adult_subscription_sources()
        if "use_existing_sources" in payload:
            current["use_existing_sources"] = bool(payload.get("use_existing_sources"))
        if "nyaa_enabled" in payload:
            current["nyaa_enabled"] = bool(payload.get("nyaa_enabled"))
        for key in ("javbus_enabled", "javdb_enabled"):
            if key in payload:
                current[key] = bool(payload.get(key))
        for key, label in (
            ("javbus_base_url", "JavBus"),
            ("javdb_base_url", "JavDB"),
            ("nyaa_base_url", "Sukebei Nyaa"),
        ):
            if key not in payload:
                continue
            base = str(payload.get(key) or "").strip().rstrip("/")
            if base:
                parsed = urllib.parse.urlsplit(base)
                if parsed.scheme not in {"http", "https"} or not parsed.hostname:
                    raise ServiceError(f"{label} 站点地址格式有误", 400, "invalid_adult_source_url")
                current[key] = base
        with self.db() as conn:
            _set_meta(
                conn,
                "adult_subscription_sources",
                json.dumps(current, ensure_ascii=False),
            )
        result = self.get_subscriptions()
        result["adult_sources"] = current
        return result

    def search_adult_subscriptions(self, payload: object) -> dict:
        if not isinstance(payload, dict):
            payload = {}
        query = str(payload.get("query") or payload.get("q") or "").strip()
        if not query:
            return {"results": [], "query": ""}
        settings = self.get_settings()
        proxy = str(settings.get("project_proxy") or "")
        adult_sources = self.get_adult_subscription_sources()
        jobs: list[tuple[str, Any]] = []
        if str(settings.get("metatube_server") or "").strip():
            jobs.append(("metatube", lambda: {"items": organizer.search_metatube(query, settings, proxy)}))
        if adult_sources.get("javbus_enabled"):
            jobs.append(
                (
                    "javbus",
                    lambda: search_javbus_adult(
                        str(adult_sources.get("javbus_base_url") or "https://www.javbus.com"),
                        query,
                        proxy,
                    ),
                )
            )
        if adult_sources.get("javdb_enabled"):
            jobs.append(
                (
                    "javdb",
                    lambda: search_javdb_adult(
                        str(adult_sources.get("javdb_base_url") or "https://javdb.com"),
                        query,
                        proxy,
                    ),
                )
            )
        merged: dict[str, dict] = {}
        errors: list[str] = []
        if jobs:
            with ThreadPoolExecutor(max_workers=min(3, len(jobs))) as pool:
                futures = [(name, pool.submit(func)) for name, func in jobs]
                for name, future in futures:
                    try:
                        payload_result = future.result()
                    except Exception as exc:  # noqa: BLE001
                        errors.append(f"{name}：{exc}")
                        continue
                    items = (
                        payload_result.get("items")
                        if isinstance(payload_result, dict) and "items" in payload_result
                        else payload_result
                    )
                    if isinstance(payload_result, dict) and payload_result.get("status") == "error":
                        errors.append(str(payload_result.get("message") or name))
                    if not isinstance(items, list):
                        continue
                    for item in items:
                        if not isinstance(item, dict):
                            continue
                        code_key = str(item.get("code") or "").upper()
                        if not code_key:
                            continue
                        if code_key not in merged:
                            merged[code_key] = dict(item)
                            continue
                        target = merged[code_key]
                        for key, value in item.items():
                            if value in (None, "", []):
                                continue
                            if key == "poster_url":
                                if not str(target.get("poster_url") or "").strip():
                                    target[key] = value
                            elif key != "code" and not str(target.get(key) or "").strip():
                                target[key] = value
        results = list(merged.values())
        if not results and errors and not jobs:
            raise ServiceError("请先配置 MetaTube、JavBus 或 JavDB 订阅源", 400, "adult_sources_not_configured")
        if not results and errors and all("MetaTube 服务地址" in error for error in errors):
            raise ServiceError(errors[0], 400, "metatube_not_configured")
        existing_codes = {
            str(item.get("code") or "").upper()
            for item in (self.get_subscriptions().get("items") or [])
            if item.get("media_type") == "adult"
        }
        for item in results:
            item["subscribed"] = str(item.get("code") or "").upper() in existing_codes
            if item.get("poster_url") and not str(item["poster_url"]).startswith("data:"):
                item["poster_proxy_url"] = (
                    "/api/subscriptions/adult/image?url="
                    + urllib.parse.quote(str(item["poster_url"]), safe="")
                )
        return {"results": results, "query": query}

    def fetch_adult_image(self, url: object) -> tuple[bytes, str]:
        text = str(url or "").strip()
        parsed = urllib.parse.urlsplit(text)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ServiceError("图片地址格式有误", 400, "invalid_image_url")
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126 Safari/537.36",
            "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
            "Referer": f"{parsed.scheme}://{parsed.netloc}/",
        }
        settings = self.get_settings()
        metatube_server = urllib.parse.urlsplit(
            str(settings.get("metatube_server") or "").strip()
        )
        metatube_token = str(settings.get("metatube_token") or "").strip()
        if metatube_token and metatube_server.netloc and parsed.netloc == metatube_server.netloc:
            headers["Authorization"] = f"Bearer {metatube_token}"
        proxy = str(settings.get("project_proxy") or "").strip()
        attempts = [None]
        if proxy:
            attempts.append(proxy)
        last_error = ""
        for proxy_value in attempts:
            opener = None
            if proxy_value:
                normalized = proxy_value if "://" in proxy_value else "http://" + proxy_value
                opener = urllib.request.build_opener(
                    urllib.request.ProxyHandler({"http": normalized, "https": normalized})
                )
            try:
                request = urllib.request.Request(text, headers=headers)
                open_fn = opener.open if opener is not None else urllib.request.urlopen
                with open_fn(request, timeout=15) as response:
                    content_type = str(response.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
                    body = response.read(8 * 1024 * 1024 + 1)
                if len(body) > 8 * 1024 * 1024:
                    raise ServiceError("图片文件过大", 413, "image_too_large")
                if not content_type.startswith("image/"):
                    content_type = "image/jpeg"
                return body, content_type
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)
                continue
        raise ServiceError(f"读取封面失败：{last_error or '网络请求失败'}", 502, "adult_image_failed")

    def add_subscription(self, payload: object) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("订阅参数格式有误", 400, "invalid_subscription")
        tmdb_id = str(payload.get("tmdb_id") or "").strip()
        media_type = str(payload.get("media_type") or "movie").strip().lower()
        title = str(payload.get("title") or "").strip()
        if not tmdb_id.isdigit() or media_type not in {"movie", "tv"} or not title:
            raise ServiceError("请从 TMDB 搜索结果选择影视后订阅", 400, "invalid_subscription")
        subscription_id = f"{media_type}-{tmdb_id}"
        with self.db() as conn:
            meta = _meta(conn)
            try:
                existing = json.loads(meta.get("media_subscriptions", "[]"))
            except (TypeError, json.JSONDecodeError):
                existing = []
            items = existing if isinstance(existing, list) else []
            already = any(
                str(item.get("tmdb_id") or "") == tmdb_id
                and str(item.get("media_type") or "movie").lower() == media_type
                for item in items
                if isinstance(item, dict)
            )
            if not already:
                items.append(
                    {
                        "id": subscription_id,
                        "tmdb_id": tmdb_id,
                        "media_type": media_type,
                        "title": title,
                        "original_title": str(payload.get("original_title") or "").strip(),
                        "year": str(payload.get("year") or "").strip(),
                        "overview": str(payload.get("overview") or "").strip(),
                        "poster_url": str(payload.get("poster_url") or "").strip(),
                        "subscribed_at": datetime.now(timezone.utc).isoformat(),
                    }
                )
                _set_meta(
                    conn,
                    "media_subscriptions",
                    json.dumps(items, ensure_ascii=False),
                )
        if not already:
            self._notify_subscription(
                self.get_subscription_automation_settings(),
                "new_subscription",
                f"新订阅：{title}",
                f"已添加订阅：{title}",
            )
        result = self.get_subscriptions()
        result["already_subscribed"] = already
        result["subscription_id"] = subscription_id
        return result

    def set_subscription_completed(self, payload: object) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("订阅状态参数格式有误", 400, "invalid_subscription_state")
        subscription_id = str(payload.get("id") or "").strip()
        if not subscription_id:
            raise ServiceError("缺少订阅编号", 400, "invalid_subscription_id")
        completed = bool(payload.get("completed"))
        with self.db() as conn:
            meta = _meta(conn)
            try:
                items = json.loads(meta.get("media_subscriptions", "[]"))
            except (TypeError, json.JSONDecodeError):
                items = []
            if not isinstance(items, list):
                items = []
            found = False
            for item in items:
                if not isinstance(item, dict) or str(item.get("id") or "") != subscription_id:
                    continue
                found = True
                item["completed"] = completed
                if completed:
                    item["completed_at"] = datetime.now(timezone.utc).isoformat()
                else:
                    item.pop("completed_at", None)
                break
            if not found:
                raise ServiceError("订阅不存在或已经取消", 404, "subscription_not_found")
            _set_meta(
                conn,
                "media_subscriptions",
                json.dumps(items, ensure_ascii=False),
            )
        return self.get_subscriptions()

    def remove_subscription(self, payload: object) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("订阅参数格式有误", 400, "invalid_subscription")
        subscription_id = str(payload.get("id") or "").strip()
        tmdb_id = str(payload.get("tmdb_id") or "").strip()
        media_type = str(payload.get("media_type") or "").strip().lower()
        with self.db() as conn:
            meta = _meta(conn)
            try:
                existing = json.loads(meta.get("media_subscriptions", "[]"))
            except (TypeError, json.JSONDecodeError):
                existing = []
            items = existing if isinstance(existing, list) else []
            kept = []
            for item in items:
                if not isinstance(item, dict):
                    continue
                item_id = str(item.get("id") or "")
                item_tmdb = str(item.get("tmdb_id") or "")
                item_type = str(item.get("media_type") or "movie").lower()
                is_target = bool(
                    (subscription_id and item_id == subscription_id)
                    or (
                        not subscription_id
                        and tmdb_id
                        and item_tmdb == tmdb_id
                        and (not media_type or item_type == media_type)
                    )
                )
                if not is_target:
                    kept.append(item)
            _set_meta(
                conn,
                "media_subscriptions",
                json.dumps(kept, ensure_ascii=False),
            )
            try:
                states = json.loads(meta.get("subscription_check_states", "")) or {}
            except (TypeError, json.JSONDecodeError):
                states = {}
            if isinstance(states, dict):
                kept_ids = {str(item.get("id") or "") for item in kept if isinstance(item, dict)}
                for item in items:
                    if isinstance(item, dict):
                        item_id = str(item.get("id") or "")
                        if item_id and item_id not in kept_ids:
                            states.pop(item_id, None)
                _set_meta(
                    conn,
                    "subscription_check_states",
                    json.dumps(states, ensure_ascii=False),
                )
        return self.get_subscriptions()

    @staticmethod
    def _aliyun_default_config() -> dict:
        return {
            "enabled": False,
            "refresh_token": "",
            "default_folder": "",
            "target_path": "/影视整理/等待整理",
            "auto_transfer": False,
        }

    @staticmethod
    def _aliyun_api_json(
        access_token: str,
        path: str,
        label: str = "账号资料",
        required: tuple[str, ...] = (),
    ) -> dict:
        body = json.dumps({}).encode("utf-8")
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Authorization": f"Bearer {access_token}",
            "Referer": "https://www.aliyundrive.com/",
            "User-Agent": "Mozilla/5.0 Strmbank",
        }
        last_error = ""
        for base in (
            "https://openapi.alipan.com",
            "https://openapi.aliyundrive.com",
            "https://api.aliyundrive.com",
            "https://api.alipan.com",
        ):
            try:
                request = urllib.request.Request(
                    f"{base}{path}",
                    data=body,
                    headers=headers,
                    method="POST",
                )
                with urllib.request.urlopen(request, timeout=15) as response:
                    payload = json.loads(
                        response.read().decode("utf-8", errors="replace")
                    )
            except urllib.error.HTTPError as exc:
                detail = ""
                try:
                    error_payload = json.loads(
                        exc.read().decode("utf-8", errors="replace")
                    )
                    detail = str(
                        error_payload.get("message")
                        or error_payload.get("code")
                        or error_payload.get("error")
                        or ""
                    ).strip()
                except Exception:  # noqa: BLE001
                    detail = ""
                last_error = (
                    f"{base}{path}：HTTP {exc.code}"
                    + (f"：{detail}" if detail else "")
                )
                continue
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)
                continue
            if isinstance(payload, dict) and (
                not required or any(key in payload for key in required)
            ):
                return payload
            if isinstance(payload, dict):
                last_error = str(
                    payload.get("message")
                    or payload.get("error")
                    or "阿里云盘接口响应缺少必要字段"
                )
            else:
                last_error = "阿里云盘接口响应格式有误"
        raise ServiceError(
            f"读取阿里云盘{label}失败：{last_error or '网络请求失败'}",
            502,
            "aliyun_account_failed",
        )

    def get_aliyun_config(self) -> dict:
        with self.db() as conn:
            raw = _meta(conn).get("aliyun_transfer_config", "")
        stored: dict = {}
        if raw:
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    stored = parsed
            except json.JSONDecodeError:
                stored = {}
        config = self._aliyun_default_config()
        for key in ("enabled", "default_folder", "target_path", "auto_transfer"):
            if key in stored:
                config[key] = stored[key]
        config["refresh_token"] = str(stored.get("refresh_token") or "")
        return {
            "config": {
                "enabled": bool(config.get("enabled")),
                "refresh_token_set": bool(config.get("refresh_token")),
                "default_folder": str(config.get("default_folder") or ""),
                "target_path": str(config.get("target_path") or ""),
                "auto_transfer": bool(config.get("auto_transfer")),
                "updated_at": str(stored.get("updated_at") or ""),
            },
            "configured": bool(
                config.get("refresh_token")
                and config.get("default_folder")
                and config.get("target_path")
            ),
        }

    def get_aliyun_account(self) -> dict:
        config = self.get_aliyun_config()["config"]
        if not config.get("refresh_token_set"):
            return {"logged_in": False, "account": None, "message": ""}
        try:
            access_token, _drive_id = self._aliyun_access_context()
        except ServiceError as exc:
            message = str(exc.message or exc)
            self.add_log(
                f"读取阿里云盘账号资料失败：{message}",
                "error",
                "aliyun",
            )
            return {
                "logged_in": False,
                "account": None,
                "message": message,
            }
        try:
            profile = self._aliyun_api_json(
                access_token,
                "/adrive/v1.0/user/getDriveInfo",
                required=("user_id",),
            )
        except ServiceError:
            try:
                profile = self._aliyun_api_json(
                    access_token,
                    "/v2/user/get",
                    required=("user_id", "nick_name", "user_name"),
                )
            except ServiceError as exc:
                message = str(exc.message or exc)
                self.add_log(message, "error", "aliyun")
                return {
                    "logged_in": False,
                    "account": None,
                    "message": message,
                }
        message = ""
        capacity_payload: dict | None = None
        try:
            space_payload = self._aliyun_api_json(
                access_token,
                "/adrive/v1.0/user/getSpaceInfo",
                label="容量",
                required=("personal_space_info",),
            )
            space = space_payload.get("personal_space_info")
            if isinstance(space, dict):
                capacity_payload = {
                    "drive_total_size": space.get("total_size"),
                    "drive_used_size": space.get("used_size"),
                }
            else:
                raise ServiceError(
                    "阿里云盘容量响应格式有误", 502, "aliyun_account_failed"
                )
        except ServiceError:
            try:
                capacity_payload = self._aliyun_api_json(
                    access_token,
                    "/adrive/v1/user/driveCapacityDetails",
                    label="容量",
                    required=("drive_total_size", "drive_used_size"),
                )
            except ServiceError as exc:
                message = str(exc.message or exc)
                self.add_log(
                    message,
                    "warning",
                    "aliyun",
                )

        def size(value: object) -> int:
            try:
                return max(0, int(value or 0))
            except (TypeError, ValueError):
                return 0

        user_id = str(profile.get("user_id") or "")
        nick_name = str(
            profile.get("nick_name") or profile.get("user_name") or "阿里云盘用户"
        )
        user_name = str(profile.get("user_name") or nick_name)
        avatar = str(profile.get("avatar") or "")
        capacity: dict | None = None
        if isinstance(capacity_payload, dict):
            total = size(capacity_payload.get("drive_total_size"))
            used = size(capacity_payload.get("drive_used_size"))
            remaining = max(0, total - used)
            percent = round(used * 100 / total, 1) if total else 0.0
            capacity = {
                "total": total,
                "used": used,
                "remaining": remaining,
                "used_percent": min(100.0, percent),
                "total_text": p115_auth.format_bytes(total),
                "used_text": p115_auth.format_bytes(used),
                "remaining_text": p115_auth.format_bytes(remaining),
            }
        return {
            "logged_in": True,
            "account": {
                "user_id": user_id,
                "nick_name": nick_name,
                "user_name": user_name,
                "avatar": avatar,
                "capacity": capacity,
            },
            "message": message,
        }

    def update_aliyun_config(self, payload: object) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("阿里云盘配置格式有误", 400, "invalid_aliyun_config")
        with self.db() as conn:
            meta = _meta(conn)
            try:
                stored = json.loads(meta.get("aliyun_transfer_config", "{}"))
            except (TypeError, json.JSONDecodeError):
                stored = {}
            config = self._aliyun_default_config()
            if isinstance(stored, dict):
                config.update(
                    {
                        key: stored[key]
                        for key in config
                        if key in stored
                    }
                )
            if "enabled" in payload:
                config["enabled"] = bool(payload.get("enabled"))
            if "auto_transfer" in payload:
                config["auto_transfer"] = bool(payload.get("auto_transfer"))
            if "default_folder" in payload:
                config["default_folder"] = str(payload.get("default_folder") or "").strip()
            if "target_path" in payload:
                target_path = str(payload.get("target_path") or "").strip()
                if target_path and not target_path.startswith("/"):
                    raise ServiceError(
                        "115 转存目标路径需要以 / 开头",
                        400,
                        "invalid_aliyun_target",
                    )
                config["target_path"] = target_path
            if payload.get("clear_refresh_token"):
                config["refresh_token"] = ""
            elif str(payload.get("refresh_token") or "").strip():
                config["refresh_token"] = str(payload.get("refresh_token") or "").strip()
            config["updated_at"] = datetime.now(timezone.utc).isoformat()
            _set_meta(
                conn,
                "aliyun_transfer_config",
                json.dumps(config, ensure_ascii=False),
            )
        return self.get_aliyun_config()

    def _aliyun_access_context(self) -> tuple[str, str]:
        with self._aliyun_token_lock:
            return self._aliyun_access_context_locked()

    def _aliyun_access_context_locked(self) -> tuple[str, str]:
        with self.db() as conn:
            raw = _meta(conn).get("aliyun_transfer_config", "")
        try:
            stored = json.loads(raw) if raw else {}
        except (TypeError, json.JSONDecodeError):
            stored = {}
        refresh_token = str((stored or {}).get("refresh_token") or "").strip()
        if not refresh_token:
            raise ServiceError(
                "请先在上方扫码登录阿里云盘",
                400,
                "aliyun_not_logged_in",
            )
        request_body = json.dumps(
            {"refresh_token": refresh_token, "grant_type": "refresh_token"}
        ).encode("utf-8")
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Referer": "https://www.aliyundrive.com/",
            "User-Agent": "Mozilla/5.0 Strmbank",
        }
        last_error = ""
        for base in (
            "https://auth.alipan.com",
            "https://auth.aliyundrive.com",
            "https://api.aliyundrive.com",
            "https://api.alipan.com",
        ):
            try:
                request = urllib.request.Request(
                    f"{base}/v2/account/token",
                    data=request_body,
                    headers=headers,
                    method="POST",
                )
                with urllib.request.urlopen(request, timeout=15) as response:
                    payload = json.loads(response.read().decode("utf-8", errors="replace"))
            except urllib.error.HTTPError as exc:
                detail = ""
                try:
                    error_payload = json.loads(
                        exc.read().decode("utf-8", errors="replace")
                    )
                    detail = str(
                        error_payload.get("message")
                        or error_payload.get("error_description")
                        or error_payload.get("error")
                        or error_payload.get("code")
                        or ""
                    ).strip()
                except Exception:  # noqa: BLE001
                    detail = ""
                last_error = f"HTTP {exc.code}" + (f"：{detail}" if detail else "")
                continue
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)
                continue
            access_token = str(payload.get("access_token") or "").strip()
            drive_id = str(
                payload.get("default_drive_id")
                or payload.get("drive_id")
                or payload.get("defaultDriveId")
                or ""
            ).strip()
            if not access_token or not drive_id:
                last_error = str(
                    payload.get("message")
                    or payload.get("error_description")
                    or payload.get("error")
                    or "阿里云盘登录凭据响应不完整"
                )
                continue
            new_refresh = str(payload.get("refresh_token") or "").strip()
            if new_refresh and new_refresh != refresh_token:
                self.update_aliyun_config({"refresh_token": new_refresh})
            return access_token, drive_id
        raise ServiceError(
            f"刷新阿里云盘登录凭据失败：{last_error or '网络请求失败'}",
            502,
            "aliyun_token_failed",
        )

    @staticmethod
    def _aliyun_folder_items(access_token: str, drive_id: str, parent_id: str) -> list[dict]:
        body = json.dumps(
            {
                "drive_id": drive_id,
                "parent_file_id": parent_id,
                "limit": 100,
                "order_by": "name",
                "order_direction": "ASC",
                "fields": "*",
            }
        ).encode("utf-8")
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Authorization": f"Bearer {access_token}",
            "Referer": "https://www.aliyundrive.com/",
            "User-Agent": "Mozilla/5.0 Strmbank",
        }
        last_error = ""
        for base, path in (
            ("https://api.aliyundrive.com", "/adrive/v3/file/list"),
            ("https://api.alipan.com", "/adrive/v3/file/list"),
            ("https://openapi.alipan.com", "/adrive/v1.0/openFile/list"),
            ("https://openapi.aliyundrive.com", "/adrive/v1.0/openFile/list"),
        ):
            try:
                request = urllib.request.Request(
                    f"{base}{path}",
                    data=body,
                    headers=headers,
                    method="POST",
                )
                with urllib.request.urlopen(request, timeout=15) as response:
                    payload = json.loads(response.read().decode("utf-8", errors="replace"))
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)
                continue
            items = payload.get("items")
            if isinstance(items, list):
                return [item for item in items if isinstance(item, dict)]
            last_error = str(
                payload.get("message")
                or payload.get("error_description")
                or payload.get("error")
                or "阿里云盘目录响应格式有误"
            )
        raise ServiceError(
            f"读取阿里云盘目录失败：{last_error or '网络请求失败'}",
            502,
            "aliyun_browse_failed",
        )

    def browse_aliyun_directories(self, path: object = "/") -> dict:
        access_token, drive_id = self._aliyun_access_context()
        raw_path = str(path or "/").strip()
        parts = [part for part in raw_path.split("/") if part and part != "."]
        current_path = "/"
        current_id = "root"
        current_items = self._aliyun_folder_items(access_token, drive_id, current_id)
        for part in parts:
            matched = next(
                (
                    item
                    for item in current_items
                    if str(item.get("type") or "") == "folder"
                    and str(item.get("name") or "") == part
                ),
                None,
            )
            if not matched or not matched.get("file_id"):
                raise ServiceError(
                    f"阿里云盘目录不存在：{current_path}{part}",
                    404,
                    "aliyun_folder_not_found",
                )
            current_id = str(matched["file_id"])
            current_path = f"{current_path.rstrip('/')}/{part}"
            current_items = self._aliyun_folder_items(access_token, drive_id, current_id)
        directories = []
        for item in current_items:
            if str(item.get("type") or "") != "folder":
                continue
            name = str(item.get("name") or "").strip()
            file_id = str(item.get("file_id") or "").strip()
            if not name or not file_id:
                continue
            directories.append(
                {
                    "name": name,
                    "path": f"{current_path.rstrip('/')}/{name}" if current_path != "/" else f"/{name}",
                    "cid": file_id,
                }
            )
        parent_path = None
        if current_path != "/":
            parent_path = posixpath.dirname(current_path.rstrip("/")) or "/"
        return {
            "path": current_path,
            "parent": parent_path,
            "directories": directories,
            "entry_counts": {"files": 0},
        }

    @staticmethod
    def _aliyun_qr_headers() -> dict[str, str]:
        return {
            "Referer": "https://aliyundrive.com",
            "User-Agent": (
                "AliApp(AYSD/5.8.0) com.alicloud.databox/37029260 "
                "Channel/36176927979800@rimet_android_5.8.0 "
                "language/zh-CN /Android Mobile/Xiaomi Redmi"
            ),
            "x-canary": "client=Android,app=adrive,version=v5.8.0",
        }

    @staticmethod
    def _aliyun_qr_svg(content: str) -> str:
        try:
            import qrcode
            import qrcode.image.svg
        except ImportError:
            return ""
        qr = qrcode.QRCode(border=2, box_size=10)
        qr.add_data(content)
        qr.make(fit=True)
        image = qr.make_image(image_factory=qrcode.image.svg.SvgPathImage)
        buffer = io.BytesIO()
        image.save(buffer)
        return buffer.getvalue().decode("utf-8", errors="ignore")

    def _aliyun_qr_request(
        self,
        opener: urllib.request.OpenerDirector,
        request: urllib.request.Request,
        timeout: int = 15,
    ) -> bytes:
        try:
            with opener.open(request, timeout=timeout) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            raise ServiceError(
                f"阿里云盘登录接口返回错误：HTTP {exc.code}",
                502,
                "aliyun_qr_http_error",
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ServiceError(
                "请求阿里云盘登录服务失败，请检查项目网络或代理设置",
                502,
                "aliyun_qr_network_error",
            ) from exc

    def start_aliyun_qr_login(self) -> dict:
        jar = http.cookiejar.CookieJar()
        opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(jar)
        )
        headers = {
            "Accept": "application/json",
            "User-Agent": "Mozilla/5.0 Strmbank",
        }
        query = urllib.parse.urlencode(
            {
                "driver": "alicloud",
                "server_use": "true",
                "client_uid": "",
                "client_key": "",
                "driver_txt": "alicloud_qr",
                "server_set": "true",
            }
        )
        payload: dict = {}
        last_error = ""
        for base in ("https://api.oplist.org", "https://api.oplist.org.cn"):
            try:
                request = urllib.request.Request(
                    f"{base}/alicloud/requests?{query}",
                    headers=headers,
                    method="GET",
                )
                raw = self._aliyun_qr_request(opener, request)
                payload = json.loads(raw.decode("utf-8", errors="replace"))
                if payload.get("sid") and payload.get("text"):
                    break
                last_error = str(payload.get("text") or payload.get("message") or "")
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)
        sid = str(payload.get("sid") or "").strip()
        qr_url = str(payload.get("text") or "").strip()
        if not sid or not qr_url:
            raise ServiceError(
                f"阿里云盘二维码生成失败：{last_error or '登录服务未返回二维码'}",
                502,
                "aliyun_qr_generate_failed",
            )
        qr_image = ""
        try:
            image_request = urllib.request.Request(
                qr_url,
                headers={"User-Agent": "Mozilla/5.0 Strmbank", "Accept": "image/*"},
                method="GET",
            )
            image_bytes = self._aliyun_qr_request(opener, image_request)
            if image_bytes:
                qr_image = (
                    '<img src="data:image/jpeg;base64,'
                    + base64.b64encode(image_bytes).decode("ascii")
                    + '" alt="阿里云盘登录二维码">'
                )
        except Exception:  # noqa: BLE001
            qr_image = ""
        session_id = uuid.uuid4().hex
        with self._aliyun_qr_lock:
            now = time.time()
            for key in [
                key
                for key, item in self._aliyun_qr_sessions.items()
                if now - float(item.get("created_at") or 0) > 600
            ]:
                self._aliyun_qr_sessions.pop(key, None)
            self._aliyun_qr_sessions[session_id] = {
                "opener": opener,
                "jar": jar,
                "data": {"sid": sid, "qr_url": qr_url, "base": base},
                "created_at": now,
            }
        self.add_log("已生成阿里云盘登录二维码", "info", "aliyun")
        return {
            "session_id": session_id,
            "qr_link": qr_url,
            "qr_image": qr_image,
            "status": "waiting",
            "message": "请使用阿里云盘 App 扫码登录",
        }

    def _aliyun_exchange_auth_code(self, session: dict, qr_sid: str) -> dict:
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                return None

        data = session.get("data") or {}
        base = str(data.get("base") or "https://api.oplist.org")
        query = urllib.parse.urlencode(
            {
                "driver": "alicloud",
                "server_use": "true",
                "client_uid": "",
                "client_key": "",
                "driver_txt": "alicloud_qr",
                "grant_type": "authorization_code",
                # OpenList's alicloud_qr callback expects the QR session ID and
                # resolves the one-time authCode itself.
                "code": qr_sid,
                "sid": qr_sid,
            }
        )
        opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(
                session.get("jar") or http.cookiejar.CookieJar()
            ),
            NoRedirect,
        )
        request = urllib.request.Request(
            f"{base}/alicloud/callback?{query}",
            headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0 Strmbank"},
            method="GET",
        )
        location = ""
        body = b""
        try:
            with opener.open(request, timeout=15) as response:
                body = response.read()
                location = str(response.geturl() or "")
        except urllib.error.HTTPError as exc:
            if exc.code not in {301, 302, 303, 307, 308}:
                raise ServiceError(
                    f"阿里云盘授权换取令牌失败：HTTP {exc.code}",
                    502,
                    "aliyun_qr_exchange_failed",
                ) from exc
            location = str(exc.headers.get("Location") or "")
        token_data: dict = {}
        if location and "#" in location:
            encoded = location.split("#", 1)[1].strip()
            try:
                decoded = base64.b64decode(encoded + "=" * (-len(encoded) % 4)).decode("utf-8")
                parsed = json.loads(decoded)
                if isinstance(parsed, dict):
                    token_data = parsed
            except Exception:  # noqa: BLE001
                token_data = {}
        if not token_data and body:
            try:
                parsed = json.loads(body.decode("utf-8", errors="replace"))
                if isinstance(parsed, dict):
                    token_data = parsed
            except Exception:  # noqa: BLE001
                token_data = {}
        if not token_data:
            raise ServiceError(
                "阿里云盘登录已确认，但授权令牌返回内容无法解析",
                502,
                "aliyun_qr_exchange_invalid",
            )
        return token_data

    def poll_aliyun_qr_login(self, session_id: str) -> dict:
        with self._aliyun_qr_lock:
            session = self._aliyun_qr_sessions.get(session_id)
        if not session:
            raise ServiceError(
                "阿里云盘二维码会话已失效，请重新生成",
                404,
                "aliyun_qr_not_found",
            )
        sid = str((session.get("data") or {}).get("sid") or "").strip()
        if not sid:
            raise ServiceError("阿里云盘二维码会话缺少会话标识", 400, "aliyun_qr_invalid_session")
        opener = session["opener"]
        status_payload: dict = {}
        for base in (
            "https://openapi.aliyundrive.com",
            "https://openapi.alipan.com",
        ):
            try:
                request = urllib.request.Request(
                    f"{base}/oauth/qrcode/{sid}/status",
                    headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0 Strmbank"},
                    method="GET",
                )
                raw = self._aliyun_qr_request(opener, request)
                parsed = json.loads(raw.decode("utf-8", errors="replace"))
                if isinstance(parsed, dict):
                    status_payload = parsed
                    break
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)
        if not status_payload:
            self.add_log("阿里云盘登录状态查询失败", "error", "aliyun")
            raise ServiceError("阿里云盘登录状态查询失败，请稍后重试", 502, "aliyun_qr_status_failed")
        status_code = str(status_payload.get("status") or "WaitLogin")
        lowered = status_code.lower()
        if lowered in {"waitlogin", "new", "waiting"}:
            return {"status": "waiting", "message": "请使用阿里云盘 App 扫码登录"}
        if lowered in {"scansuccess", "scaned", "scanned"}:
            return {"status": "scanned", "message": "已扫码，请在手机阿里云盘确认登录"}
        if lowered not in {"loginsuccess", "confirmed", "success"}:
            with self._aliyun_qr_lock:
                self._aliyun_qr_sessions.pop(session_id, None)
            expired = any(
                marker in lowered
                for marker in ("expired", "cancel", "timeout", "fail")
            )
            self.add_log(
                "阿里云盘登录二维码已过期或取消"
                if expired
                else f"阿里云盘登录未完成：{status_code}",
                "warning",
                "aliyun",
            )
            return {
                "status": "expired" if expired else "error",
                "message": "二维码已过期或取消，请重新生成" if expired else f"阿里云盘登录未完成：{status_code}",
            }
        auth_code = str(status_payload.get("authCode") or "").strip()
        if not auth_code:
            self.add_log("阿里云盘登录已确认，但未取得授权码", "error", "aliyun")
            raise ServiceError("阿里云盘登录已确认，但未取得授权码", 502, "aliyun_qr_no_auth_code")
        self.add_log("阿里云盘扫码已确认，正在换取登录凭据", "info", "aliyun")
        try:
            token_data = self._aliyun_exchange_auth_code(session, sid)
        except Exception as exc:  # noqa: BLE001
            message = getattr(exc, "message", None) or str(exc)
            self.add_log(
                f"阿里云盘登录换取令牌失败：{message}",
                "error",
                "aliyun",
            )
            raise
        refresh_token = str(
            token_data.get("refresh_token") or token_data.get("refreshToken") or ""
        ).strip()
        if not refresh_token:
            message = str(
                token_data.get("message_err")
                or token_data.get("message")
                or token_data.get("text")
                or "授权响应中缺少 Refresh Token"
            )
            self.add_log(
                f"阿里云盘登录换取 Refresh Token 失败：{message}",
                "error",
                "aliyun",
            )
            raise ServiceError(
                f"阿里云盘登录已确认，但换取 Refresh Token 失败：{message}",
                502,
                "aliyun_qr_no_token",
            )
        with self._aliyun_qr_lock:
            self._aliyun_qr_sessions.pop(session_id, None)
        config = self.update_aliyun_config(
            {"refresh_token": refresh_token, "enabled": True}
        )
        self.add_log("阿里云盘登录成功，已保存 Refresh Token", "success", "aliyun")
        return {
            "status": "logged_in",
            "message": "阿里云盘登录成功，已保存 Refresh Token",
            "account_name": "",
            "config": config,
        }

    @staticmethod
    def _p115_checkin_defaults() -> dict:
        return {
            "enabled": False,
            "cron": "0 8 * * *",
            "last_run_date": "",
            "last_run_at": "",
            "last_status": "",
            "last_message": "",
        }

    @staticmethod
    def _load_p115_checkin_config(raw: str) -> dict:
        config = AppService._p115_checkin_defaults()
        if not raw:
            return config
        try:
            stored = json.loads(raw)
        except (TypeError, json.JSONDecodeError):
            return config
        if not isinstance(stored, dict):
            return config
        for key in config:
            if key in stored:
                config[key] = stored[key]
        if "cron" not in stored and "time" in stored:
            legacy_time = str(stored.get("time") or "").strip()
            match = re.fullmatch(r"(\d{1,2}):(\d{2})", legacy_time)
            if match:
                config["cron"] = f"{int(match.group(2))} {int(match.group(1))} * * *"
        config["enabled"] = bool(config.get("enabled"))
        config["cron"] = str(config.get("cron") or "0 8 * * *")
        return config

    def get_p115_checkin_config(self) -> dict:
        with self.db() as conn:
            raw = _meta(conn).get("p115_checkin_config", "")
        config = self._load_p115_checkin_config(raw)
        account = self.p115_account_state()
        return {
            "config": {
                "enabled": bool(config.get("enabled")),
                "cron": str(config.get("cron") or "0 8 * * *"),
                "cron_next_runs": self._checkin_cron_next_runs(
                    str(config.get("cron") or "0 8 * * *")
                ),
                "last_run_date": str(config.get("last_run_date") or ""),
                "last_run_at": str(config.get("last_run_at") or ""),
                "last_status": str(config.get("last_status") or ""),
                "last_message": str(config.get("last_message") or ""),
            },
            "logged_in": bool(account.get("logged_in")),
        }

    def update_p115_checkin_config(self, payload: object) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("签到配置格式有误", 400, "invalid_p115_checkin_config")
        with self.db() as conn:
            current = self._load_p115_checkin_config(
                _meta(conn).get("p115_checkin_config", "")
            )
            if "enabled" in payload:
                current["enabled"] = bool(payload.get("enabled"))
            if "cron" not in payload and "time" in payload:
                raise ServiceError(
                    "签到时间已改为 Cron 表达式，请刷新页面后重试",
                    400,
                    "invalid_p115_checkin_cron",
                )
            if "cron" in payload:
                try:
                    cron = normalize_cron_expression(payload.get("cron"))
                except CronError as exc:
                    raise ServiceError(
                        f"签到 Cron 表达式格式有误：{exc}",
                        400,
                        "invalid_p115_checkin_cron",
                    ) from exc
                if not cron:
                    raise ServiceError("签到 Cron 表达式不能为空", 400, "invalid_p115_checkin_cron")
                current["cron"] = cron
            _set_meta(
                conn,
                "p115_checkin_config",
                json.dumps(current, ensure_ascii=False),
            )
        return self.get_p115_checkin_config()

    def _perform_p115_checkin_locked(self, mode: str) -> dict:
        cookies = self.p115_cookies()
        if not cookies:
            result = {
                "success": False,
                "already_signed": False,
                "message": "请先登录 115 网盘",
                "checked_at": utc_now(),
            }
            status = "failed"
        else:
            try:
                client = cloud._new_p115_client(cookies)
                response = client.user_points_sign_post(app="android")
                response_dict = response if isinstance(response, dict) else {}
                message = str(
                    response_dict.get("message")
                    or response_dict.get("msg")
                    or response_dict.get("error")
                    or ""
                ).strip()
                already = any(
                    marker in message
                    for marker in ("已签到", "已经签到", "重复签到", "已领取")
                )
                state_value = response_dict.get("state")
                failed = (
                    state_value in (False, 0, "0", "false", "False")
                    or response_dict.get("success") in (False, 0, "0", "false")
                    or bool(response_dict.get("error"))
                    or str(response_dict.get("errno") or "0") not in {"0", "None", ""}
                )
                success = (not failed) or already
                if not message:
                    message = "今日已签到" if already else ("签到成功" if success else "115 签到失败")
                result = {
                    "success": success,
                    "already_signed": already,
                    "message": message,
                    "checked_at": utc_now(),
                }
                status = "already" if already else ("success" if success else "failed")
            except Exception as exc:  # noqa: BLE001
                message = str(exc).strip() or exc.__class__.__name__
                result = {
                    "success": False,
                    "already_signed": False,
                    "message": message,
                    "checked_at": utc_now(),
                }
                status = "failed"
        now_local = datetime.now().astimezone()
        with self.db() as conn:
            current = self._load_p115_checkin_config(
                _meta(conn).get("p115_checkin_config", "")
            )
            current.update(
                {
                    "last_run_date": now_local.strftime("%Y-%m-%d"),
                    "last_run_at": result["checked_at"],
                    "last_status": status,
                    "last_message": str(result["message"])[:300],
                }
            )
            _set_meta(
                conn,
                "p115_checkin_config",
                json.dumps(current, ensure_ascii=False),
            )
        level = "success" if status in {"success", "already"} else "warning"
        self.add_log(
            f"115 {'每日' if mode == 'schedule' else '手动'}签到：{result['message']}",
            level,
            "p115",
        )
        result["status"] = status
        result["mode"] = mode
        return result

    def run_p115_checkin(self) -> dict:
        with self._p115_checkin_lock:
            return self._perform_p115_checkin_locked("manual")

    def _check_scheduled_p115_checkin(self) -> bool:
        if not self._p115_checkin_lock.acquire(blocking=False):
            return False
        try:
            with self.db() as conn:
                config = self._load_p115_checkin_config(
                    _meta(conn).get("p115_checkin_config", "")
                )
            if not config.get("enabled"):
                return False
            account = self.p115_account_state()
            if not account.get("logged_in"):
                return False
            now_local = datetime.now().astimezone()
            today = now_local.strftime("%Y-%m-%d")
            if str(config.get("last_run_date") or "") == today:
                return False
            if not self._checkin_due_now(
                {"enabled": True, "cron": str(config.get("cron") or "0 8 * * *")},
                now_local,
                self._p115_checkin_last_attempt,
            ):
                return False
            self._p115_checkin_last_attempt = now_local.timestamp()
            result = self._perform_p115_checkin_locked("schedule")
            return bool(result.get("success"))
        finally:
            self._p115_checkin_lock.release()

    def test_organizer_ai(self, payload: object) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("AI 配置格式有误")
        with self.db() as conn:
            current = self._load_organizer_config_files(
                _meta(conn).get("organizer_config", "")
            )
        section = dict(current["ai"])
        section.update(payload)
        section["enabled"] = True
        try:
            config = organizer.merge_organizer_config(current, {"ai": section})
        except ValueError as exc:
            raise ServiceError(str(exc)) from exc
        try:
            result = organizer.test_ai(
                config["ai"], proxy=self._notification_proxy()
            )
            self.add_log("AI 接口连接测试成功", "success", "organizer")
            return result
        except organizer.OrganizerError as exc:
            self.add_log(f"AI 接口连接测试失败：{exc}", "error", "organizer")
            raise ServiceError(str(exc), 502, "organizer_ai_failed") from exc

    def create_organizer_directories(self) -> dict:
        cookies = self.p115_cookies()
        if not cookies:
            raise ServiceError(
                "请先在左侧「账号登陆」中登录 115 账号", 409, "p115_not_logged_in"
            )
        logger.debug("开始一键创建整理目录")
        try:
            result = organizer.ensure_p115_organizer_directories(cookies)
        except organizer.OrganizerError as exc:
            self.add_log(f"创建整理目录失败：{exc}", "error", "organizer")
            raise ServiceError(str(exc), 502, "organizer_create_dirs_failed") from exc
        created = len(result.get("created") or [])
        reused = len(result.get("reused") or [])
        source_dirs = result.get("source_dirs") or result.get("directories") or []
        if source_dirs:
            try:
                result["organizer"] = self.update_organizer(
                    {
                        "directories": {
                            "source_dirs": "\n".join(str(item) for item in source_dirs),
                            "existing_dir": result.get("existing_dir") or "",
                            "redundant_dir": result.get("redundant_dir") or "",
                        }
                    }
                )
            except ServiceError as exc:
                self.add_log(
                    f"整理目录已创建，但保存路径失败：{exc}", "error", "organizer"
                )
                raise ServiceError(
                    f"整理目录已创建，但保存路径失败：{exc}",
                    500,
                    "organizer_dirs_save_failed",
                ) from exc
        self.add_log(f"整理目录已准备完成：新建 {created} 个，复用 {reused} 个", "info", "organizer")
        return result

    # ------------------------------------------------------------------ scraper

    def _default_scraper_directory(self) -> Path:
        sync_config = self.get_sync_config()
        if sync_config.get("saved") and str(sync_config.get("output_dir") or "").strip():
            try:
                return self._resolve_sync_output_directory(sync_config.get("output_dir"))
            except GenerationError:
                pass
        return (self.config.media_root / "Sync").resolve()

    @staticmethod
    def _scraper_config_defaults() -> dict:
        return {
            "enabled": False,
            "options": {
                "overwrite": True,
                "download_images": True,
                "write_nfo": True,
                "upload_to_115": False,
                "upload_target": "",
            },
        }

    @staticmethod
    def _scraper_bool(value: object, default: bool = True) -> bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered in {"1", "true", "yes", "on"}:
                return True
            if lowered in {"0", "false", "no", "off", ""}:
                return False
        if value is None:
            return default
        return bool(value)

    @classmethod
    def _load_scraper_config(cls, raw: str) -> dict:
        config = cls._scraper_config_defaults()
        if not raw:
            return config
        try:
            stored = json.loads(raw)
        except (TypeError, json.JSONDecodeError):
            return config
        if not isinstance(stored, dict):
            return config
        config["enabled"] = bool(stored.get("enabled"))
        incoming = stored.get("options") if isinstance(stored.get("options"), dict) else stored
        options = config["options"]
        for key in ("overwrite", "download_images", "write_nfo", "upload_to_115"):
            if key in incoming:
                options[key] = cls._scraper_bool(incoming.get(key), options[key])
        if "upload_target" in incoming:
            options["upload_target"] = str(incoming.get("upload_target") or "").strip()[:300]
        return config

    def update_scraper_config(self, payload: object) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("提交的数据格式有误")
        with self.db() as conn:
            current = self._load_scraper_config(_meta(conn).get("scraper_config", ""))
        if "enabled" in payload:
            current["enabled"] = bool(payload.get("enabled"))
        incoming = payload.get("options") if isinstance(payload.get("options"), dict) else payload
        options = current["options"]
        for key in ("overwrite", "download_images", "write_nfo", "upload_to_115"):
            if key in incoming:
                options[key] = self._scraper_bool(incoming.get(key), options[key])
        if "upload_target" in incoming:
            options["upload_target"] = str(incoming.get("upload_target") or "").strip()[:300]
        with self.db() as conn:
            _set_meta(conn, "scraper_config", json.dumps(current, ensure_ascii=False))
        return self.get_scraper()

    def get_scraper(self) -> dict:
        settings = self.get_settings()
        default_dir = self._default_scraper_directory()
        with self.db() as conn:
            raw_last = _meta(conn).get("scraper_last_run", "")
            scraper_config = self._load_scraper_config(_meta(conn).get("scraper_config", ""))
        last_run = None
        if raw_last:
            try:
                parsed = json.loads(raw_last)
                if isinstance(parsed, dict):
                    last_run = parsed
            except json.JSONDecodeError:
                last_run = None
        with self._scraper_state_lock:
            state = dict(self._scraper_state)
            state["progress"] = dict(state.get("progress") or {})
        return {
            "default_dir": str(default_dir),
            "media_dir": str(state.get("media_dir") or default_dir),
            "running": bool(state.get("running")),
            "stage": state.get("stage") or ("running" if state.get("running") else "idle"),
            "progress": state.get("progress") or {},
            "enabled": bool(scraper_config["enabled"]),
            "options": scraper_config["options"],
            "default_upload_target": self._default_scraper_upload_target(),
            "upload_available": bool(self.p115_account_state().get("logged_in")),
            "error": state.get("error") or "",
            "last_run": last_run,
            "tmdb_configured": bool(str(settings.get("tmdb_api_key") or "").strip()),
        }

    def _default_scraper_upload_target(self) -> str:
        try:
            sync_config = self.get_sync_config()
        except Exception:  # noqa: BLE001
            sync_config = {}
        target = str(sync_config.get("source_path") or "/").strip().replace("\\", "/")
        return "/" + target.strip("/")

    def _upload_scraped_files_to_115(
        self, media_dir: Path, result: dict, options: dict
    ) -> dict:
        # Uploaded NFO/images follow the current 115 media-library directory.
        target_root = self._default_scraper_upload_target()
        summary = {
            "enabled": True,
            "uploaded": 0,
            "failed": 0,
            "total": 0,
            "target": target_root,
            "errors": [],
        }
        files: list[Path] = []
        seen: set[str] = set()
        for item in result.get("items") or []:
            if not isinstance(item, dict) or item.get("status") != "scraped":
                continue
            candidates = [item.get("nfo")] + list(item.get("images") or [])
            for raw in candidates:
                if not raw:
                    continue
                path = Path(str(raw))
                key = str(path.resolve())
                if key not in seen and path.is_file():
                    seen.add(key)
                    files.append(path)
        summary["total"] = len(files)
        if not files:
            return summary
        cookies = self.p115_cookies()
        if not cookies:
            summary["failed"] = len(files)
            summary["errors"] = ["请先登录 115 网盘"]
            self.add_log(
                f"刮削后上传跳过：未登录 115 网盘（{len(files)} 个文件）",
                "warning",
                "scraper",
            )
            return summary
        root = media_dir.resolve()
        for path in files:
            try:
                relative = path.resolve().relative_to(root)
            except ValueError:
                relative = Path(path.name)
            parent = relative.parent.as_posix()
            target_dir = target_root if parent in {"", "."} else f"{target_root}/{parent}"
            try:
                transfer.upload_local_file(cookies, path, target_dir)
                summary["uploaded"] += 1
            except Exception as exc:  # noqa: BLE001
                summary["failed"] += 1
                if len(summary["errors"]) < 5:
                    summary["errors"].append(f"{relative.as_posix()}：{exc}")
        level = "success" if not summary["failed"] else "warning"
        message = (
            f"刮削结果上传到 115：成功 {summary['uploaded']} / {summary['total']}，"
            f"失败 {summary['failed']}，目标 {target_root}"
        )
        self.add_log(
            message,
            level,
            "scraper",
            "；".join(summary["errors"]) if summary["errors"] else "",
        )
        return summary

    def _maybe_start_scraper_after_sync(self) -> None:
        try:
            with self.db() as conn:
                config = self._load_scraper_config(_meta(conn).get("scraper_config", ""))
            if not config.get("enabled"):
                return
            settings = self.get_settings()
            if not str(settings.get("tmdb_api_key") or "").strip():
                self.add_log("媒体同步完成，但尚未配置 TMDB API Key，跳过自动刮削", "warning", "scraper")
                return
            if self.scraper_lock.locked():
                self.add_log("已有影视刮削任务在运行，跳过本次自动刮削", "warning", "scraper")
                return
            self.start_scrape(dict(config["options"]))
            self.add_log("媒体同步完成，已按刮削设置自动启动影视刮削", "info", "scraper")
        except Exception as exc:  # noqa: BLE001
            logger.warning("自动启动影视刮削失败：%s", exc)
            self.add_log(f"自动启动影视刮削失败：{exc}", "warning", "scraper")

    def _notify_emby_after_strm(self) -> bool:
        settings = self.get_settings()
        base_url = str(settings.get("emby_url") or "").strip()
        api_key = str(settings.get("emby_api_key") or "").strip()
        if not base_url or not api_key:
            return False
        try:
            emby.refresh_libraries(base_url, api_key)
            self.add_log("已通知 Emby 刷新媒体库，入库新生成的 STRM 文件", "success", "emby")
            return True
        except emby.EmbyError as exc:
            self.add_log(f"提醒 Emby 入库失败：{exc}", "warning", "emby")
            return False

    def start_scrape(self, payload: object) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("提交的数据格式有误")
        if not self.scraper_lock.acquire(blocking=False):
            raise ServiceError("已有影视刮削任务在运行，请稍候", 409, "scraper_busy")
        try:
            settings = self.get_settings()
            if not str(settings.get("tmdb_api_key") or "").strip():
                raise ServiceError(
                    "请先在设置 → TMDB 中配置 API Key",
                    409,
                    "scraper_tmdb_required",
                )
            raw_dir = str(payload.get("media_dir") or "").strip()
            candidate = Path(raw_dir or self._default_scraper_directory()).expanduser()
            if not candidate.is_absolute():
                candidate = self.config.media_root / candidate
            try:
                media_dir = candidate.resolve()
            except OSError as exc:
                raise ServiceError(f"媒体目录不可用：{exc}") from exc
            if not media_dir.is_dir():
                raise ServiceError(f"媒体目录不存在：{media_dir}", 400, "scraper_dir_missing")

            def flag(key: str, default: bool) -> bool:
                value = payload.get(key, default)
                if isinstance(value, bool):
                    return value
                if isinstance(value, str):
                    lowered = value.strip().lower()
                    if lowered in {"1", "true", "yes", "on"}:
                        return True
                    if lowered in {"0", "false", "no", "off", ""}:
                        return False
                return bool(value)

            with self.db() as conn:
                saved_options = self._load_scraper_config(
                    _meta(conn).get("scraper_config", "")
                )["options"]
            limit = 0
            options = {
                "overwrite": flag("overwrite", True),
                "download_images": flag("download_images", True),
                "write_nfo": flag("write_nfo", True),
                "upload_to_115": flag(
                    "upload_to_115", bool(saved_options.get("upload_to_115"))
                ),
                "upload_target": str(
                    payload.get("upload_target")
                    if payload.get("upload_target") is not None
                    else saved_options.get("upload_target") or ""
                ).strip()[:300],
            }
            now = utc_now()
            with self._scraper_state_lock:
                self._scraper_state = {
                    "running": True,
                    "stage": "starting",
                    "media_dir": str(media_dir),
                    "options": options,
                    "progress": {
                        "scanned": 0,
                        "scraped": 0,
                        "skipped": 0,
                        "failed": 0,
                        "total": 0,
                        "found": 0,
                        "current": "",
                    },
                    "started_at": now,
                    "error": "",
                }
            self.add_log(
                f"开始影视刮削：{media_dir}（"
                f"{'覆盖' if options['overwrite'] else '仅补缺'}，"
                f"生成 NFO {'是' if options['write_nfo'] else '否'}，"
                f"下载图片 {'是' if options['download_images'] else '否'}，"
                f"上传 115 {'是' if options['upload_to_115'] else '否'}，"
                f"数量上限 {limit or '全部'}）",
                "info",
                "scraper",
            )
            worker = threading.Thread(
                target=self._scraper_worker,
                args=(media_dir, settings, options),
                name="strmbank-scraper",
                daemon=True,
            )
            worker.start()
            return self.get_scraper()
        except Exception:
            if self.scraper_lock.locked():
                self.scraper_lock.release()
            with self._scraper_state_lock:
                self._scraper_state["running"] = False
            raise

    def _scraper_worker(
        self, media_dir: Path, settings: dict, options: dict
    ) -> None:
        last_progress_log = [0.0]

        def report(progress_data: dict) -> None:
            with self._scraper_state_lock:
                self._scraper_state["progress"] = dict(progress_data)
                self._scraper_state["stage"] = "scraping"
            now = time.monotonic()
            if now - last_progress_log[0] >= 10.0:
                last_progress_log[0] = now
                self.add_log(
                    "刮削进度：已扫描 "
                    f"{progress_data.get('scanned', 0)}/{progress_data.get('total', 0)}，"
                    f"完成 {progress_data.get('scraped', 0)}，"
                    f"跳过 {progress_data.get('skipped', 0)}，"
                    f"失败 {progress_data.get('failed', 0)}",
                    "info",
                    "scraper",
                )

        final_stage = "finished"
        final_error = ""
        try:
            result = scraper.scrape_directory(
                media_dir,
                settings,
                str(settings.get("project_proxy") or ""),
                overwrite=bool(options.get("overwrite", True)),
                download_images=bool(options.get("download_images", True)),
                write_nfo=bool(options.get("write_nfo", True)),
                limit=int(options.get("limit") or 0),
                progress=report,
            )
            if options.get("upload_to_115"):
                try:
                    result["upload"] = self._upload_scraped_files_to_115(
                        media_dir, result, options
                    )
                except Exception as exc:  # noqa: BLE001
                    message = str(exc).strip() or exc.__class__.__name__
                    result["upload"] = {
                        "enabled": True,
                        "uploaded": 0,
                        "failed": 0,
                        "total": 0,
                        "errors": [message],
                    }
                    self.add_log(f"刮削结果上传到 115 失败：{message}", "warning", "scraper")
            with self.db() as conn:
                _set_meta(
                    conn,
                    "scraper_last_run",
                    json.dumps(result, ensure_ascii=False),
                )
            with self._scraper_state_lock:
                self._scraper_state["progress"] = dict(result.get("progress") or {})
            self.add_log(
                f"影视刮削完成：发现 {result.get('videos_found', 0)} 个视频，"
                f"扫描 {result.get('scanned', 0)}，完成 {result.get('scraped', 0)}，"
                f"跳过 {result.get('skipped', 0)}，失败 {result.get('failed', 0)}",
                "success" if not result.get("failed") else "warning",
                "scraper",
            )
            for issue in (result.get("issues") or [])[:5]:
                self.add_log(f"刮削提示：{issue}", "warning", "scraper")
        except Exception as exc:  # noqa: BLE001
            logger.exception("影视刮削失败")
            message = str(exc).strip() or exc.__class__.__name__
            final_stage = "failed"
            final_error = message
            self.add_log(f"影视刮削失败：{message}", "error", "scraper")
        finally:
            with self._scraper_state_lock:
                self._scraper_state.update(
                    {
                        "running": False,
                        "stage": final_stage,
                        "error": final_error,
                    }
                )
            if self.scraper_lock.locked():
                self.scraper_lock.release()

    # ------------------------------------------------------------------ emby libraries

    def get_emby_libraries(self) -> dict:
        settings = self.get_settings()
        emby_url = str(settings.get("emby_url") or "").strip()
        api_key = str(settings.get("emby_api_key") or "").strip()
        default_root = self._default_scraper_directory()
        with self.db() as conn:
            raw_last = _meta(conn).get("emby_libraries_last_run", "")
        last_run = None
        if raw_last:
            try:
                parsed = json.loads(raw_last)
                if isinstance(parsed, dict):
                    last_run = parsed
            except json.JSONDecodeError:
                last_run = None
        try:
            with self.db() as conn:
                organizer_config = self._load_organizer_config_files(
                    _meta(conn).get("organizer_config", "")
                )
            categories = emby.category_libraries(
                default_root,
                str(organizer_config["category"].get("yaml") or ""),
            )
        except (emby.EmbyError, ServiceError):
            categories = []
        return {
            "configured": bool(emby_url and api_key),
            "emby_url": emby_url,
            "media_root": str(default_root),
            "categories": categories,
            "last_run": last_run,
            "project_scraper_configured": bool(
                str(settings.get("tmdb_api_key") or "").strip()
            ),
        }

    def _emby_media_connection(self) -> tuple[str, str]:
        settings = self.get_settings()
        return (
            str(settings.get("emby_url") or "").strip(),
            str(settings.get("emby_api_key") or "").strip(),
        )

    def get_emby_media_info(self) -> dict:
        emby_url, api_key = self._emby_media_connection()
        if not emby_url or not api_key:
            return {
                "configured": False,
                "message": "请先在「核心设置 → Emby」填写服务器地址和 API Key",
            }
        try:
            result = emby.inspect_media(emby_url, api_key)
        except emby.EmbyError as exc:
            raise ServiceError(str(exc), 502, "emby_media_info_failed") from exc
        result["missing_items"] = list(result.get("missing_items") or [])[:20]
        result["configured"] = True
        return result

    def complete_emby_media(self, payload: object) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("提交的数据格式有误", 400, "invalid_emby_action")
        action = str(payload.get("action") or "fill_missing").strip().lower()
        if action not in {"fill_missing", "refresh_libraries"}:
            raise ServiceError("未知的 Emby 操作", 400, "invalid_emby_action")
        emby_url, api_key = self._emby_media_connection()
        if not emby_url or not api_key:
            raise ServiceError(
                "请先在「核心设置 → Emby」填写服务器地址和 API Key",
                409,
                "emby_not_configured",
            )
        try:
            if action == "refresh_libraries":
                emby.refresh_libraries(emby_url, api_key)
                self.add_log("已通知 Emby 刷新全部媒体库", "info", "emby")
                return {
                    "ok": True,
                    "action": action,
                    "message": "已通知 Emby 刷新全部媒体库，扫描会在 Emby 后台进行",
                }
            overview = emby.inspect_media(emby_url, api_key)
            missing_items = list(overview.get("missing_items") or [])
            if not missing_items:
                return {
                    "ok": True,
                    "action": action,
                    "submitted": 0,
                    "failed": 0,
                    "remaining": 0,
                    "message": "Emby 媒体信息已完整，无需补全",
                }
            batch = [item for item in missing_items if str(item.get("id") or "").strip()][:200]
            submitted = 0
            errors: list[str] = []
            for item in batch:
                try:
                    emby.refresh_item_metadata(emby_url, api_key, str(item["id"]))
                    submitted += 1
                except emby.EmbyError as exc:
                    errors.append(f"{item.get('name') or item.get('id')}: {exc}")
            remaining = max(0, len(missing_items) - len(batch))
            message = f"已提交 {submitted} 项到 Emby 后台补全"
            if remaining:
                message += f"，还有 {remaining} 项未处理，请稍后再次点击补全"
            if errors:
                message += f"，{len(errors)} 项提交失败"
                self.add_log(
                    f"Emby 媒体信息补全部分失败：提交 {submitted} 项，失败 {len(errors)} 项",
                    "warning",
                    "emby",
                    "；".join(errors[:5]),
                )
            else:
                self.add_log(f"Emby 媒体信息补全：已提交 {submitted} 项", "info", "emby")
            return {
                "ok": bool(submitted) or not errors,
                "action": action,
                "submitted": submitted,
                "failed": len(errors),
                "remaining": remaining,
                "message": message,
                "errors": errors[:5],
            }
        except emby.EmbyError as exc:
            raise ServiceError(str(exc), 502, "emby_action_failed") from exc

    def generate_emby_libraries(self, payload: object) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("提交的数据格式有误")
        settings = self.get_settings()
        emby_url = str(settings.get("emby_url") or "").strip()
        api_key = str(settings.get("emby_api_key") or "").strip()
        if not emby_url or not api_key:
            raise ServiceError(
                "请先在设置 → Emby 中填写服务器地址和 API Key",
                409,
                "emby_not_configured",
            )
        raw_root = str(payload.get("media_root") or "").strip()
        candidate = Path(raw_root or self._default_scraper_directory()).expanduser()
        if not candidate.is_absolute():
            candidate = self.config.media_root / candidate
        try:
            media_root = candidate.resolve()
        except OSError as exc:
            raise ServiceError(f"媒体根目录不可用：{exc}") from exc
        if media_root.exists() and not media_root.is_dir():
            raise ServiceError(f"媒体根目录不是文件夹：{media_root}", 400, "emby_media_root_missing")
        try:
            media_root.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ServiceError(f"媒体根目录创建失败：{exc}", 400, "emby_media_root_missing") from exc
        with self.db() as conn:
            organizer_config = self._load_organizer_config_files(
                _meta(conn).get("organizer_config", "")
            )
        try:
            categories = emby.category_libraries(
                media_root,
                str(organizer_config["category"].get("yaml") or ""),
            )
        except emby.EmbyError as exc:
            raise ServiceError(str(exc), 400, "emby_category_failed") from exc
        if not categories:
            raise ServiceError("二级分类策略中没有可用分类", 400, "emby_categories_empty")
        for item in categories:
            try:
                Path(str(item.get("path") or "")).mkdir(parents=True, exist_ok=True)
                item["exists"] = True
            except OSError as exc:
                self.add_log(
                    f"创建媒体分类目录失败：{item.get('path') or ''}：{exc}",
                    "warning",
                    "emby",
                )
        self.add_log(
            f"开始生成 Emby 媒体库：媒体根目录 {media_root}，分类 {len(categories)} 个",
            "info",
            "emby",
        )
        try:
            results = emby.create_libraries(emby_url, api_key, categories)
        except emby.EmbyError as exc:
            self.add_log(f"生成 Emby 媒体库失败：{exc}", "error", "emby")
            raise ServiceError(str(exc), 502, "emby_library_failed") from exc
        created = sum(1 for item in results if item.get("status") == "created")
        existing = sum(1 for item in results if item.get("status") == "existing")
        failed = sum(1 for item in results if item.get("status") == "failed")
        skipped = len(results) - created - existing - failed
        last_run = {
            "generated_at": utc_now(),
            "media_root": str(media_root),
            "results": results,
            "total": len(results),
            "created": created,
            "existing": existing,
            "failed": failed,
            "skipped": skipped,
        }
        with self.db() as conn:
            _set_meta(
                conn,
                "emby_libraries_last_run",
                json.dumps(last_run, ensure_ascii=False),
            )
        level = "error" if failed and not created else ("warning" if failed else "success")
        self.add_log(
            f"Emby 媒体库生成完成：新建 {created}，已存在 {existing}，跳过 {skipped}，失败 {failed}",
            level,
            "emby",
        )
        return {**self.get_emby_libraries(), "media_root": str(media_root), "last_run": last_run}

    def run_organizer(
        self,
        dry_run: bool = False,
        *,
        context_label: str | None = None,
    ) -> dict:
        if not self.organizer_lock.acquire(blocking=False):
            raise ServiceError("已有整理任务在运行，请稍后再试", 409, "organizer_busy")
        try:
            with self.db() as conn:
                config = self._load_organizer_config_files(
                    _meta(conn).get("organizer_config", "")
                )
            settings = self.get_settings()
            mode_label = context_label or ("试运行" if dry_run else "正式整理")
            self.add_log(
                f"开始{context_label}" if context_label else f"开始媒体整理（{mode_label}）",
                "info",
                "organizer",
            )
            try:
                storage = str(
                    (config.get("directories") or {}).get("storage") or "p115"
                )
                if storage == "p115":
                    cookies = self.p115_cookies()
                    if not cookies:
                        raise organizer.OrganizerError(
                            "请先在左侧「账号登陆」中登录 115 账号"
                        )
                    with self.db() as conn:
                        sync_row = conn.execute(
                            "SELECT source_path FROM media_sync_config WHERE id = 1"
                        ).fetchone()
                        output_rows = conn.execute(
                            "SELECT output_rel FROM media_sync_entries "
                            "WHERE kind = 'video'"
                        ).fetchall()
                    synced_output_rels = {
                        str(row["output_rel"]) for row in output_rows
                        if str(row["output_rel"]).strip()
                    }
                    library_root = str(sync_row["source_path"] or "") if sync_row else ""
                    last_run = organizer.run_p115_organizer(
                        config,
                        settings=settings,
                        cookies=cookies,
                        library_root=library_root,
                        dry_run=bool(dry_run),
                        proxy=str(settings.get("project_proxy") or ""),
                        synced_output_rels=synced_output_rels,
                    )
                else:
                    last_run = organizer.run_organizer(
                        config,
                        settings=settings,
                        dry_run=bool(dry_run),
                        proxy=str(settings.get("project_proxy") or ""),
                    )
            except (organizer.OrganizerError, ValueError, SourceError) as exc:
                self.add_log(
                    f"媒体整理失败：{exc}",
                    "error",
                    "organizer",
                )
                raise ServiceError(
                    str(exc), 400, "organizer_failed"
                ) from exc
            with self.db() as conn:
                _set_meta(
                    conn,
                    "organizer_last_run",
                    json.dumps(last_run, ensure_ascii=False),
                )
            action_labels = {
                "move": "入库",
                "replace": "替换旧版",
                "skip": "保留旧版",
                "coexist": "并存",
                "existing": "已存在",
                "unrecognized": "移到冗余目录",
                "error": "失败",
                "would_move": "待入库",
                "would_replace": "待替换",
                "would_skip": "保留旧版",
                "would_coexist": "待并存",
            }

            def short_text(value: object, limit: int) -> str:
                text = str(value or "").strip()
                return text if len(text) <= limit else text[: limit - 3] + "…"

            def item_level(action: str) -> str:
                if action == "error":
                    return "error"
                if action in {"unrecognized", "skip", "would_skip"}:
                    return "warning"
                return "info"

            def item_label(action: str) -> str:
                return action_labels.get(action, action or "处理")

            def item_name(item: dict) -> str:
                raw = str(
                    item.get("title")
                    or item.get("target")
                    or item.get("source")
                    or "整理项目"
                ).rstrip("/")
                return short_text(raw.rsplit("/", 1)[-1], 48)

            def episode_code(item: dict) -> str:
                try:
                    season = int(item.get("season") or 1)
                    episode = int(item.get("episode") or 0)
                except (TypeError, ValueError):
                    return ""
                return f"s{season:02d}e{episode:02d}" if episode > 0 else ""

            def recognition_label(item: dict, name: str) -> str:
                type_label = {
                    "movie": "电影",
                    "tv": "剧集",
                    "adult": "小姐姐",
                }.get(str(item.get("media_type") or ""), "")
                details = []
                tmdb_id = str(item.get("tmdb_id") or "").strip()
                if tmdb_id:
                    details.append(f"TMDB {tmdb_id}")
                if type_label:
                    details.append(type_label)
                if item.get("year"):
                    details.append(str(item.get("year")))
                return f"识别：{name}" + (f" → {'，'.join(details)}" if details else "")

            other_items: list[dict] = []
            tv_groups: dict[tuple, dict] = {}
            for item in last_run.get("items") or []:
                title = str(item.get("title") or "").strip()
                code = episode_code(item)
                if item.get("media_type") == "tv" and title and code:
                    key = (
                        title,
                        str(item.get("year") or ""),
                        str(item.get("tmdb_id") or ""),
                    )
                    group = tv_groups.setdefault(
                        key,
                        {
                            "title": title,
                            "year": item.get("year"),
                            "tmdb_id": item.get("tmdb_id"),
                            "items": [],
                        },
                    )
                    group["items"].append(item)
                else:
                    other_items.append(item)

            for item in other_items:
                action = str(item.get("action") or "")
                name = item_name(item)
                if (
                    str(item.get("title") or "").strip()
                    and action not in {"unrecognized", "error"}
                ):
                    self.add_log(
                        recognition_label(item, name),
                        "info",
                        "organizer",
                    )
                self.add_log(
                    f"整理：{name} → {item_label(action)}",
                    item_level(action),
                    "organizer",
                    short_text(item.get("message"), 100),
                )

            for key in sorted(tv_groups):
                group = tv_groups[key]
                title = group["title"]
                fake_item = {
                    "media_type": "tv",
                    "title": title,
                    "year": group.get("year"),
                    "tmdb_id": group.get("tmdb_id"),
                }
                self.add_log(
                    recognition_label(fake_item, short_text(title, 48)),
                    "info",
                    "organizer",
                )
                grouped_actions: dict[str, dict] = {}
                for item in group["items"]:
                    action = str(item.get("action") or "")
                    bucket = grouped_actions.setdefault(
                        action, {"codes": set(), "messages": []}
                    )
                    bucket["codes"].add(episode_code(item))
                    message = short_text(item.get("message"), 100)
                    if message and message not in bucket["messages"]:
                        bucket["messages"].append(message)
                summary_bits: list[str] = []
                for action, bucket in grouped_actions.items():
                    codes = sorted(code for code in bucket["codes"] if code)
                    label = item_label(action)
                    summary_bits.append(f"{label} {len(codes)} 集")
                    self.add_log(
                        f"整理：{short_text(title, 48)} {','.join(codes)} → {label}",
                        item_level(action),
                        "organizer",
                        "；".join(bucket["messages"]),
                    )
                self.add_log(
                    f"剧集完成：{short_text(title, 48)} 共 {len(group['items'])} 集，"
                    + "，".join(summary_bits),
                    "warning"
                    if any(
                        str(item.get("action") or "") in {"error", "unrecognized", "skip"}
                        for item in group["items"]
                    )
                    else "success",
                    "organizer",
                )
            failed = int(last_run.get("failed") or 0)
            summary = (
                f"{mode_label}完成：扫描 {last_run.get('scanned', 0)}，"
                f"入库 {last_run.get('moved', 0)}，替换 {last_run.get('replaced', 0)}，"
                f"并存 {last_run.get('coexisting', 0)}，"
                f"保留旧版 {last_run.get('kept_existing', 0)}，"
                f"SHA1 已存在 {last_run.get('existing_sha1', 0)}，"
                f"同步记录已存在 {last_run.get('existing_synced', 0)}，"
                f"冗余 {last_run.get('unrecognized', 0)}，"
                f"残留目录 {last_run.get('redundant_leftovers', 0)}，失败 {failed}"
            )
            self.add_log(
                summary,
                "error" if failed else "success",
                "organizer",
                "；".join(
                    str(item.get("message") or "")
                    for item in (last_run.get("items") or [])
                    if item.get("action") == "error"
                    and item.get("message")
                )[:1000],
            )
            result = {"config": config, "last_run": last_run}
        finally:
            self.organizer_lock.release()
        self._trigger_incremental_sync_after_organizer(last_run)
        return result

    def _trigger_incremental_sync_after_organizer(self, last_run: dict) -> None:
        changed = sum(
            int(last_run.get(key) or 0)
            for key in (
                "moved",
                "replaced",
                "coexisting",
                "existing_sha1",
                "existing_synced",
                "redundant_leftovers",
            )
        )
        if changed <= 0:
            return
        if not self.run_lock.locked():
            self._start_incremental_sync_after_organizer()
            return

        def wait_and_start() -> None:
            deadline = time.time() + 120
            while time.time() < deadline:
                if self.run_lock.acquire(blocking=False):
                    self.run_lock.release()
                    self._start_incremental_sync_after_organizer()
                    return
                time.sleep(0.1)
            self.add_log(
                "整理后的增量同步等待超时，请稍后手动执行增量同步",
                "warning",
                "sync",
            )

        threading.Thread(
            target=wait_and_start,
            name="strmbank-post-organizer-sync",
            daemon=True,
        ).start()

    def _start_incremental_sync_after_organizer(self) -> None:
        try:
            run_id = self.start_sync("incremental", trigger="manual")
        except ServiceError as exc:
            if exc.code in {"run_busy", "sync_full_required"}:
                logger.info("整理后增量同步未启动：%s", exc)
            else:
                self.add_log(
                    f"整理后启动增量同步失败：{exc}",
                    "warning",
                    "sync",
                )
            return
        self.add_log(
            f"整理完成，已启动增量同步生成 STRM（任务 #{run_id}）",
            "info",
            "sync",
        )

    def upload_logo(self, data_url: object) -> dict:
        if not isinstance(data_url, str):
            raise ServiceError("请选择图片文件")
        match = re.fullmatch(
            r"data:image/(png|jpeg|webp|gif);base64,([A-Za-z0-9+/=\r\n]+)", data_url
        )
        if not match:
            raise ServiceError("仅支持 PNG、JPG、WebP、GIF 图片")
        mime = match.group(1)
        encoded = match.group(2)
        if len(encoded) > int(MAX_LOGO_BYTES * 1.5):
            raise ServiceError("图片大小请控制在 2 MB 以内", 413, "logo_too_large")
        try:
            data = base64.b64decode(encoded, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ServiceError("图片数据有误") from exc
        if not data:
            raise ServiceError("图片数据为空")
        if len(data) > MAX_LOGO_BYTES:
            raise ServiceError("图片大小请控制在 2 MB 以内", 413, "logo_too_large")

        magic_ok = {
            "png": data.startswith(b"\x89PNG\r\n\x1a\n"),
            "jpeg": data.startswith(b"\xff\xd8\xff"),
            "gif": data.startswith((b"GIF87a", b"GIF89a")),
            "webp": len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP",
        }
        if not magic_ok[mime]:
            raise ServiceError("图片内容与格式不符")
        suffix = {"png": ".png", "jpeg": ".jpg", "webp": ".webp", "gif": ".gif"}[mime]
        filename = f"logo-{uuid.uuid4().hex[:10]}{suffix}"
        target = self.config.logo_dir / filename
        target.write_bytes(data)

        with self.db() as conn:
            previous = _meta(conn).get("logo_file", "")
            _set_meta(conn, "logo_file", filename)
        if previous and previous != filename:
            self._remove_logo_file(previous)
        return self.get_settings()

    def reset_logo(self) -> dict:
        with self.db() as conn:
            previous = _meta(conn).get("logo_file", "")
            _set_meta(conn, "logo_file", "")
        if previous:
            self._remove_logo_file(previous)
        return self.get_settings()

    def _remove_logo_file(self, filename: str) -> None:
        try:
            target = self.logo_disk_path(filename)
            if target:
                target.unlink(missing_ok=True)
        except OSError:
            logger.warning("清理旧 Logo 文件未完成：%s", filename)

    def logo_disk_path(self, filename: str) -> Path | None:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,90}\.(?:png|jpg|jpeg|webp|gif)", filename):
            return None
        root = self.config.logo_dir.resolve()
        candidate = root / filename
        try:
            if not candidate.exists() or not candidate.is_file():
                return None
            resolved = candidate.resolve()
            resolved.relative_to(root)
            return resolved
        except (OSError, ValueError):
            return None

    # ------------------------------------------------------------------ libraries
    def _active_ids(self) -> tuple[int | None, int | None]:
        with self._state_lock:
            return self.active_library_id, self.active_run_id

    def _public_library(self, row: sqlite3.Row | dict, active_id: int | None) -> dict:
        data = dict(row)
        library_id = data["id"]
        secret = data.pop("source_password", "")
        data["source_password_set"] = bool(secret)
        for key in ("overwrite", "delete_orphans", "enabled"):
            data[key] = bool(data.get(key, 0))
        data["artifact_count"] = int(data.get("artifact_count", 0))
        data["is_running"] = library_id == active_id
        return data

    def list_libraries(self) -> list[dict]:
        active_id, _ = self._active_ids()
        with self.db() as conn:
            rows = conn.execute(
                "SELECT l.*, (SELECT COUNT(*) FROM artifacts a WHERE a.library_id = l.id) "
                "AS artifact_count FROM libraries l ORDER BY l.id DESC"
            ).fetchall()
        return [self._public_library(row, active_id) for row in rows]

    def get_library(self, library_id: int) -> dict | None:
        active_id, _ = self._active_ids()
        with self.db() as conn:
            row = conn.execute(
                "SELECT l.*, (SELECT COUNT(*) FROM artifacts a WHERE a.library_id = l.id) "
                "AS artifact_count FROM libraries l WHERE l.id = ?",
                (library_id,),
            ).fetchone()
        return self._public_library(row, active_id) if row else None

    def _normalize_library(self, payload: dict, existing: dict | None) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("提交的数据格式有误")

        def field(key: str, default=None):
            if key in payload:
                return payload[key]
            if existing is not None:
                return existing.get(key, default)
            return default

        name_raw = field("name")
        if not isinstance(name_raw, str):
            raise ServiceError("请填写媒体库名称")
        name = name_raw.strip()
        if not 1 <= len(name) <= 80:
            raise ServiceError("媒体库名称长度需为 1–80 个字符")

        try:
            source_type, source_url, source_path = validate_source_settings(
                field("source_type", "openlist"),
                field("source_url", ""),
                field("source_path", "/"),
            )
            output_dir = resolve_under(self.config.media_root, field("output_dir"), "STRM 输出目录")
            if source_type == "p115":
                base_url = ""
                query_string = ""
            else:
                base_url = normalize_http_url(field("base_url"), "媒体源地址")
                query_string = normalize_query(field("query_string", ""))
            extensions = normalize_extensions(field("extensions", DEFAULT_EXTENSIONS))
            image_extensions = normalize_optional_extensions(
                field("image_extensions", DEFAULT_IMAGE_EXTENSIONS), "媒体图片后缀"
            )
            data_extensions = normalize_optional_extensions(
                field("data_extensions", DEFAULT_DATA_EXTENSIONS), "数据文件后缀"
            )
            patterns = normalize_patterns(field("exclude_patterns", ""))
        except (GenerationError, SourceError) as exc:
            raise ServiceError(str(exc)) from exc

        video_suffixes = parse_extensions(extensions)
        image_suffixes = parse_extensions(image_extensions)
        data_suffixes = parse_extensions(data_extensions)
        if (
            video_suffixes & image_suffixes
            or video_suffixes & data_suffixes
            or image_suffixes & data_suffixes
        ):
            raise ServiceError("请确保视频文件后缀、媒体图片后缀与数据文件后缀互不重复")

        source_username_raw = field("source_username", "")
        if source_username_raw is None:
            source_username_raw = ""
        if not isinstance(source_username_raw, str):
            raise ServiceError("来源用户名格式有误")
        source_username = source_username_raw.strip()
        if len(source_username) > 128 or any(ch in source_username for ch in "\r\n"):
            raise ServiceError("来源用户名请控制在 128 个字符以内")

        secret_raw = payload.get("source_password", "")
        if secret_raw is None:
            secret_raw = ""
        if not isinstance(secret_raw, str):
            raise ServiceError("来源密码格式有误")
        clear_secret = payload.get("clear_source_password", False)
        if not isinstance(clear_secret, bool):
            raise ServiceError("clear_source_password 需为布尔值")
        type_changed = existing is not None and existing.get("source_type") != source_type
        if existing is None:
            source_password = secret_raw
        elif type_changed:
            source_password = "" if clear_secret else secret_raw
        elif clear_secret:
            source_password = ""
        elif secret_raw:
            source_password = secret_raw
        else:
            source_password = str(existing.get("source_password") or "")
        max_secret_length = 8192 if source_type == "p115" else 512
        if len(source_password) > max_secret_length:
            raise ServiceError(
                "115 Cookies 过长，请控制在 8192 个字符以内"
                if source_type == "p115"
                else "来源密码请控制在 512 个字符以内"
            )

        url_mode = field("url_mode", "direct")
        if source_type == "p115":
            source_url = ""
            source_username = ""
            query_string = ""
            url_mode = "gateway"
            source_password = " ".join(source_password.split())
            if not source_password and not self._p115_account_exists():
                raise ServiceError("请先在左侧「账号登陆」中扫码登录 115 账号")
        elif url_mode not in {"direct", "gateway"}:
            raise ServiceError("链接模式有误")

        flags: dict[str, bool] = {}
        for key, default in (
            ("overwrite", True),
            ("delete_orphans", False),
            ("enabled", True),
        ):
            value = field(key, default)
            if not isinstance(value, bool):
                raise ServiceError(f"字段 {key} 需为布尔值")
            flags[key] = value

        interval_raw = field("interval_minutes", 0)
        if isinstance(interval_raw, bool):
            raise ServiceError("自动生成周期需为整数分钟")
        if isinstance(interval_raw, int):
            interval = interval_raw
        elif isinstance(interval_raw, str) and interval_raw.strip().isdigit():
            interval = int(interval_raw.strip())
        else:
            raise ServiceError("自动生成周期需为整数分钟")
        if not 0 <= interval <= 10080:
            raise ServiceError("自动生成周期需在 0–10080 分钟之间")

        current_id = existing["id"] if existing else None
        normalized_output = os.path.normcase(os.path.normpath(str(output_dir)))
        with self.db() as conn:
            rows = conn.execute("SELECT id, name, output_dir FROM libraries").fetchall()
        for row in rows:
            if row["id"] == current_id:
                continue
            other = os.path.normcase(os.path.normpath(row["output_dir"]))
            if other == normalized_output:
                raise ServiceError(
                    f"该输出目录已被媒体库「{row['name']}」使用，请为每个媒体库分配独立目录",
                    409,
                    "output_conflict",
                )

        return {
            "name": name,
            "source_type": source_type,
            "source_url": source_url,
            "source_path": source_path,
            "source_username": source_username,
            "source_password": source_password,
            "output_dir": str(output_dir),
            "base_url": base_url,
            "query_string": query_string,
            "url_mode": url_mode,
            "extensions": extensions,
            "image_extensions": image_extensions,
            "data_extensions": data_extensions,
            "exclude_patterns": "\n".join(patterns),
            "overwrite": flags["overwrite"],
            "delete_orphans": flags["delete_orphans"],
            "enabled": flags["enabled"],
            "interval_minutes": interval,
        }

    def create_library(self, payload: dict) -> dict:
        data = self._normalize_library(payload, None)
        now = utc_now()
        with self.db() as conn:
            cursor = conn.execute(
                "INSERT INTO libraries (name, source_type, source_url, source_path, source_username, "
                "source_password, output_dir, base_url, query_string, url_mode, extensions, "
                "image_extensions, data_extensions, exclude_patterns, overwrite, delete_orphans, enabled, interval_minutes, "
                "last_status, last_message, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'never', '', ?, ?)",
                (
                    data["name"],
                    data["source_type"],
                    data["source_url"],
                    data["source_path"],
                    data["source_username"],
                    data["source_password"],
                    data["output_dir"],
                    data["base_url"],
                    data["query_string"],
                    data["url_mode"],
                    data["extensions"],
                    data["image_extensions"],
                    data["data_extensions"],
                    data["exclude_patterns"],
                    int(data["overwrite"]),
                    int(data["delete_orphans"]),
                    int(data["enabled"]),
                    data["interval_minutes"],
                    now,
                    now,
                ),
            )
            library_id = int(cursor.lastrowid)
        library = self.get_library(library_id)
        assert library is not None
        return library

    def update_library(self, library_id: int, payload: dict) -> dict:
        existing = self.get_library(library_id)
        if not existing:
            raise ServiceError("媒体库不存在", 404, "not_found")
        if existing["is_running"]:
            raise ServiceError("该媒体库正在生成，请等待当前任务完成", 409, "library_running")
        with self.db() as conn:
            raw_row = conn.execute(
                "SELECT * FROM libraries WHERE id = ?", (library_id,)
            ).fetchone()
        if not raw_row:
            raise ServiceError("媒体库不存在", 404, "not_found")
        merge_source = dict(raw_row)
        for key in ("overwrite", "delete_orphans", "enabled"):
            merge_source[key] = bool(merge_source.get(key, 0))
        data = self._normalize_library(payload, merge_source)
        now = utc_now()
        with self.db() as conn:
            conn.execute(
                "UPDATE libraries SET name = ?, source_type = ?, source_url = ?, source_path = ?, "
                "source_username = ?, source_password = ?, output_dir = ?, base_url = ?, "
                "query_string = ?, url_mode = ?, extensions = ?, image_extensions = ?, "
                "data_extensions = ?, exclude_patterns = ?, "
                "overwrite = ?, delete_orphans = ?, enabled = ?, interval_minutes = ?, "
                "updated_at = ? WHERE id = ?",
                (
                    data["name"],
                    data["source_type"],
                    data["source_url"],
                    data["source_path"],
                    data["source_username"],
                    data["source_password"],
                    data["output_dir"],
                    data["base_url"],
                    data["query_string"],
                    data["url_mode"],
                    data["extensions"],
                    data["image_extensions"],
                    data["data_extensions"],
                    data["exclude_patterns"],
                    int(data["overwrite"]),
                    int(data["delete_orphans"]),
                    int(data["enabled"]),
                    data["interval_minutes"],
                    now,
                    library_id,
                ),
            )
            if data["output_dir"] != existing["output_dir"]:
                conn.execute("DELETE FROM artifacts WHERE library_id = ?", (library_id,))
        library = self.get_library(library_id)
        assert library is not None
        return library

    def delete_library(self, library_id: int) -> None:
        existing = self.get_library(library_id)
        if not existing:
            raise ServiceError("媒体库不存在", 404, "not_found")
        if existing["is_running"]:
            raise ServiceError("该媒体库正在生成，请等待当前任务完成", 409, "library_running")
        with self.db() as conn:
            conn.execute("DELETE FROM libraries WHERE id = ?", (library_id,))

    # ------------------------------------------------------------------ media sync
    def browse_local_directories(self, path: str, parent: bool = False) -> dict:
        media_root = self.config.media_root.resolve()
        raw = str(path or "").strip()
        if not raw:
            current = media_root
        else:
            candidate = Path(raw).expanduser()
            if not candidate.is_absolute():
                candidate = media_root / candidate
            try:
                current = candidate.resolve(strict=False)
            except OSError as exc:
                raise ServiceError("目录路径格式有误") from exc
            while not current.is_dir():
                if current.parent == current:
                    break
                current = current.parent
            if not current.is_dir():
                raise ServiceError("目录读取失败，请检查目录权限")
        if parent and current.parent != current:
            current = current.parent
        directories: list[dict] = []
        file_count = 0
        unreadable = 0
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    try:
                        if not entry.is_dir(follow_symlinks=True):
                            file_count += 1
                            continue
                    except OSError:
                        unreadable += 1
                        continue
                    directories.append(
                        {"name": entry.name, "path": str(Path(entry.path))}
                    )
        except OSError as exc:
            raise ServiceError("目录读取失败，请检查目录权限") from exc
        directories.sort(key=lambda item: item["name"].lower())
        return {
            "path": str(current),
            "media_root": str(media_root),
            "parent": None if current.parent == current else str(current.parent),
            "directories": directories,
            "entry_counts": {
                "files": file_count,
                "blocked_links": 0,
                "unreadable": unreadable,
            },
        }

    def browse_p115_directories(
        self, path: str, cid: int | str | None = None, refresh: bool = False
    ) -> dict:
        cookies = self.p115_cookies()
        if not cookies:
            raise ServiceError(
                "请先在左侧「账号登陆」中登录 115 账号", 409, "p115_not_logged_in"
            )
        try:
            return browse_p115_directories_in_cloud(cookies, path, cid, refresh=refresh)
        except SourceError as exc:
            raise ServiceError(str(exc), 502, "p115_browse_failed") from exc

    @staticmethod
    def _write_sync_state(conn: sqlite3.Connection, state: dict) -> None:
        keys = (
            "id",
            "last_event_id",
            "last_event_time",
            "full_last_at",
            "full_last_status",
            "full_last_message",
            "full_ok_at",
            "incremental_last_at",
            "incremental_last_status",
            "incremental_last_message",
            "cron_last_run_at",
            "updated_at",
        )
        conn.execute(
            "INSERT INTO media_sync_state ("
            + ", ".join(keys)
            + ") VALUES ("
            + ", ".join("?" for _ in keys)
            + ") ON CONFLICT(id) DO UPDATE SET "
            + ", ".join(f"{key} = excluded.{key}" for key in keys if key != "id"),
            tuple(state.get(key) for key in keys),
        )

    def _store_sync_outcome(
        self,
        conn: sqlite3.Connection,
        mode: str,
        status: str,
        message: str,
        *,
        checkpoint_id: int | None = None,
        checkpoint_time: int | None = None,
    ) -> None:
        row = conn.execute(
            "SELECT * FROM media_sync_state WHERE id = 1"
        ).fetchone()
        state = _empty_sync_state()
        if row:
            state.update(dict(row))
        now = utc_now()
        state["id"] = 1
        state["updated_at"] = now
        if mode == "full":
            state["full_last_at"] = now
            state["full_last_status"] = status
            state["full_last_message"] = message[:500]
            if status == "success":
                state["full_ok_at"] = now
        else:
            state["incremental_last_at"] = now
            state["incremental_last_status"] = status
            state["incremental_last_message"] = message[:500]
        if status == "success":
            if checkpoint_id is not None:
                state["last_event_id"] = int(checkpoint_id)
            if checkpoint_time is not None:
                state["last_event_time"] = int(checkpoint_time)
        self._write_sync_state(conn, state)

    def _default_sync_config(self) -> dict:
        return {
            "source_path": "/",
            "output_dir": str(self.config.media_root),
            "extensions": DEFAULT_EXTENSIONS,
            "image_extensions": DEFAULT_IMAGE_EXTENSIONS,
            "data_extensions": DEFAULT_DATA_EXTENSIONS,
            "cron_expression": "",
            "saved": False,
            "updated_at": None,
        }

    def get_sync_config(self) -> dict:
        with self.db() as conn:
            row = conn.execute(
                "SELECT * FROM media_sync_config WHERE id = 1"
            ).fetchone()
        if not row:
            return self._default_sync_config()
        config = {
            key: row[key]
            for key in (
                "source_path",
                "output_dir",
                "extensions",
                "image_extensions",
                "data_extensions",
                "cron_expression",
            )
        }
        config["saved"] = True
        config["updated_at"] = row["updated_at"]
        return config

    def _resolve_sync_output_directory(self, raw: object) -> Path:
        value = str(raw or "").strip()
        if not value:
            raise GenerationError("请填写本地媒体目录")
        legacy_prefix = "/app/media"
        if value == legacy_prefix or value.startswith(legacy_prefix + "/"):
            relative = value[len(legacy_prefix):].lstrip("/")
            value = str(self.config.media_root / relative if relative else self.config.media_root)
        candidate = Path(value).expanduser()
        if not candidate.is_absolute():
            candidate = self.config.media_root / candidate
        try:
            resolved = candidate.resolve(strict=False)
        except OSError as exc:
            raise GenerationError("本地媒体目录路径有误") from exc
        if resolved.exists() and not resolved.is_dir():
            raise GenerationError("本地媒体目录需为文件夹")
        return resolved

    def _normalize_sync_config(self, payload: dict) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("提交的数据格式有误")
        source_raw = payload.get("source_path")
        if not isinstance(source_raw, str) or not source_raw.strip():
            raise ServiceError("请填写 115 来源路径")
        output_raw = payload.get("output_dir")
        if not isinstance(output_raw, str) or not output_raw.strip():
            raise ServiceError("请填写本地媒体目录")
        try:
            source_path = normalize_source_path(source_raw)
            output_dir = self._resolve_sync_output_directory(output_raw)
            extensions = normalize_extensions(
                payload.get("extensions", DEFAULT_EXTENSIONS)
            )
            image_extensions = normalize_optional_extensions(
                payload.get("image_extensions", DEFAULT_IMAGE_EXTENSIONS),
                "媒体图片后缀",
            )
            data_extensions = normalize_optional_extensions(
                payload.get("data_extensions", DEFAULT_DATA_EXTENSIONS),
                "数据文件后缀",
            )
            cron_expression = normalize_cron_expression(
                payload.get("cron_expression", "")
            )
        except (CronError, GenerationError, SourceError) as exc:
            raise ServiceError(str(exc)) from exc

        video_suffixes = parse_extensions(extensions)
        image_suffixes = parse_extensions(image_extensions)
        data_suffixes = parse_extensions(data_extensions)
        if (
            video_suffixes & image_suffixes
            or video_suffixes & data_suffixes
            or image_suffixes & data_suffixes
        ):
            raise ServiceError("请确保视频文件后缀、媒体图片后缀与数据文件后缀互不重复")
        return {
            "source_path": source_path,
            "output_dir": str(output_dir),
            "extensions": extensions,
            "image_extensions": image_extensions,
            "data_extensions": data_extensions,
            "cron_expression": cron_expression,
        }

    def update_sync_config(self, payload: dict) -> dict:
        if not self.run_lock.acquire(blocking=False):
            raise ServiceError("已有任务在运行，请等待当前任务完成", 409, "run_busy")
        try:
            if not isinstance(payload, dict):
                raise ServiceError("提交的数据格式有误")
            with self.db() as conn:
                existing = conn.execute(
                    "SELECT source_path, output_dir, extensions, image_extensions, "
                    "data_extensions, cron_expression "
                    "FROM media_sync_config WHERE id = 1"
                ).fetchone()
            normalized_payload = dict(payload)
            if "cron_expression" not in normalized_payload:
                normalized_payload["cron_expression"] = (
                    existing["cron_expression"] if existing else ""
                )
            data = self._normalize_sync_config(normalized_payload)
            now = utc_now()
            with self.db() as conn:
                changed = existing is None
                if existing is not None:
                    changed = (
                        str(existing["source_path"]) != str(data["source_path"])
                        or str(existing["output_dir"]) != str(data["output_dir"])
                    )
                    if not changed:
                        for key in ("extensions", "image_extensions", "data_extensions"):
                            if parse_extensions(existing[key] or "") != parse_extensions(
                                data[key] or ""
                            ):
                                changed = True
                                break
                conn.execute(
                    "INSERT INTO media_sync_config (id, source_path, output_dir, "
                    "extensions, image_extensions, data_extensions, cron_expression, "
                    "updated_at) VALUES (1, ?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(id) DO UPDATE SET "
                    "source_path = excluded.source_path, output_dir = excluded.output_dir, "
                    "extensions = excluded.extensions, "
                    "image_extensions = excluded.image_extensions, "
                    "data_extensions = excluded.data_extensions, "
                    "cron_expression = excluded.cron_expression, "
                    "updated_at = excluded.updated_at",
                    (
                        data["source_path"],
                        data["output_dir"],
                        data["extensions"],
                        data["image_extensions"],
                        data["data_extensions"],
                        data["cron_expression"],
                        now,
                    ),
                )
                if changed:
                    conn.execute("DELETE FROM media_sync_state WHERE id = 1")
                    conn.execute("DELETE FROM media_sync_entries")
            return self.sync_overview()
        finally:
            self.run_lock.release()

    def update_sync_cron(self, payload: dict) -> dict:
        if not isinstance(payload, dict):
            raise ServiceError("提交的数据格式有误")
        raw = payload.get("cron_expression", "")
        if not isinstance(raw, str):
            raise ServiceError("Cron 表达式格式有误")
        try:
            cron_expression = normalize_cron_expression(raw)
        except CronError as exc:
            raise ServiceError(str(exc)) from exc
        if not self.run_lock.acquire(blocking=False):
            raise ServiceError("已有任务在运行，请等待当前任务完成", 409, "run_busy")
        try:
            with self.db() as conn:
                existing = conn.execute(
                    "SELECT id FROM media_sync_config WHERE id = 1"
                ).fetchone()
                if not existing:
                    raise ServiceError(
                        "请先保存媒体同步设置", 409, "sync_config_required"
                    )
                conn.execute(
                    "UPDATE media_sync_config SET cron_expression = ?, updated_at = ? "
                    "WHERE id = 1",
                    (cron_expression, utc_now()),
                )
            return self.sync_overview()
        finally:
            self.run_lock.release()

    def preview_sync_cron(self, expression: str) -> list[str]:
        if not isinstance(expression, str):
            raise ServiceError("Cron 表达式格式有误")
        try:
            normalized = normalize_cron_expression(expression)
        except CronError as exc:
            raise ServiceError(str(exc)) from exc
        if not normalized:
            return []
        try:
            return [
                item.isoformat()
                for item in cron_next_runs(normalized, datetime.now().astimezone(), 5)
            ]
        except CronError as exc:
            raise ServiceError(str(exc)) from exc

    def sync_overview(self) -> dict:
        config = self.get_sync_config()
        with self.db() as conn:
            state_row = conn.execute(
                "SELECT * FROM media_sync_state WHERE id = 1"
            ).fetchone()
            counts = {"video": 0, "image": 0, "data": 0}
            for row in conn.execute(
                "SELECT kind, COUNT(*) AS count FROM media_sync_entries GROUP BY kind"
            ):
                counts[str(row["kind"])] = int(row["count"])
        state = _empty_sync_state()
        if state_row:
            state.update(dict(state_row))
        state["entries"] = {
            "video": counts.get("video", 0),
            "image": counts.get("image", 0),
            "data": counts.get("data", 0),
            "total": sum(counts.values()),
        }
        next_runs: list[str] = []
        expression = str(config.get("cron_expression") or "")
        if expression:
            try:
                next_runs = [
                    item.isoformat()
                    for item in cron_next_runs(
                        expression, datetime.now().astimezone(), 5
                    )
                ]
            except CronError:
                next_runs = []
        return {
            "config": config,
            "state": state,
            "cron_next_runs": next_runs,
            "active_run_id": self.active_run_id,
            "p115_logged_in": bool(self.p115_account_state().get("logged_in")),
        }

    def start_sync(self, mode: str, trigger: str = "manual") -> int:
        if mode not in {"full", "incremental"}:
            raise ServiceError("同步模式有误")
        if trigger not in {"manual", "schedule"}:
            raise ServiceError("触发方式有误")
        if not self.run_lock.acquire(blocking=False):
            raise ServiceError("已有任务在运行，请等待当前任务完成", 409, "run_busy")
        run_id: int | None = None
        run_mode = "sync_full" if mode == "full" else "sync_incremental"
        try:
            with self.db() as conn:
                config = conn.execute(
                    "SELECT * FROM media_sync_config WHERE id = 1"
                ).fetchone()
                if not config:
                    raise ServiceError(
                        "请先保存媒体同步设置", 409, "sync_config_required"
                    )
                state = conn.execute(
                    "SELECT full_ok_at FROM media_sync_state WHERE id = 1"
                ).fetchone()
                if mode == "incremental" and not (state and state["full_ok_at"]):
                    raise ServiceError(
                        "请先完成一次全量同步，再执行增量同步", 409, "sync_full_required"
                    )
                if not self.p115_cookies():
                    raise ServiceError(
                        "请先在左侧「账号登陆」中登录 115 账号", 409, "p115_not_logged_in"
                    )
                gateway = _meta(conn).get("gateway_public_url", "")
                if not gateway:
                    raise ServiceError(
                        "播放网关地址尚未设置，请先在设置中填写播放网关地址",
                        409,
                        "gateway_not_configured",
                    )
                now = utc_now()
                cursor = conn.execute(
                    "INSERT INTO runs (library_id, library_name, mode, status, \"trigger\", started_at) "
                    "VALUES (NULL, ?, ?, 'running', ?, ?)",
                    ("115 媒体同步", run_mode, trigger, now),
                )
                run_id = int(cursor.lastrowid)
            with self._state_lock:
                self.active_library_id = None
                self.active_run_id = run_id
            worker = threading.Thread(
                target=self._sync_worker,
                args=(run_id, mode),
                name=f"strmbank-sync-{run_id}",
                daemon=True,
            )
            worker.start()
            self.add_log(
                "开始全量同步" if mode == "full" else "开始增量同步",
                "info",
                "sync",
            )
            return run_id
        except Exception:
            with self._state_lock:
                self.active_library_id = None
                self.active_run_id = None
            if run_id is not None:
                try:
                    with self.db() as conn:
                        message = "同步任务未能启动"
                        conn.execute(
                            "UPDATE runs SET status = 'failed', finished_at = ?, message = ? "
                            "WHERE id = ?",
                            (utc_now(), message, run_id),
                        )
                        self._store_sync_outcome(conn, mode, "failed", message)
                except sqlite3.Error:
                    logger.exception("同步任务 #%s 的启动失败状态未能写入", run_id)
            self.run_lock.release()
            raise

    def _sync_worker(self, run_id: int, mode: str) -> None:
        full = mode == "full"
        sync_label = "全量同步" if full else "增量同步"
        final_status = "failed"
        try:
            with self.db() as conn:
                config_row = conn.execute(
                    "SELECT * FROM media_sync_config WHERE id = 1"
                ).fetchone()
                if not config_row:
                    raise ServiceError(
                        "请先保存媒体同步设置", 409, "sync_config_required"
                    )
                config = dict(config_row)
                state_row = conn.execute(
                    "SELECT * FROM media_sync_state WHERE id = 1"
                ).fetchone()
                state = _empty_sync_state()
                if state_row:
                    state.update(dict(state_row))
                entries = [
                    dict(entry)
                    for entry in conn.execute(
                        "SELECT * FROM media_sync_entries"
                    ).fetchall()
                ]
                meta = _meta(conn)
                gateway_public_url = meta.get("gateway_public_url", "")
                strm_format = meta.get("strm_format") or DEFAULT_STRM_FORMAT
                strm_keep_ext = (
                    str(meta.get("strm_keep_ext") or DEFAULT_STRM_KEEP_EXT).lower()
                    != "false"
                )
                strm_exist = meta.get("strm_exist") or DEFAULT_STRM_EXIST
            cookies = self.p115_cookies()
            if not cookies:
                raise ServiceError(
                    "请先在左侧「账号登陆」中登录 115 账号", 409, "p115_not_logged_in"
                )
            output_root = self._resolve_sync_output_directory(
                config["output_dir"]
            )
            video_extensions = parse_extensions(config["extensions"])
            image_extensions = parse_extensions(config["image_extensions"])
            data_extensions = parse_extensions(config["data_extensions"])
            sync_settings = {
                "source_path": config["source_path"],
                "exclude_patterns": "",
                "overwrite": True,
            }
            checkpoint_time = int(state.get("last_event_time") or 0)
            checkpoint_event_id = int(state.get("last_event_id") or 0)
            mode_label = "全量" if full else "增量"
            logger.debug(
                "%s同步配置：来源 %s，输出目录 %s，视频后缀 %s，图片后缀 %s，数据后缀 %s",
                mode_label,
                config["source_path"],
                output_root,
                ",".join(sorted(video_extensions)) or "无",
                ",".join(sorted(image_extensions)) or "无",
                ",".join(sorted(data_extensions)) or "无",
            )
            scan_entries: list[dict] | None = None
            if full:
                self.add_log(
                    f"正在扫描 115 当前目录：{config['source_path']}",
                    "info",
                    "sync",
                )
                try:
                    files = list_p115_entries_webapi(
                        cookies, config["source_path"]
                    )
                except SourceError as exc:
                    logger.warning(
                        "115 目录网页接口扫描失败，尝试原扫描接口：%s",
                        exc,
                    )
                    try:
                        files = list_p115_entries(
                            {
                                "source_password": cookies,
                                "source_path": config["source_path"],
                            }
                        )
                    except SourceError as fallback_exc:
                        raise ServiceError(
                            f"115 目录扫描失败：{exc}；备用接口：{fallback_exc}",
                            502,
                            "sync_scan_failed",
                        ) from fallback_exc
                scan_time = int(time.time())
                scan_entries = [
                    {
                        "id": index,
                        "file_id": str(item.get("file_id") or f"scan:{item['path']}"),
                        "type": 2,
                        "file_name": str(item["path"]).rsplit("/", 1)[-1],
                        "update_time": scan_time,
                        "sha1": str(item.get("sha1") or ""),
                        "_rel_path": str(item["path"]),
                        "_pickcode": str(item.get("pickcode") or ""),
                    }
                    for index, item in enumerate(files, start=1)
                ]
                self.add_log(
                    f"全量同步扫描完成：发现 {len(scan_entries)} 个文件，开始生成并核对 STRM 与媒体文件",
                    "info",
                    "sync",
                )
            else:
                self.add_log(
                    f"正在读取 115 生活日志：增量模式，从检查点时间 {checkpoint_time} 开始",
                    "info",
                    "sync",
                )
            last_progress_log = [0.0]

            def report_sync_progress(info: dict) -> None:
                now = time.monotonic()
                stage = str(info.get("stage") or "progress")
                if stage == "progress" and now - last_progress_log[0] < 3.0:
                    return
                last_progress_log[0] = now
                message = (
                    (
                        f"全量扫描进度：已处理 {info.get('events', 0)} 个文件，"
                        if full
                        else f"同步进度：已读取 {info.get('events', 0)} 条生活日志，"
                    )
                    +
                    f"新增 {info.get('created', 0)}，更新 {info.get('updated', 0)}，"
                    f"跳过 {info.get('skipped', 0)}，删除 {info.get('deleted', 0)}，"
                    f"失败 {info.get('failed', 0)}"
                )
                if info.get("issues"):
                    message += f"，提示 {info.get('issues')} 条"
                self.add_log(message, "info" if not info.get("failed") else "warning", "sync")

            source = p115_sync.open_source(cookies)
            result = p115_sync.sync_media(
                source,
                sync_settings,
                entries,
                full=full,
                checkpoint_time=checkpoint_time,
                gateway_public_url=gateway_public_url,
                output_root=output_root,
                video_extensions=video_extensions,
                image_extensions=image_extensions,
                data_extensions=data_extensions,
                strm_format=strm_format,
                strm_keep_ext=strm_keep_ext,
                strm_exist=strm_exist,
                progress=report_sync_progress,
                scan_entries=scan_entries,
                checkpoint_id=checkpoint_event_id,
            )
            if not full and int(result.get("delete_events") or 0) > 0:
                try:
                    actual_files = list_p115_entries_webapi(
                        cookies, config["source_path"]
                    )
                except SourceError as exc:
                    logger.warning("增量删除后的 115 目录核对失败：%s", exc)
                    result.setdefault("issues", []).append(
                        f"115 删除后的目录核对失败：{exc}"
                    )
                else:
                    actual_rels = {
                        str(item.get("path") or "").strip().strip("/")
                        for item in actual_files
                    }
                    tracked: dict[str, dict] = {
                        str(entry.get("file_id") or ""): dict(entry)
                        for entry in entries
                        if str(entry.get("file_id") or "")
                    }
                    for entry in result.get("entries_upserted") or []:
                        file_id = str(entry.get("file_id") or "")
                        if file_id:
                            tracked[file_id] = dict(entry)
                    for file_id in result.get("entries_removed") or []:
                        tracked.pop(str(file_id), None)
                    reconciled = p115_sync.reconcile_missing_entries(
                        output_root,
                        list(tracked.values()),
                        actual_rels,
                    )
                    removed_ids = {
                        str(file_id)
                        for file_id in reconciled.get("entries_removed") or []
                    }
                    if removed_ids:
                        result["entries_removed"] = list(
                            dict.fromkeys(
                                [
                                    *(result.get("entries_removed") or []),
                                    *removed_ids,
                                ]
                            )
                        )
                        result["entries_upserted"] = [
                            entry
                            for entry in result.get("entries_upserted") or []
                            if str(entry.get("file_id") or "") not in removed_ids
                        ]
                        result["deleted"] = int(result.get("deleted") or 0) + int(
                            reconciled.get("deleted") or 0
                        )
                    result["failed"] = int(result.get("failed") or 0) + int(
                        reconciled.get("failed") or 0
                    )
                    result.setdefault("issues", []).extend(
                        reconciled.get("issues") or []
                    )
                    if removed_ids:
                        self.add_log(
                            f"增量删除核对完成：清理 {reconciled.get('deleted', 0)} 个本地 STRM/媒体文件，"
                            f"移除 {len(removed_ids)} 条失效同步记录",
                            "info",
                            "sync",
                        )
            status = "success"
            final_status = status
            if result.get("failed", 0) > 0:
                touched = (
                    result.get("created", 0)
                    + result.get("updated", 0)
                    + result.get("skipped", 0)
                    + result.get("deleted", 0)
                )
                status = "partial" if touched > 0 else "failed"
                final_status = status
            message = _summarize_sync_result(result, full)
            issues = result.get("issues", [])[:60]
            now = utc_now()
            checkpoint_id: int | None = None
            checkpoint_time: int | None = None
            if status == "success":
                if full:
                    checkpoint_id = int(result.get("checkpoint_id") or 0)
                    checkpoint_time = int(
                        max(
                            int(state.get("last_event_time") or 0),
                            int(result.get("checkpoint_time") or 0),
                            int(time.time())
                            if not result.get("checkpoint_time")
                            else 0,
                        )
                    )
                else:
                    checkpoint_id = max(
                        int(result.get("checkpoint_id") or 0),
                        int(state.get("last_event_id") or 0),
                    )
                    checkpoint_time = max(
                        int(result.get("checkpoint_time") or 0),
                        int(state.get("last_event_time") or 0),
                    )
            with self.db() as conn:
                for file_id in result.get("entries_removed", []):
                    conn.execute(
                        "DELETE FROM media_sync_entries WHERE file_id = ?",
                        (str(file_id),),
                    )
                for entry in result.get("entries_upserted", []):
                    conn.execute(
                        "INSERT INTO media_sync_entries (file_id, source_rel, output_rel, "
                        "kind, pickcode, sha1, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?) "
                        "ON CONFLICT(file_id) DO UPDATE SET "
                        "source_rel = excluded.source_rel, output_rel = excluded.output_rel, "
                        "kind = excluded.kind, pickcode = excluded.pickcode, "
                        "sha1 = excluded.sha1, updated_at = excluded.updated_at",
                        (
                            str(entry["file_id"]),
                            entry["source_rel"],
                            entry["output_rel"],
                            entry["kind"],
                            entry.get("pickcode", ""),
                            entry.get("sha1", ""),
                            entry.get("updated_at") or now,
                        ),
                    )
                self._store_sync_outcome(
                    conn,
                    mode,
                    status,
                    message,
                    checkpoint_id=checkpoint_id,
                    checkpoint_time=checkpoint_time,
                )
                conn.execute(
                    "UPDATE runs SET status = ?, finished_at = ?, total = ?, created = ?, "
                    "updated = ?, skipped = ?, conflicts = ?, deleted = ?, failed = ?, "
                    "message = ?, errors_json = ? WHERE id = ?",
                    (
                        status,
                        now,
                        result.get("events", 0),
                        result.get("created", 0),
                        result.get("updated", 0),
                        result.get("skipped", 0),
                        result.get("conflicts", 0),
                        result.get("deleted", 0),
                        result.get("failed", 0),
                        message,
                        json.dumps(issues, ensure_ascii=False),
                        run_id,
                    ),
                )
                conn.execute(
                    "DELETE FROM runs WHERE id NOT IN "
                    "(SELECT id FROM runs ORDER BY id DESC LIMIT 500)"
                )
            logger.info(
                "同步任务 #%s：%s（%s）",
                run_id,
                message,
                "全量同步" if full else "增量同步",
            )
            title = (
                "媒体同步完成"
                if status == "success"
                else "媒体同步部分失败"
                if status == "partial"
                else "媒体同步失败"
            )
            incremental_changed = any(
                int(result.get(key) or 0) > 0
                for key in ("created", "updated", "deleted")
            )
            if full or status != "success" or incremental_changed:
                self.notify_event(
                    title,
                    f"{'全量' if full else '增量'}同步：{message}",
                )
            self.add_log(
                f"{title}：{message}",
                "error"
                if status != "success"
                else ("info" if not result.get("events") else "success"),
                "sync",
            )
            if issues:
                preview = "；".join(str(item) for item in issues[:5])
                self.add_log(
                    f"同步提示（{len(result.get('issues') or [])} 条）：{preview}",
                    "warning",
                    "sync",
                )
            if final_status in {"success", "partial"}:
                self._notify_emby_after_strm()
                self._maybe_start_scraper_after_sync()
        except Exception as exc:  # noqa: BLE001 - a failed run must be recorded
            final_status = "failed"
            if isinstance(exc, ServiceError):
                detail = exc.message
            else:
                logger.exception("同步任务 #%s 执行异常", run_id)
                detail = str(exc).strip() or exc.__class__.__name__
            message = f"同步失败：{detail}"[:500]
            try:
                with self.db() as conn:
                    conn.execute(
                        "UPDATE runs SET status = 'failed', finished_at = ?, message = ?, "
                        "errors_json = ? WHERE id = ?",
                        (
                            utc_now(),
                            message,
                            json.dumps([message], ensure_ascii=False),
                            run_id,
                        ),
                    )
                    self._store_sync_outcome(conn, mode, "failed", message)
            except sqlite3.Error:
                logger.exception("同步任务 #%s 的失败状态未能写入", run_id)
            self.notify_event("媒体同步失败", message)
            self.add_log(f"媒体同步失败：{message}", "error", "sync")
        finally:
            if mode == "incremental" and not self.stop_event.is_set():
                self._organize_after_incremental_sync()
            try:
                if final_status == "success":
                    self.add_log(f"{sync_label}已完成", "success", "sync")
                elif final_status == "partial":
                    self.add_log(f"{sync_label}已结束：部分失败", "warning", "sync")
                else:
                    self.add_log(f"{sync_label}已结束：失败", "error", "sync")
            except Exception:  # noqa: BLE001
                logger.exception("写入同步结束日志失败")
            with self._state_lock:
                self.active_library_id = None
                self.active_run_id = None
            self.run_lock.release()

    def _organize_after_incremental_sync(self) -> None:
        if self.stop_event.is_set():
            logger.info("应用正在停止，跳过增量同步后的媒体整理")
            return
        try:
            with self.db() as conn:
                organizer_config = self._load_organizer_config_files(
                    _meta(conn).get("organizer_config", "")
                )
            dirs = organizer_config.get("directories") or {}
            source_dirs = [
                str(item).strip()
                for item in dirs.get("source_dirs") or []
                if str(item).strip()
            ]
            if not source_dirs:
                logger.info("增量同步后未配置等待整理目录，跳过媒体整理")
                return
            if not self.p115_cookies():
                self.add_log(
                    "增量同步后跳过媒体整理：115 账号未登录",
                    "warning",
                    "organizer",
                )
                return
            self.run_organizer(
                dry_run=False,
                context_label="增量同步后的媒体整理",
            )
        except ServiceError as exc:
            if self.stop_event.is_set():
                logger.info("应用正在停止，忽略增量同步后的媒体整理异常")
                return
            self.add_log(
                f"增量同步后的媒体整理失败：{exc}",
                "error",
                "organizer",
            )
        except Exception as exc:  # noqa: BLE001
            if self.stop_event.is_set():
                logger.info("应用正在停止，忽略增量同步后的媒体整理异常")
                return
            logger.exception("增量同步后的媒体整理异常")
            self.add_log(
                f"增量同步后的媒体整理异常：{exc}",
                "error",
                "organizer",
            )

    # ------------------------------------------------------------------ runs
    def start_run(self, library_id: int, dry_run: bool, trigger: str = "manual") -> int:
        if not self.run_lock.acquire(blocking=False):
            raise ServiceError("已有生成任务在运行，请等待当前任务完成", 409, "run_busy")
        run_id: int | None = None
        try:
            with self.db() as conn:
                library = conn.execute(
                    "SELECT id, name, enabled, interval_minutes FROM libraries WHERE id = ?",
                    (library_id,),
                ).fetchone()
                if not library:
                    raise ServiceError("媒体库不存在", 404, "not_found")
                if trigger == "schedule" and (
                    not library["enabled"] or not library["interval_minutes"]
                ):
                    raise ServiceError("该媒体库未启用定时生成")
                now = utc_now()
                cursor = conn.execute(
                    "INSERT INTO runs (library_id, library_name, mode, status, \"trigger\", started_at) "
                    "VALUES (?, ?, ?, 'running', ?, ?)",
                    (
                        library_id,
                        library["name"],
                        "dry_run" if dry_run else "generate",
                        trigger,
                        now,
                    ),
                )
                run_id = int(cursor.lastrowid)
                if not dry_run:
                    conn.execute(
                        "UPDATE libraries SET last_run_at = ?, last_status = 'running', "
                        "last_message = '' WHERE id = ?",
                        (now, library_id),
                    )
            with self._state_lock:
                self.active_library_id = library_id
                self.active_run_id = run_id
            worker = threading.Thread(
                target=self._run_worker,
                args=(run_id, library_id, dry_run),
                name=f"strmbank-run-{run_id}",
                daemon=True,
            )
            worker.start()
            self.add_log(
                f"开始生成任务 #{run_id}：{library['name']}（{'试运行' if dry_run else '正式生成'}）",
                "info",
                "generate",
            )
            return run_id
        except Exception:
            with self._state_lock:
                self.active_library_id = None
                self.active_run_id = None
            if run_id is not None:
                try:
                    with self.db() as conn:
                        conn.execute(
                            "UPDATE runs SET status = 'failed', finished_at = ?, "
                            "message = '任务未能启动' WHERE id = ?",
                            (utc_now(), run_id),
                        )
                        if not dry_run:
                            conn.execute(
                                "UPDATE libraries SET last_status = 'failed', "
                                "last_message = '任务未能启动' WHERE id = ?",
                                (library_id,),
                            )
                except sqlite3.Error:
                    pass
            self.run_lock.release()
            raise

    def _run_worker(self, run_id: int, library_id: int, dry_run: bool) -> None:
        try:
            with self.db() as conn:
                lib_row = conn.execute(
                    "SELECT * FROM libraries WHERE id = ?", (library_id,)
                ).fetchone()
                if not lib_row:
                    raise ServiceError("媒体库不存在", 404, "not_found")
                library = dict(lib_row)
                previous = [
                    row["rel_path"]
                    for row in conn.execute(
                        "SELECT rel_path FROM artifacts WHERE library_id = ? AND output_dir = ?",
                        (library_id, library["output_dir"]),
                    ).fetchall()
                ]
                meta = _meta(conn)
                gateway_public_url = meta.get("gateway_public_url", "")
                strm_format = meta.get("strm_format") or DEFAULT_STRM_FORMAT
                strm_keep_ext = (
                    str(meta.get("strm_keep_ext") or DEFAULT_STRM_KEEP_EXT).lower()
                    != "false"
                )
                strm_exist = meta.get("strm_exist") or DEFAULT_STRM_EXIST
                p115_cookies = (
                    self.p115_cookies()
                    if library["source_type"] == "p115"
                    else ""
                )

            if p115_cookies:
                library["source_password"] = p115_cookies

            entries = list_source_entries(library)
            discovered = [entry["path"] for entry in entries]
            pickcodes = {
                entry["path"]: entry["pickcode"]
                for entry in entries
                if entry.get("pickcode")
            }
            result = generate_library(
                self.config,
                library,
                discovered,
                gateway_public_url,
                previous,
                dry_run=dry_run,
                pickcodes=pickcodes,
                strm_format=strm_format,
                strm_keep_ext=strm_keep_ext,
                strm_exist=strm_exist,
            )
            status = "success"
            if result["failed"] > 0:
                touched = (
                    result["created"]
                    + result["updated"]
                    + result["skipped"]
                    + result["deleted"]
                )
                status = "partial" if touched > 0 else "failed"
            message = summarize_result(result)
            issues = result["issues"][:60]
            now = utc_now()

            with self.db() as conn:
                conn.execute(
                    "UPDATE runs SET status = ?, finished_at = ?, total = ?, created = ?, "
                    "updated = ?, skipped = ?, conflicts = ?, deleted = ?, failed = ?, "
                    "message = ?, errors_json = ? WHERE id = ?",
                    (
                        status,
                        now,
                        result["total"],
                        result["created"],
                        result["updated"],
                        result["skipped"],
                        result["conflicts"],
                        result["deleted"],
                        result["failed"],
                        message,
                        json.dumps(issues, ensure_ascii=False),
                        run_id,
                    ),
                )
                if not dry_run:
                    conn.execute(
                        "UPDATE libraries SET last_status = ?, last_message = ? WHERE id = ?",
                        (status, message, library_id),
                    )
                    for artifact in result["artifacts"]:
                        conn.execute(
                            "INSERT INTO artifacts (library_id, output_dir, rel_path, source_rel, "
                            "url, pickcode, generated_at) VALUES (?, ?, ?, ?, ?, ?, ?) "
                            "ON CONFLICT(library_id, rel_path) DO UPDATE SET "
                            "output_dir = excluded.output_dir, source_rel = excluded.source_rel, "
                            "url = excluded.url, pickcode = excluded.pickcode, "
                            "generated_at = excluded.generated_at",
                            (
                                library_id,
                                result["output_dir"],
                                artifact["rel_path"],
                                artifact["source_rel"],
                                artifact["url"],
                                artifact.get("pickcode", ""),
                                now,
                            ),
                        )
                    for rel_path in result["removed_artifacts"]:
                        conn.execute(
                            "DELETE FROM artifacts WHERE library_id = ? AND output_dir = ? "
                            "AND rel_path = ?",
                            (library_id, result["output_dir"], rel_path),
                        )
                conn.execute(
                    "DELETE FROM runs WHERE id NOT IN "
                    "(SELECT id FROM runs ORDER BY id DESC LIMIT 500)"
                )
            logger.info(
                "任务 #%s %s：%s（%s）",
                run_id,
                library["name"],
                message,
                "试运行" if dry_run else "正式生成",
            )
            title = (
                "生成任务完成"
                if status == "success"
                else "生成任务部分失败"
                if status == "partial"
                else "生成任务失败"
            )
            self.notify_event(
                f"{title}：{library['name']}",
                message,
            )
            self.add_log(
                f"{title}：{library['name']}，{message}",
                "error" if status != "success" else "success",
                "generate",
            )
        except Exception as exc:  # noqa: BLE001 - a failed run must be recorded
            if isinstance(exc, ServiceError):
                detail = exc.message
            else:
                logger.exception("任务 #%s 执行异常", run_id)
                detail = str(exc).strip() or exc.__class__.__name__
            message = f"任务失败：{detail}"[:500]
            try:
                with self.db() as conn:
                    conn.execute(
                        "UPDATE runs SET status = 'failed', finished_at = ?, message = ?, "
                        "errors_json = ? WHERE id = ?",
                        (utc_now(), message, json.dumps([message], ensure_ascii=False), run_id),
                    )
                    if not dry_run:
                        conn.execute(
                            "UPDATE libraries SET last_status = 'failed', last_message = ? "
                            "WHERE id = ?",
                            (message, library_id),
                        )
            except sqlite3.Error:
                logger.exception("任务 #%s 的失败状态未能写入", run_id)
            self.notify_event("生成任务失败", message)
            self.add_log(f"生成任务失败：{message}", "error", "generate")
        finally:
            with self._state_lock:
                self.active_library_id = None
                self.active_run_id = None
            self.run_lock.release()

    @staticmethod
    def _public_run(row: sqlite3.Row | dict) -> dict:
        data = dict(row)
        try:
            errors = json.loads(data.pop("errors_json", "[]") or "[]")
        except json.JSONDecodeError:
            errors = []
        data["errors"] = errors if isinstance(errors, list) else []
        data["dry_run"] = data.get("mode") == "dry_run"
        return data

    def list_runs(self, limit: int = 50) -> list[dict]:
        limit = max(1, min(int(limit), 200))
        with self.db() as conn:
            rows = conn.execute(
                "SELECT * FROM runs ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._public_run(row) for row in rows]

    def get_run(self, run_id: int) -> dict | None:
        with self.db() as conn:
            row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        return self._public_run(row) if row else None

    def dashboard(self) -> dict:
        active_id, active_run_id = self._active_ids()
        with self.db() as conn:
            stats = {
                "libraries": conn.execute("SELECT COUNT(*) FROM libraries").fetchone()[0],
                "enabled_libraries": conn.execute(
                    "SELECT COUNT(*) FROM libraries WHERE enabled = 1"
                ).fetchone()[0],
                "artifacts": conn.execute("SELECT COUNT(*) FROM artifacts").fetchone()[0],
                "runs": conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0],
                "running": conn.execute(
                    "SELECT COUNT(*) FROM runs WHERE status = 'running'"
                ).fetchone()[0],
            }
            library_rows = conn.execute(
                "SELECT l.*, (SELECT COUNT(*) FROM artifacts a WHERE a.library_id = l.id) "
                "AS artifact_count FROM libraries l ORDER BY l.id DESC LIMIT 5"
            ).fetchall()
            run_rows = conn.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 6").fetchall()
        return {
            "stats": stats,
            "libraries": [self._public_library(row, active_id) for row in library_rows],
            "runs": [self._public_run(row) for row in run_rows],
            "active_run_id": active_run_id,
        }

    # ------------------------------------------------------------------ scheduler
    def start_scheduler(self) -> None:
        if self._scheduler_thread and self._scheduler_thread.is_alive():
            return
        self._scheduler_thread = threading.Thread(
            target=self._scheduler_loop, name="strmbank-scheduler", daemon=True
        )
        self._scheduler_thread.start()
        if not (
            self._notification_thread and self._notification_thread.is_alive()
        ):
            self._notification_thread = threading.Thread(
                target=self._notification_poll_loop,
                name="strmbank-telegram-poll",
                daemon=True,
            )
            self._notification_thread.start()

    def _notification_poll_loop(self) -> None:
        offset = 0
        last_error_at = 0.0
        while not self.stop_event.wait(2):
            try:
                with self.db() as conn:
                    meta = _meta(conn)
                config = notifications.load_notification_config(
                    meta.get("notifications", "")
                )
                telegram = config["telegram"]
                if not (
                    telegram.get("enabled")
                    and telegram.get("token")
                    and telegram.get("chat_id")
                ):
                    continue
                proxy = str(meta.get("project_proxy", ""))
                updates = notifications.telegram_get_updates(
                    str(telegram["token"]), offset, proxy=proxy
                )
                for update in updates:
                    if not isinstance(update, dict):
                        continue
                    try:
                        offset = max(offset, int(update.get("update_id", 0)) + 1)
                    except (TypeError, ValueError):
                        pass
                    message = update.get("message") or update.get("edited_message") or {}
                    if not isinstance(message, dict):
                        continue
                    text = str(message.get("text") or "").strip()
                    chat_id = str(
                        (message.get("chat") or {}).get("id") or ""
                    )
                    if not text or chat_id != str(telegram.get("chat_id") or ""):
                        continue
                    reply = self.notification_command_reply(text)
                    if reply:
                        notifications.send_telegram(
                            telegram,
                            reply,
                            proxy=proxy,
                            chat_id=chat_id,
                        )
                last_error_at = 0.0
            except Exception as exc:  # noqa: BLE001
                now = time.time()
                if now - last_error_at > 60:
                    logger.warning("Telegram 互动轮询失败：%s", exc)
                    last_error_at = now

    def _check_scheduled_incremental(
        self, local_now: datetime | None = None
    ) -> bool:
        if self.run_lock.locked():
            return False
        local_now = local_now or datetime.now().astimezone()
        with self.db() as conn:
            config_row = conn.execute(
                "SELECT cron_expression FROM media_sync_config WHERE id = 1"
            ).fetchone()
            state_row = conn.execute(
                "SELECT full_ok_at, cron_last_run_at "
                "FROM media_sync_state WHERE id = 1"
            ).fetchone()
        expression = (
            str(config_row["cron_expression"] or "").strip() if config_row else ""
        )
        if not expression or not state_row or not state_row["full_ok_at"]:
            return False
        try:
            matched = cron_matches(expression, local_now)
        except CronError:
            logger.warning("媒体同步 Cron 表达式无效：%s", expression)
            return False
        if not matched:
            return False
        minute_start = local_now.replace(second=0, microsecond=0).astimezone(timezone.utc)
        last = parse_utc(state_row["cron_last_run_at"])
        if last is not None and last >= minute_start:
            return False
        now = utc_now()
        with self.db() as conn:
            conn.execute(
                "UPDATE media_sync_state SET cron_last_run_at = ?, updated_at = ? "
                "WHERE id = 1",
                (now, now),
            )
        try:
            self.start_sync("incremental", trigger="schedule")
        except ServiceError as exc:
            logger.warning("定时增量同步未启动：%s", exc.message)
            return False
        return True

    def _scheduler_loop(self) -> None:
        while not self.stop_event.wait(4):
            try:
                now = datetime.now(timezone.utc)
                with self.db() as conn:
                    libraries = conn.execute(
                        "SELECT id, last_run_at, interval_minutes FROM libraries "
                        "WHERE enabled = 1 AND interval_minutes > 0 AND last_status != 'running' "
                        "ORDER BY id"
                    ).fetchall()
                for library in libraries:
                    if self.stop_event.is_set():
                        break
                    last = parse_utc(library["last_run_at"])
                    due = last is None or (
                        now - last
                    ).total_seconds() >= library["interval_minutes"] * 60
                    if not due or self.run_lock.locked():
                        continue
                    try:
                        self.start_run(int(library["id"]), False, "schedule")
                    except ServiceError as exc:
                        logger.warning("定时任务未启动：%s", exc.message)
                    break
                if not self.run_lock.locked():
                    try:
                        self._check_scheduled_incremental()
                    except Exception:  # noqa: BLE001 - keep the scheduler alive
                        logger.exception("定时增量同步检查异常")
                try:
                    self._check_scheduled_p115_checkin()
                except Exception:  # noqa: BLE001 - keep the scheduler alive
                    logger.exception("定时 115 签到检查异常")
                try:
                    self._scheduled_checkins_tick()
                except Exception:  # noqa: BLE001 - keep the scheduler alive
                    logger.exception("定时 RE0 / 颠影签到检查异常")
                try:
                    self._subscription_check_tick()
                except Exception:  # noqa: BLE001 - keep the scheduler alive
                    logger.exception("订阅自动检查异常")
                try:
                    self._source_health_tick()
                except Exception:  # noqa: BLE001 - keep the scheduler alive
                    logger.exception("订阅源定时自检异常")
            except Exception:  # noqa: BLE001 - keep the scheduler alive
                logger.exception("定时调度检查异常")
