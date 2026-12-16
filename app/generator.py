from __future__ import annotations

import fnmatch
import os
import posixpath
import re
import tempfile
from pathlib import Path, PurePosixPath
from urllib.parse import quote, urlsplit

from .config import Config

DEFAULT_EXTENSIONS = (
    ".mp4,.mkv,.avi,.mov,.m4v,.ts,.m2ts,.wmv,.flv,.webm,"
    ".rmvb,.rm,.mpg,.mpeg,.3gp,.vob,.iso"
)
DEFAULT_IMAGE_EXTENSIONS = ".jpg,.jpeg,.png,.webp,.gif"
DEFAULT_DATA_EXTENSIONS = ".nfo,.srt,.ass,.ssa,.sub,.idx,.vtt"


class GenerationError(Exception):
    """Raised when a run stops before it can inspect any media files."""


def _normalize_extension_tokens(raw: object, label: str, allow_empty: bool) -> str:
    if not isinstance(raw, str):
        raise GenerationError(f"{label}格式有误")
    tokens = [token for token in re.split(r"[\s,;，；]+", raw.strip()) if token]
    if not tokens:
        if allow_empty:
            return ""
        raise GenerationError(f"请至少填写一个{label}")
    result: list[str] = []
    seen: set[str] = set()
    for token in tokens:
        value = token.lower()
        if not value.startswith("."):
            value = "." + value
        if not re.fullmatch(r"\.[a-z0-9]{1,12}", value):
            raise GenerationError(f"{label}格式有误：{token}")
        if value not in seen:
            seen.add(value)
            result.append(value)
    if len(result) > 60:
        raise GenerationError(f"{label}数量请控制在 60 个以内")
    return ",".join(result)


def normalize_extensions(raw: object) -> str:
    return _normalize_extension_tokens(raw, "视频文件后缀", allow_empty=False)


def normalize_optional_extensions(raw: object, label: str) -> str:
    if raw is None:
        return ""
    return _normalize_extension_tokens(raw, label, allow_empty=True)


def parse_extensions(normalized: str) -> set[str]:
    return {item.strip().lower() for item in normalized.split(",") if item.strip()}


def normalize_http_url(raw: object, label: str) -> str:
    value = str(raw or "").strip()
    if not value:
        raise GenerationError(f"请填写{label}")
    if any(ch.isspace() for ch in value):
        raise GenerationError(f"{label}中请勿包含空白字符")
    try:
        parts = urlsplit(value)
        parts.port
    except ValueError as exc:
        raise GenerationError(f"{label}格式有误") from exc
    if parts.scheme not in {"http", "https"} or not parts.netloc or not parts.hostname:
        raise GenerationError(f"{label}需以 http:// 或 https:// 开头")
    if parts.query or parts.fragment:
        raise GenerationError(f"{label}请去掉 ? 查询参数与 # 片段")
    if parts.username is not None or parts.password is not None:
        raise GenerationError(f"{label}请勿内嵌账号密码")
    return value.rstrip("/")


def normalize_query(raw: object) -> str:
    value = str(raw or "").strip()
    if not value:
        return ""
    if value.startswith("?"):
        value = value[1:]
    if "#" in value:
        raise GenerationError("查询参数中请勿包含 # 片段")
    if any(ch.isspace() for ch in value):
        raise GenerationError("查询参数中请勿包含空白字符")
    return "?" + value


def normalize_patterns(raw: object) -> list[str]:
    if raw is None:
        return []
    if not isinstance(raw, str):
        raise GenerationError("排除规则格式有误")
    patterns: list[str] = []
    for line in raw.splitlines():
        pattern = line.strip()
        if not pattern:
            continue
        if len(pattern) > 240:
            raise GenerationError("单条排除规则请控制在 240 个字符以内")
        patterns.append(pattern)
    if len(patterns) > 100:
        raise GenerationError("排除规则请控制在 100 条以内")
    return patterns


def resolve_under(root: Path, raw: object, label: str) -> Path:
    value = str(raw or "").strip()
    if not value:
        raise GenerationError(f"请填写{label}")
    root_path = Path(root).resolve()
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = root_path / candidate
    try:
        resolved = candidate.resolve(strict=False)
    except OSError as exc:
        raise GenerationError(f"{label}路径有误") from exc
    try:
        resolved.relative_to(root_path)
    except ValueError as exc:
        raise GenerationError(f"{label}需位于 {root_path} 目录内") from exc
    return resolved


def _is_excluded(rel_path: str, patterns: list[str]) -> bool:
    if not patterns:
        return False
    basename = posixpath.basename(rel_path)
    for pattern in patterns:
        if fnmatch.fnmatch(rel_path, pattern) or fnmatch.fnmatch(basename, pattern):
            return True
    return False


