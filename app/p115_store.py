from __future__ import annotations

import json
import logging
import os
import tempfile
from pathlib import Path

logger = logging.getLogger("strmbank.p115")

ACCOUNT_FILENAME = "p115_account.json"


def account_path(config_dir: str | Path) -> Path:
    return Path(config_dir) / ACCOUNT_FILENAME


def load_account(config_dir: str | Path) -> dict | None:
    path = account_path(config_dir)
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        return None
    except (OSError, json.JSONDecodeError):
        logger.warning("读取 115 账号凭据文件失败：%s", path)
        return None
    if not isinstance(data, dict):
        return None
    cookies = str(data.get("cookies") or "").strip()
    if not cookies:
        return None
    data["cookies"] = cookies
    return data


def save_account(config_dir: str | Path, data: dict) -> None:
    path = account_path(config_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, indent=2)
    descriptor, temp_name = tempfile.mkstemp(
        prefix=".p115_account.", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.chmod(temp_name, 0o600)
        except OSError:
            pass
        os.replace(temp_name, path)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def delete_account(config_dir: str | Path) -> None:
    try:
        account_path(config_dir).unlink()
    except FileNotFoundError:
        return
