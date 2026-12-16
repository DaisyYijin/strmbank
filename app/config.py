from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from . import __version__


@dataclass(frozen=True)
class Config:
    project_root: Path
    static_dir: Path
    config_dir: Path
    media_root: Path
    source_root: Path
    logo_dir: Path
    backup_dir: Path
    host: str
    web_port: int
    gateway_port: int
    admin_username: str
    admin_password: str
    gateway_public_url: str
    cookie_secure: bool
    version: str = __version__

    @property
    def db_path(self) -> Path:
        return self.config_dir / "strmbank.db"


def _read_port(env: dict[str, str], name: str, fallback: int) -> int:
    raw = (env.get(name) or "").strip()
    if not raw:
        return fallback
    try:
        port = int(raw)
    except ValueError as exc:
        raise RuntimeError(f"{name} 需为 1–65535 的端口号") from exc
    if not 1 <= port <= 65535:
        raise RuntimeError(f"{name} 需为 1–65535 的端口号")
    return port


def load_config(env: dict[str, str] | None = None) -> Config:
    source = os.environ if env is None else env
    project_root = Path(__file__).resolve().parent.parent

    def directory(name: str, fallback: Path) -> Path:
        raw = (source.get(name) or "").strip()
        return Path(raw).expanduser().resolve() if raw else fallback.resolve()

    return Config(
        project_root=project_root,
        static_dir=project_root / "app" / "static",
        config_dir=directory("STRMBANK_CONFIG_DIR", project_root / "data" / "config"),
        media_root=directory("STRMBANK_MEDIA_ROOT", project_root / "data" / "media"),
        source_root=directory("STRMBANK_SOURCE_ROOT", project_root / "data" / "source"),
        logo_dir=directory("STRMBANK_LOGO_DIR", project_root / "data" / "logo"),
        backup_dir=directory("STRMBANK_BACKUP_DIR", project_root / "data" / "backups"),
        host=(source.get("STRMBANK_HOST") or "0.0.0.0").strip(),
        web_port=_read_port(source, "STRMBANK_WEB_PORT", 6060),
        gateway_port=_read_port(source, "STRMBANK_GATEWAY_PORT", 6086),
        admin_username=(source.get("STRMBANK_ADMIN_USERNAME") or "").strip(),
        admin_password=source.get("STRMBANK_ADMIN_PASSWORD") or "",
        gateway_public_url=(source.get("STRMBANK_GATEWAY_PUBLIC_URL") or "").strip(),
        cookie_secure=(source.get("STRMBANK_COOKIE_SECURE") or "").strip().lower()
        in {"1", "true", "yes", "on"},
    )