def safe_target(output_root: Path, rel_path: str) -> Path:
    pure = PurePosixPath(rel_path)
    if pure.is_absolute() or not pure.parts:
        raise GenerationError("输出路径有误")
    if any(part in {"", ".", ".."} for part in pure.parts):
        raise GenerationError("输出路径包含不安全的片段")
    target = output_root.joinpath(*pure.parts)
    parent_real = target.parent.resolve(strict=False)
    try:
        parent_real.relative_to(output_root)
    except ValueError as exc:
        raise GenerationError("输出路径越过了媒体目录") from exc
    return parent_real / target.name


def _atomic_write(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        mode="wb", dir=str(target.parent), prefix=f".{target.name}.", suffix=".tmp", delete=False
    )
    temp_path = Path(handle.name)
    try:
        with handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, target)
    except Exception:
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _short_error(exc: Exception) -> str:
    message = str(exc).strip() or exc.__class__.__name__
    return message.replace("\n", " ")[:240]


def build_strm_url(
    mode: str,
    base_url: str,
    query_string: str,
    gateway_public_url: str,
    library_id: int,
    rel_path: str,
) -> str:
    encoded = quote(rel_path, safe="/")
    if mode == "gateway":
        gateway = normalize_http_url(gateway_public_url, "播放网关地址")
        return f"{gateway}/p/{int(library_id)}/{encoded}"
    base = normalize_http_url(base_url, "媒体源地址")
    query = normalize_query(query_string)
    return f"{base}/{encoded}{query}"


def build_p115_direct_url(
    domain: str,
    pickcode: str,
    rel_path: str,
    strm_format: str = "pick_code_name",
    keep_ext: bool = True,
) -> str:
    if strm_format not in {"pick_code", "pick_code_name"}:
        raise GenerationError("STRM 直连格式有误")
    code = str(pickcode or "").strip()
    if not code:
        raise GenerationError("缺少 115 提取码")
    base = normalize_http_url(domain, "STRM 直连域名")
    suffix = PurePosixPath(rel_path).suffix if keep_ext else ""
    url = f"{base}/d/{quote(code, safe='')}{quote(suffix, safe='.')}"
    if strm_format == "pick_code_name":
        name = PurePosixPath(rel_path).name
        url += "?/" + quote(name, safe="")
    return url


def summarize_result(result: dict) -> str:
    if result["total"] == 0:
        return "未找到匹配的媒体文件，现有 STRM 保持不变"
    prefix = "试运行：" if result["dry_run"] else ""
    text = (
        f"{prefix}新增 {result['created']}，更新 {result['updated']}，"
        f"跳过 {result['skipped']}，删除 {result['deleted']}，失败 {result['failed']}"
    )
    if result["conflicts"]:
        text += f"，重名跳过 {result['conflicts']}"
    return text


