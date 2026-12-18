from __future__ import annotations

import logging
import os
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from . import organizer

logger = logging.getLogger("strmbank.scraper")

DEFAULT_VIDEO_EXTENSIONS = {
    ".mp4",
    ".mkv",
    ".avi",
    ".mov",
    ".m4v",
    ".ts",
    ".m2ts",
    ".wmv",
    ".flv",
    ".webm",
    ".rmvb",
    ".rm",
    ".mpg",
    ".mpeg",
    ".iso",
    ".strm",
}
MAX_IMAGE_BYTES = 20 * 1024 * 1024


class ScraperError(Exception):
    """The project scraper could not run."""


def _text(value: object) -> str:
    return str(value or "").strip()


def _add_text(parent: ET.Element, tag: str, value: object) -> None:
    text = _text(value)
    if text:
        ET.SubElement(parent, tag).text = text


def _add_uniqueid(parent: ET.Element, kind: str, value: object) -> None:
    text = _text(value)
    if text:
        child = ET.SubElement(parent, "uniqueid", {"type": kind, "default": "true"})
        child.text = text


def _add_genres(parent: ET.Element, genres: object) -> None:
    for item in genres or []:
        name = _text(item.get("name") if isinstance(item, dict) else item)
        if name:
            _add_text(parent, "genre", name)


def _add_actors(parent: ET.Element, credits: object) -> None:
    cast = (credits or {}).get("cast") if isinstance(credits, dict) else []
    for index, actor in enumerate((cast or [])[:15], start=1):
        if not isinstance(actor, dict):
            continue
        node = ET.SubElement(parent, "actor")
        _add_text(node, "name", actor.get("name"))
        _add_text(node, "role", actor.get("character"))
        _add_text(node, "order", actor.get("order", index))
        profile = _text(actor.get("profile_path"))
        if profile:
            _add_text(node, "thumb", profile)


def _add_rating(parent: ET.Element, rating: object) -> None:
    try:
        value = float(rating)
    except (TypeError, ValueError):
        return
    if value <= 0:
        return
    _add_text(parent, "rating", f"{value:.1f}")