def generate_library(
    config: Config,
    library: dict,
    discovered_files: list[str],
    gateway_public_url: str,
    previous_artifacts: list[str],
    dry_run: bool = False,
    pickcodes: dict[str, str] | None = None,
    strm_format: str = "legacy",
    strm_keep_ext: bool = True,
    strm_exist: str = "overwrite",
) -> dict:
    output_dir = resolve_under(config.media_root, library["output_dir"], "STRM 输出目录")
    if output_dir.exists() and not output_dir.is_dir():
        raise GenerationError(f"输出目录不是文件夹：{output_dir}")

    extensions = parse_extensions(normalize_extensions(library.get("extensions", "")))
    patterns = normalize_patterns(library.get("exclude_patterns", ""))
    mode = library.get("url_mode", "direct")
    if mode not in {"direct", "gateway"}:
        raise GenerationError("链接模式有误")
    if strm_format not in {"legacy", "pick_code", "pick_code_name"}:
        raise GenerationError("STRM 直连格式有误")
    if strm_exist not in {"overwrite", "skip"}:
        raise GenerationError("本地已存在时选项有误")
    overwrite = bool(library.get("overwrite", True)) and strm_exist != "skip"
    delete_orphans = bool(library.get("delete_orphans", False))
    library_id = int(library["id"])
    source_type = str(library.get("source_type") or "")

    base_url = ""
    query_string = ""
    gateway = ""
    if mode == "gateway":
        gateway = normalize_http_url(gateway_public_url, "播放网关地址")
    else:
        base_url = normalize_http_url(library.get("base_url", ""), "媒体源地址")
        query_string = normalize_query(library.get("query_string", ""))

    def make_url(rel_path: str) -> str:
        encoded = quote(rel_path, safe="/")
        if mode == "gateway":
            pickcode = pickcode_map.get(rel_path, "")
            if (
                source_type == "p115"
                and pickcode
                and strm_format in {"pick_code", "pick_code_name"}
            ):
                return build_p115_direct_url(
                    gateway, pickcode, rel_path, strm_format, strm_keep_ext
                )
            return f"{gateway}/p/{library_id}/{encoded}"
        return f"{base_url}/{encoded}{query_string}"

    discovered: list[str] = []
    for raw_path in discovered_files:
        if not isinstance(raw_path, str) or not raw_path or "\\" in raw_path:
            continue
        pure = PurePosixPath(raw_path)
        if pure.is_absolute() or not pure.parts:
            continue
        if any(part in {"", ".", ".."} or part.startswith(".") for part in pure.parts):
            continue
        if pure.suffix.lower() not in extensions:
            continue
        rel_path = pure.as_posix()
        if _is_excluded(rel_path, patterns):
            continue
        discovered.append(rel_path)
    discovered = sorted(set(discovered))

    issues: list[str] = []
    planned: dict[str, str] = {}
    conflicts = 0
    for rel_path in discovered:
        output_rel = PurePosixPath(rel_path).with_suffix(".strm").as_posix()
        if output_rel in planned:
            conflicts += 1
            if len(issues) < 60:
                issues.append(
                    f"输出重名，已跳过：{rel_path}（{planned[output_rel]} 已占用 {output_rel}）"
                )
            continue
        planned[output_rel] = rel_path

    result: dict = {
        "total": len(discovered),
        "created": 0,
        "updated": 0,
        "skipped": 0,
        "conflicts": conflicts,
        "deleted": 0,
        "failed": 0,
        "issues": issues,
        "artifacts": [],
        "removed_artifacts": [],
        "dry_run": dry_run,
        "output_dir": str(output_dir),
    }
    previous = set(previous_artifacts)
    pickcode_map = pickcodes or {}

    if dry_run:
        for output_rel, source_rel in planned.items():
            try:
                target = safe_target(output_dir, output_rel)
                expected = (make_url(source_rel) + "\n").encode("utf-8")
                if target.exists() and not target.is_symlink() and target.is_file():
                    same = target.read_bytes() == expected
                    if overwrite and not same:
                        result["updated"] += 1
                    else:
                        result["skipped"] += 1
                elif target.is_symlink() or target.exists():
                    raise OSError("目标位置被非普通文件占用")
                else:
                    result["created"] += 1
            except Exception as exc:  # noqa: BLE001 - reported per file
                result["failed"] += 1
                if len(issues) < 60:
                    issues.append(f"{output_rel}：{_short_error(exc)}")
        if delete_orphans and result["total"] > 0:
            planned_set = set(planned)
            for old_rel in sorted(previous - planned_set):
                try:
                    target = safe_target(output_dir, old_rel)
                    if target.is_symlink() or (target.exists() and not target.is_file()):
                        raise OSError("目标位置被非普通文件占用")
                    if target.exists():
                        result["deleted"] += 1
                except Exception as exc:  # noqa: BLE001
                    result["failed"] += 1
                    if len(issues) < 60:
                        issues.append(f"清理 {old_rel}：{_short_error(exc)}")
        return result

    output_dir.mkdir(parents=True, exist_ok=True)
    output_dir = output_dir.resolve()
    produced: list[dict] = []

    for output_rel, source_rel in planned.items():
        try:
            target = safe_target(output_dir, output_rel)
            url = make_url(source_rel)
            pickcode = pickcode_map.get(source_rel, "")
            expected = (url + "\n").encode("utf-8")
            was_known = output_rel in previous
            target.parent.mkdir(parents=True, exist_ok=True)

            if target.is_symlink():
                raise OSError("目标位置是符号链接，已跳过")
            if target.exists():
                if not target.is_file():
                    raise OSError("目标位置被非普通文件占用")
                existing = target.read_bytes()
                if existing == expected:
                    result["skipped"] += 1
                    if overwrite or was_known:
                        produced.append(
                            {
                                "rel_path": output_rel,
                                "source_rel": source_rel,
                                "url": url,
                                "pickcode": pickcode,
                            }
                        )
                elif overwrite:
                    _atomic_write(target, expected)
                    result["updated"] += 1
                    produced.append(
                        {
                            "rel_path": output_rel,
                            "source_rel": source_rel,
                            "url": url,
                            "pickcode": pickcode,
                        }
                    )
                else:
                    result["skipped"] += 1
                    if was_known:
                        produced.append(
                            {
                                "rel_path": output_rel,
                                "source_rel": source_rel,
                                "url": url,
                                "pickcode": pickcode,
                            }
                        )
            else:
                _atomic_write(target, expected)
                result["created"] += 1
                produced.append(
                    {
                        "rel_path": output_rel,
                        "source_rel": source_rel,
                        "url": url,
                        "pickcode": pickcode,
                    }
                )
        except Exception as exc:  # noqa: BLE001 - reported per file
            result["failed"] += 1
            if len(issues) < 60:
                issues.append(f"{output_rel}：{_short_error(exc)}")

    if delete_orphans and result["total"] > 0:
        planned_set = set(planned)
        for old_rel in sorted(previous - planned_set):
            try:
                target = safe_target(output_dir, old_rel)
                if target.is_symlink() or (target.exists() and not target.is_file()):
                    raise OSError("目标位置被非普通文件占用")
                if target.exists():
                    target.unlink()
                    result["deleted"] += 1
                result["removed_artifacts"].append(old_rel)
            except Exception as exc:  # noqa: BLE001
                result["failed"] += 1
                if len(issues) < 60:
                    issues.append(f"清理 {old_rel}：{_short_error(exc)}")

    result["artifacts"] = produced
    return result