def _write_xml(path: Path, root: ET.Element) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        ET.indent(root, space="  ")
    except AttributeError:
        pass
    data = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n' + ET.tostring(
        root, encoding="unicode"
    )
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(data + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _movie_nfo(detail: dict) -> ET.Element:
    root = ET.Element("movie")
    title = detail.get("title") or detail.get("original_title") or ""
    _add_text(root, "title", title)
    _add_text(root, "originaltitle", detail.get("original_title"))
    _add_text(root, "sorttitle", title)
    _add_text(root, "plot", detail.get("overview"))
    _add_text(root, "outline", detail.get("overview"))
    _add_text(root, "tagline", detail.get("tagline"))
    _add_text(root, "year", _text(detail.get("release_date"))[:4])
    _add_text(root, "premiered", detail.get("release_date"))
    _add_text(root, "runtime", detail.get("runtime"))
    _add_rating(root, detail.get("vote_average"))
    _add_genres(root, detail.get("genres"))
    for company in detail.get("production_companies") or []:
        if isinstance(company, dict):
            _add_text(root, "studio", company.get("name"))
    if not detail.get("_adult_meta"):
        _add_uniqueid(root, "tmdb", detail.get("id"))
    external = detail.get("external_ids") or {}
    _add_uniqueid(root, "imdb", external.get("imdb_id") if isinstance(external, dict) else "")
    _add_actors(root, detail.get("credits"))
    crew = (detail.get("credits") or {}).get("crew") or []
    for member in crew:
        if isinstance(member, dict) and member.get("job") in {"Director", "Writer"}:
            _add_text(root, member["job"].lower(), member.get("name"))
    poster = _text(detail.get("poster_path"))
    backdrop = _text(detail.get("backdrop_path"))
    if poster:
        _add_text(root, "thumb", "poster.jpg")
    if backdrop:
        fanart = ET.SubElement(root, "fanart")
        _add_text(fanart, "thumb", "fanart.jpg")
    return root


def _tvshow_nfo(detail: dict) -> ET.Element:
    root = ET.Element("tvshow")
    title = detail.get("name") or detail.get("original_name") or ""
    _add_text(root, "title", title)
    _add_text(root, "originaltitle", detail.get("original_name"))
    _add_text(root, "sorttitle", title)
    _add_text(root, "showtitle", title)
    _add_text(root, "plot", detail.get("overview"))
    _add_text(root, "outline", detail.get("overview"))
    _add_text(root, "tagline", detail.get("tagline"))
    _add_text(root, "year", _text(detail.get("first_air_date"))[:4])
    _add_text(root, "premiered", detail.get("first_air_date"))
    _add_text(root, "status", detail.get("status"))
    _add_rating(root, detail.get("vote_average"))
    _add_genres(root, detail.get("genres"))
    for network in detail.get("networks") or []:
        if isinstance(network, dict):
            _add_text(root, "studio", network.get("name"))
    _add_uniqueid(root, "tmdb", detail.get("id"))
    external = detail.get("external_ids") or {}
    _add_uniqueid(root, "imdb", external.get("imdb_id") if isinstance(external, dict) else "")
    _add_uniqueid(root, "tvdb", external.get("tvdb_id") if isinstance(external, dict) else "")
    seasons = detail.get("seasons") or []
    for season in seasons:
        if not isinstance(season, dict):
            continue
        node = ET.SubElement(root, "namedseason", {"number": _text(season.get("season_number"))})
        node.text = _text(season.get("name"))
    _add_actors(root, detail.get("credits"))
    if _text(detail.get("poster_path")):
        _add_text(root, "thumb", "poster.jpg")
    if _text(detail.get("backdrop_path")):
        fanart = ET.SubElement(root, "fanart")
        _add_text(fanart, "thumb", "fanart.jpg")
    return root


def _episode_nfo(parsed: dict, detail: dict) -> ET.Element:
    root = ET.Element("episodedetails")
    _add_text(root, "title", detail.get("name") or parsed.get("title"))
    _add_text(root, "showtitle", detail.get("name") or parsed.get("title"))
    _add_text(root, "season", parsed.get("season"))
    _add_text(root, "episode", parsed.get("episode"))
    _add_text(root, "plot", detail.get("overview"))
    _add_text(root, "aired", detail.get("first_air_date"))
    _add_rating(root, detail.get("vote_average"))
    _add_text(root, "episodefilename", parsed.get("original_name"))
    return root


def _tmdb_search(parsed: dict, settings: dict, proxy: str) -> dict | None:
    if parsed.get("media_type") == "adult":
        return None
    query = _text(parsed.get("title"))
    if not query or query == "未识别":
        return None
    media_type = "tv" if parsed.get("media_type") == "tv" else "movie"
    endpoint = "/search/tv" if media_type == "tv" else "/search/movie"
    language = settings.get("tmdb_language") or "zh-CN"
    years: list[object] = []
    if parsed.get("year"):
        years.append(parsed["year"])
    years.append(None)
    for year in years:
        params: dict = {
            "query": query,
            "language": language,
            "include_adult": "false",
        }
        if year:
            params["first_air_date_year" if media_type == "tv" else "year"] = year
        data = organizer._tmdb_request(endpoint, params, settings, proxy)
        results = data.get("results") or []
        if results:
            item = results[0]
            tmdb_id = item.get("id")
            if not tmdb_id:
                return None
            detail = organizer._tmdb_request(
                f"/{media_type}/{tmdb_id}",
                {
                    "language": language,
                    "append_to_response": "credits,external_ids",
                },
                settings,
                proxy,
            )
            return detail if isinstance(detail, dict) else None
    return None


def _image_url(settings: dict, path: object, size: str) -> str:
    value = _text(path)
    if not value:
        return ""
    base = str(settings.get("tmdb_image_url") or "https://image.tmdb.org").rstrip("/")
    return f"{base}/t/p/{size}{value}"


def _download_image(url: str, destination: Path, proxy: str = "") -> bool:
    if not url:
        return False
    handlers = (
        [urllib.request.ProxyHandler({"http": proxy, "https": proxy})]
        if proxy
        else [urllib.request.ProxyHandler({})]
    )
    opener = urllib.request.build_opener(*handlers)
    request = urllib.request.Request(
        url,
        headers={"Accept": "image/*", "User-Agent": "Strmbank"},
    )
    try:
        with opener.open(request, timeout=25) as response:
            length = response.headers.get("Content-Length")
            if length and int(length) > MAX_IMAGE_BYTES:
                raise ScraperError("图片超过 20 MB")
            chunks: list[bytes] = []
            total = 0
            while True:
                chunk = response.read(64 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_IMAGE_BYTES:
                    raise ScraperError("图片超过 20 MB")
                chunks.append(chunk)
    except ScraperError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ScraperError(f"下载图片失败：{exc}") from exc
    destination.parent.mkdir(parents=True, exist_ok=True)
    tmp = destination.with_name(destination.name + ".tmp")
    tmp.write_bytes(b"".join(chunks))
    os.replace(tmp, destination)
    return True


def _scan_videos(root: Path, extensions: set[str]) -> list[Path]:
    videos: list[Path] = []
    for current, dirs, files in os.walk(root):
        dirs[:] = sorted(
            name
            for name in dirs
            if not name.startswith(".") and name.lower() not in {"@eadir", "#recycle", "recycle.bin"}
        )
        for name in sorted(files):
            if name.startswith("."):
                continue
            suffix = Path(name).suffix.lower()
            if suffix in extensions:
                videos.append(Path(current) / name)
    return videos


def scrape_directory(
    media_dir: Path,
    settings: dict,
    proxy: str = "",
    *,
    overwrite: bool = True,
    download_images: bool = True,
    write_nfo: bool = True,
    limit: int = 200,
    progress: Callable[[dict], None] | None = None,
) -> dict:
    if not str(settings.get("tmdb_api_key") or "").strip():
        raise ScraperError("请先在设置 → TMDB 中配置 API Key")
    root = Path(media_dir).expanduser()
    try:
        root = root.resolve()
    except OSError as exc:
        raise ScraperError(f"媒体目录不可用：{exc}") from exc
    if not root.is_dir():
        raise ScraperError(f"媒体目录不存在：{root}")
    configured_extensions = str(settings.get("media_extensions") or "").strip()
    extensions = {
        token.strip().lower() if token.strip().startswith(".") else "." + token.strip().lower()
        for token in configured_extensions.split(",")
        if token.strip()
    }
    extensions = (extensions or DEFAULT_VIDEO_EXTENSIONS) | {".strm"}
    videos = _scan_videos(root, extensions)
    total_candidates = len(videos)
    if limit > 0:
        videos = videos[:limit]
    result = {
        "media_dir": str(root),
        "scanned": 0,
        "scraped": 0,
        "skipped": 0,
        "failed": 0,
        "videos_found": total_candidates,
        "limited": max(0, total_candidates - len(videos)),
        "overwrite": bool(overwrite),
        "download_images": bool(download_images),
        "write_nfo": bool(write_nfo),
        "limit": int(limit),
        "started_at": datetime.now(timezone.utc).isoformat(),
        "finished_at": None,
        "items": [],
        "issues": [],
        "progress": {},
    }
    detail_cache: dict[tuple, dict | None] = {}
    last_report = 0.0

    def emit(current: str = "", force: bool = False) -> None:
        nonlocal last_report
        now = time.monotonic()
        if not force and now - last_report < 1.0:
            return
        last_report = now
        progress_data = {
            "scanned": result["scanned"],
            "scraped": result["scraped"],
            "skipped": result["skipped"],
            "failed": result["failed"],
            "total": len(videos),
            "found": total_candidates,
            "current": current,
        }
        result["progress"] = progress_data
        if progress:
            try:
                progress(progress_data)
            except Exception:  # noqa: BLE001
                logger.debug("刮削进度回调异常", exc_info=True)

    emit(force=True)
    for index, video in enumerate(videos, start=1):
        result["scanned"] += 1
        rel = str(video.relative_to(root))
        emit(rel, force=True)
        try:
            parsed = organizer.parse_media_filename(video.name)
            media_type = parsed.get("media_type")
            if media_type not in {"movie", "tv", "adult"}:
                result["skipped"] += 1
                result["items"].append(
                    {"file": rel, "status": "skipped", "message": "跳过小姐姐或未识别媒体"}
                )
                continue
            if media_type == "adult":
                cache_key = ("adult", _text(parsed.get("code")))
                if cache_key not in detail_cache:
                    meta = {}
                    if settings.get("metatube_enabled") and _text(settings.get("metatube_server")):
                        try:
                            meta = organizer._metatube_lookup(parsed, settings, proxy)
                        except Exception as exc:  # noqa: BLE001
                            result["issues"].append(f"{rel}：MetaTube 请求失败：{exc}")
                    if meta:
                        code = _text(parsed.get("code"))
                        detail_cache[cache_key] = {
                            "_adult_meta": True,
                            "id": code,
                            "title": _text(meta.get("title")) or _text(parsed.get("title")) or code,
                            "original_title": "",
                            "overview": "",
                            "release_date": f"{meta.get('year')}-01-01" if meta.get("year") else "",
                            "genres": [{"name": item} for item in (meta.get("genres") or []) if _text(item)],
                            "credits": {"cast": [{"name": item} for item in (meta.get("performers") or []) if _text(item)], "crew": []},
                            "production_companies": [{"name": meta.get("studio")}] if _text(meta.get("studio")) else [],
                        }
                    else:
                        detail_cache[cache_key] = None
            else:
                cache_key = (
                    media_type,
                    _text(parsed.get("title")),
                    parsed.get("year"),
                    parsed.get("season"),
                    parsed.get("episode"),
                )
                if cache_key not in detail_cache:
                    try:
                        detail_cache[cache_key] = _tmdb_search(parsed, settings, proxy)
                    except organizer.OrganizerError as exc:
                        detail_cache[cache_key] = None
                        result["issues"].append(f"{rel}：TMDB 请求失败：{exc}")
            detail = detail_cache.get(cache_key)
            if not detail:
                result["failed"] += 1
                result["issues"].append(f"{rel}：{'MetaTube 未找到匹配结果' if media_type == 'adult' else 'TMDB 未找到匹配结果'}")
                result["items"].append(
                    {"file": rel, "status": "failed", "message": "MetaTube 未找到匹配结果" if media_type == "adult" else "TMDB 未找到匹配结果"}
                )
                continue
            title = _text(
                detail.get("title") if media_type in {"movie", "adult"} else detail.get("name")
            )
            year_text = _text(
                detail.get("release_date")
                if media_type in {"movie", "adult"}
                else detail.get("first_air_date")
            )
            if media_type in {"movie", "adult"}:
                target_dir = video.parent
                nfo_path = video.with_suffix(".nfo")
                poster_path = target_dir / "poster.jpg"
                fanart_path = target_dir / "fanart.jpg"
                expected_files = [nfo_path]
                if download_images:
                    if _text(detail.get("poster_path")):
                        expected_files.append(poster_path)
                    if _text(detail.get("backdrop_path")):
                        expected_files.append(fanart_path)
                if not overwrite and all(item.exists() for item in expected_files):
                    result["skipped"] += 1
                    result["items"].append(
                        {
                            "file": rel,
                            "status": "skipped",
                            "title": title,
                            "year": year_text[:4],
                            "media_type": media_type,
                            "tmdb_id": detail.get("id"),
                            "message": "NFO 和图片已存在",
                        }
                    )
                    continue
                nfo_path = nfo_path if write_nfo else None
                if write_nfo:
                    _write_xml(nfo_path, _movie_nfo(detail))
                    episode_path = None
            else:
                target_dir = video.parent
                if target_dir.name.lower().startswith(("season ", "season.")):
                    target_dir = target_dir.parent
                nfo_path = target_dir / "tvshow.nfo"
                episode_path = video.with_suffix(".nfo") if write_nfo else None
                poster_path = target_dir / "poster.jpg"
                fanart_path = target_dir / "fanart.jpg"
                expected_files = ([nfo_path] if write_nfo else []) + (
                    [episode_path] if episode_path else []
                )
                if download_images:
                    if _text(detail.get("poster_path")):
                        expected_files.append(poster_path)
                    if _text(detail.get("backdrop_path")):
                        expected_files.append(fanart_path)
                if not overwrite and expected_files and all(item.exists() for item in expected_files):
                    result["skipped"] += 1
                    result["items"].append(
                        {
                            "file": rel,
                            "status": "skipped",
                            "title": title,
                            "year": year_text[:4],
                            "media_type": media_type,
                            "tmdb_id": detail.get("id"),
                            "message": "NFO 和图片已存在",
                        }
                    )
                    continue
                if write_nfo:
                    if overwrite or not nfo_path.exists():
                        _write_xml(nfo_path, _tvshow_nfo(detail))
                    if episode_path:
                        _write_xml(episode_path, _episode_nfo(parsed, detail))
            images_written: list[str] = []
            if download_images:
                poster_url = _image_url(settings, detail.get("poster_path"), "w500")
                if poster_url and (overwrite or not poster_path.exists()):
                    if _download_image(poster_url, poster_path, proxy):
                        images_written.append(str(poster_path))
                backdrop_url = _image_url(settings, detail.get("backdrop_path"), "w780")
                if backdrop_url and (overwrite or not fanart_path.exists()):
                    if _download_image(backdrop_url, fanart_path, proxy):
                        images_written.append(str(fanart_path))
            result["scraped"] += 1
            result["items"].append(
                {
                    "file": rel,
                    "status": "scraped",
                    "title": title,
                    "year": year_text[:4],
                    "media_type": media_type,
                    "tmdb_id": detail.get("id"),
                    "nfo": str(nfo_path) if write_nfo and nfo_path else "",
                    "images": images_written,
                    "message": "刮削完成",
                }
            )
        except ScraperError as exc:
            result["failed"] += 1
            result["issues"].append(f"{rel}：{exc}")
            result["items"].append(
                {"file": rel, "status": "failed", "message": str(exc)}
            )
        except Exception as exc:  # noqa: BLE001
            result["failed"] += 1
            message = str(exc).strip() or exc.__class__.__name__
            result["issues"].append(f"{rel}：{message}")
            result["items"].append(
                {"file": rel, "status": "failed", "message": message}
            )
        if len(result["items"]) > 500:
            result["items"] = result["items"][-500:]
        emit(rel, force=False)
    result["finished_at"] = datetime.now(timezone.utc).isoformat()
    emit("", force=True)
    return result
