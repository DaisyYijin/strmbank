from __future__ import annotations

import json
import hashlib
import logging
import os
import posixpath
import re
import shutil
import time
import ipaddress
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from . import notifications
from .cloud import (
    SourceError,
    _list_p115_child_dirs,
    _p115_error,
    _p115_get_id,
    normalize_source_path,
)
from .generator import GenerationError, normalize_http_url


class OrganizerError(Exception):
    """A local media organizing operation failed."""


logger = logging.getLogger("strmbank.organizer")


DEFAULT_ADULT_CATEGORY_YAML = """# 小姐姐方案：不查询 TMDB；先提取番号并由 MetaTube 确认元数据
# FC2 优先按番号前缀分类；其余按 MetaTube 识别的有码 / 无码分类
adult:
  /小姐姐/FC2:
    code_prefix: 'FC2'
  /小姐姐/无码:
    adult_censored: '无码'
  /小姐姐/日本有码:
    adult_censored: '有码'
  /小姐姐/其他小姐姐:
"""

DEFAULT_CATEGORY_YAML = """# 二级分类默认规则：按媒体类型内从上到下匹配第一条
# 同一分类多个条件需要同时满足；同一条件多个值用英文逗号分隔并命中任意一个；值前加 ! 表示排除
# movie 自动放到 电影/分类名；tv 自动放到 电视剧/分类名；adult 自动放到 小姐姐/分类名
# 默认分类结构参考 MoviePilot 二级分类策略
movie:
  /电影/动画电影:
    genre_ids: '16'
  /电影/华语电影:
    original_language: 'zh,cn,bo,za'
  /电影/外语电影:

tv:
  /电视剧/国漫:
    genre_ids: '16'
    origin_country: 'CN,TW,HK'
  /电视剧/日番:
    genre_ids: '16'
    origin_country: 'JP'
  /电视剧/纪录片:
    genre_ids: '99'
  /电视剧/儿童:
    genre_ids: '10762'
  /电视剧/综艺:
    genre_ids: '10764,10767'
  /电视剧/国产剧:
    origin_country: 'CN,TW,HK'
  /电视剧/欧美剧:
    origin_country: 'US,FR,GB,DE,ES,IT,NL,PT,RU,UK'
  /电视剧/日韩剧:
    origin_country: 'JP,KP,KR,TH,IN,SG'
  /电视剧/未分类:

""" + DEFAULT_ADULT_CATEGORY_YAML

LEGACY_DEFAULT_CATEGORY_YAML = DEFAULT_CATEGORY_YAML.replace(
    "  /电影/华语电影:\n",
    "  /电影/纪录片:\n    genre_ids: '99'\n  /电影/华语电影:\n",
    1,
)

DEFAULT_ADULT_WASH_YAML = """# 小姐姐洗版策略：第一级为策略别名，可自定义
小姐姐洗版策略:
  mode: replace
  media_type: adult
  priority_level:
    - resource_pix: "2160p,4k"
      resource_type: "BluRay"
      resource_effect: "!DV"
    - resource_pix: "1080p"
      resource_type: "BluRay"
    - resource_pix: "2160p,4k"
      resource_type: "WEB-DL"
      resource_effect: "!DV"
    - resource_pix: "1080p"
小姐姐兜底策略:
  media_type: adult
  mode: max_size
"""

DEFAULT_WASH_YAML = """# 洗版策略按媒体类型分别配置；priority_level 从上到下优先级递减
# mode 支持 replace / always / coexist / skip / max_size / min_size
# resource_effect 的 !DV 表示排除杜比视界；旧版规则变量写在优先级中
电影洗版策略:
  mode: replace
  media_type: movie
  priority_level:
    - resource_team: "WiKi"
      resource_effect: "!DV"
    - resource_pix: "2160p,4k"
      resource_type: "BluRay"
      resource_effect: "!DV"
    - resource_pix: "1080p"
      resource_type: "BluRay"
    - resource_pix: "2160p,4k"
      resource_type: "WEB-DL"
      resource_effect: "!DV"
    - resource_pix: "1080p"

剧集洗版策略:
  mode: replace
  media_type: tv
  priority_level:
    - resource_pix: "2160p,4k"
      resource_type: "BluRay"
      resource_effect: "!DV"
    - resource_pix: "1080p"
      resource_type: "BluRay"
    - resource_pix: "2160p,4k"
      resource_type: "WEB-DL"
      resource_effect: "!DV"
    - resource_pix: "1080p"

""" + DEFAULT_ADULT_WASH_YAML + """
电影兜底策略:
  media_type: movie
  mode: max_size

剧集兜底策略:
  media_type: tv
  mode: max_size
"""

LEGACY_DEFAULT_WASH_YAMLS = (
    """# 洗版策略使用 YAML；按从上到下顺序匹配第一条策略
# mode 支持 replace / always / coexist / skip；max_pix 支持 max / 1080p
# dv 支持 prefer / any / avoid；size 支持 small / large / any
# old_version_target 支持 existing（存在目录）或 redundant（冗余目录）
# 小姐姐方案：按番号识别同一部作品，再比较清晰度、片源、特效和体积
小姐姐高清优先:
  media_type: adult
  mode: replace
  prefer:
    max_pix: max
    dv: prefer
    size: small
  old_version_target: existing

默认洗版:
  mode: replace
  prefer:
    max_pix: max
    dv: prefer
    size: small
  old_version_target: existing
""",
    """默认洗版:
  mode: replace
  prefer:
    max_pix: max
    dv: prefer
    size: small
  old_version_target: existing
""",
)


DEFAULT_ORGANIZER_CONFIG = {
    "directories": {
        "storage": "p115",
        "source_dirs": [],
        "target_dir": "/媒体库",
        "existing_dir": "/已存在",
        "redundant_dir": "/冗余",
        "strm_output_dir": "/media/STRM",
        "strm_enabled": True,
        "extensions": ".mkv,.mp4,.avi,.mov,.wmv,.ts,.m2ts,.flv,.webm,.rmvb,.iso",
        "recursive": True,
        "min_video_size_mb": 0,
    },
    "rename": {
        "movie_folder": "{first_letter}-{title}-{year}-(tmdb = {tmdb_id})",
        "movie_file": "{title}<.{year}>.{resource_pix}<.{fps}><.{resource_version}><.{resource_source}><.{resource_type}><.{resource_effect.replace('.', ' ')}><.{video_encode}><.{audio_encode}><-{resource_team}>{ext}",
        "tv_folder": "{first_letter}-{title}-{year}-(tmdb = {tmdb_id})",
        "tv_file": "{title}<.{year}>.{season_episode}<.{resource_pix}><.{fps}><.{resource_version}><.{resource_source}><.{resource_type}><.{resource_effect.replace('.', ' ')}><.{video_encode}><.{audio_encode}><-{resource_team}>{ext}",
        "adult_folder": "{code}",
        "adult_file": "{code}<.{title}><.{resource_type}><.{resource_pix}><.{video_encode}>{ext}",
    },
    "category": {
        "yaml": DEFAULT_CATEGORY_YAML,
        "rules": "",
    },
    "wash": {
        "yaml": DEFAULT_WASH_YAML,
        "mode": "better",
        "prefer_resolution": "max",
        "tie_size": "small",
    },
    "ai": {
        "mode": "off",
        "api_url": "https://api.deepseek.com",
        "api_key": "",
        "model": "deepseek-flash",
    },
}

LEGACY_DEFAULT_RENAME_TEMPLATES = {
    "movie_folder": (
        "{first_letter}-{title} - {year} - [(tmdb = {tmdb_id})]",
        "{title} ({year})",
    ),
    "movie_file": (
        "{title}.{year}<.{resource_pix}><.{fps}><.{resource_version}><.{resource_source}><.{resource_type}><.{resource_effect}><.{video_encode}><.{audio_encode}><-{resource_team}>",
        "{title}<.{en_title.replace('.', ' ')}>.{year}<.{resource_type}><.{resource_effect.replace('.', ' ')}><.{resource_pix}><.{video_encode}><.{audio_encode}>{ext}",
        "{title} ({year})< - {resource_pix}>{ext}",
        "{title} ({year})< - {resource_effect.replace('.', ' ')}>< - {resource_version}>< - {resource_pix}>< - {fps}>< - {resource_type}>< - {video_encode}>< - {audio_encode}>< - {resource_team}>{ext}",
    ),
    "tv_folder": (
        "{title}.{year}<.[[tmdbid={tmdb_id}]]>/Season {season_num}",
        "{title} ({year})/Season {season_num:02d}",
    ),
    "tv_file": (
        "{title}<.{en_title.replace('.', ' ')}>.{season_episode}<.{resource_pix}><.{fps}><.{resource_version}><.{resource_source}><.{resource_type}><.{resource_effect}><.{video_encode}><.{audio_encode}>{ext}",
        "{title}<.{en_title.replace('.', ' ')}>.{season_episode}<.{resource_pix}><.{fps}><.{resource_version}><.{resource_source}><.{resource_type}><.{resource_effect}><.{video_encode}><.{audio_encode}>",
        "{title} - {season_episode}< - 第 {episode} 集>< - {resource_pix}>{ext}",
        "{title} - {season_episode}< - 第 {episode} 集>< - {resource_effect.replace('.', ' ')}>< - {resource_version}>< - {resource_pix}>< - {fps}>< - {resource_type}>< - {video_encode}>< - {audio_encode}>< - {resource_team}>{ext}",
    ),
}

SIDECAR_EXTENSIONS = {
    ".srt",
    ".ass",
    ".ssa",
    ".sub",
    ".idx",
    ".vtt",
    ".nfo",
    ".jpg",
    ".jpeg",
    ".png",
    ".webp",
    ".gif",
}

CLOUD_JUNK_EXTENSIONS = {".url", ".html", ".htm", ".webloc", ".lnk"}
CLOUD_JUNK_KEYWORDS = (
    "广告",
    "推广",
    "加群",
    "二维码",
    "扫码",
    "福利",
    "最新地址",
    "防走失",
    "sample",
    "trailer",
    "预告",
    "苍老师",
    "强力推荐",
    "官方指定",
    "官方网站",
    "全网最",
    "体育平台",
    "电竞平台",
    "直播平台",
    "棋牌",
    "博彩",
    "彩票",
    "免费观看",
    "在线观看",
    "高清影院",
    "影视大全",
    "永久地址",
    "点击进入",
    "下载app",
    "加微信",
    "加qq",
    "qq群",
    "网址",
)
CLOUD_VIDEO_EXTENSIONS = {
    ".mp4", ".mkv", ".avi", ".mov", ".wmv", ".ts", ".m2ts", ".flv",
    ".webm", ".rmvb", ".rm", ".mpg", ".mpeg", ".3gp", ".vob", ".iso", ".m4v",
}

TEMPLATE_VARIABLES = {
    "title": "识别后的片名",
    "first_letter": "片名首字母（中文按拼音）",
    "year": "上映年份",
    "season": "季号，可写 {season:02d}",
    "episode": "集号，可写 {episode:02d}",
    "resolution": "分辨率，如 1080p / 2160p",
    "source": "片源，如 BluRay / WEB-DL",
    "codec": "视频编码，如 x265",
    "group": "发布组",
    "resource_team": "制作或发布团队",
    "tmdb_id": "TMDB ID",
    "code": "小姐姐番号，例如 SSIS-123 / FC2-PPV-1234567",
    "studio": "番号前缀，例如 SSIS / FC2",
    "number": "番号数字部分",
    "actress": "女优姓名（由小姐姐元数据 API 补全）",
    "original_name": "原文件名（不含扩展名）",
    "ext": "扩展名，含点",
}

RENAME_VARIABLE_NAMES = {
    "title",
    "first_letter",
    "year",
    "season",
    "episode",
    "season_num",
    "season_episode",
    "resolution",
    "resource_pix",
    "source",
    "resource_type",
    "codec",
    "video_encode",
    "audio_encode",
    "group",
    "resource_source",
    "resource_team",
    "resource_effect",
    "resource_version",
    "fps",
    "tmdb_id",
    "code",
    "studio",
    "number",
    "actress",
    "original_name",
    "ext",
    "en_title",
}

def _load_yaml_module():
    try:
        import yaml
    except ImportError as exc:
        raise ValueError("YAML 解析需要安装 PyYAML") from exc
    return yaml


def _legacy_wash_to_yaml(wash: dict) -> str:
    mode = str(wash.get("mode") or "better")
    max_pix = "1080p" if wash.get("prefer_resolution") == "1080p" else "max"
    size = str(wash.get("tie_size") or "small")
    return (
        "默认洗版:\n"
        f"  mode: {mode}\n"
        "  prefer:\n"
        f"    max_pix: {max_pix}\n"
        f"    size: {size}\n"
        "  old_version_target: existing\n"
    )


_CATEGORY_DEFAULT_EXPLICIT_PATHS = {
    "movie": {
        "动画电影": "/电影/动画电影",
        "华语电影": "/电影/华语电影",
        "外语电影": "/电影/外语电影",
    },
    "tv": {
        "国漫": "/电视剧/国漫",
        "日番": "/电视剧/日番",
        "纪录片": "/电视剧/纪录片",
        "儿童": "/电视剧/儿童",
        "综艺": "/电视剧/综艺",
        "国产剧": "/电视剧/国产剧",
        "欧美剧": "/电视剧/欧美剧",
        "日韩剧": "/电视剧/日韩剧",
        "未分类": "/电视剧/未分类",
    },
    "adult": {
        "FC2": "/小姐姐/FC2",
        "无码": "/小姐姐/无码",
        "日本有码": "/小姐姐/日本有码",
        "其他小姐姐": "/小姐姐/其他小姐姐",
    },
}


def _explicit_default_category_paths(text: str) -> str:
    lines: list[str] = []
    section = ""
    for line in text.splitlines():
        stripped = line.strip()
        if line and not line[0].isspace() and stripped.endswith(":") and not stripped.startswith("#"):
            section = stripped[:-1].strip()
        elif (
            section in _CATEGORY_DEFAULT_EXPLICIT_PATHS
            and line.startswith("  ")
            and not line.startswith("   ")
        ):
            match = re.match(r"^  ([^:#]+?):(.*)$", line)
            if match:
                key = match.group(1).strip().strip("'\"")
                replacement = _CATEGORY_DEFAULT_EXPLICIT_PATHS[section].get(key)
                if replacement:
                    line = f"  {replacement}:{match.group(2)}"
        lines.append(line)
    return "\n".join(lines)


def _migrate_legacy_adult_censored_rules(text: str) -> str:
    if not text or "adult_censored" in text or "adult:" not in text:
        return text
    lines = text.splitlines()
    in_adult = False
    current_key = ""
    changed = False
    for index, line in enumerate(lines):
        stripped = line.strip()
        if line and not line[0].isspace() and stripped.endswith(":"):
            in_adult = stripped == "adult:"
            current_key = ""
            continue
        if not in_adult:
            continue
        if line.startswith("  ") and not line.startswith("    ") and stripped.endswith(":"):
            current_key = stripped.rstrip(":")
            continue
        if stripped.startswith("title_keywords:") and current_key.endswith("/无码"):
            if any(marker in stripped for marker in ("无码", "無碼", "uncensored", "无修正")):
                indent = line[: len(line) - len(line.lstrip())]
                lines[index] = f"{indent}adult_censored: '无码'"
                changed = True
        elif stripped.startswith("code_prefix:") and current_key.endswith("/日本有码"):
            indent = line[: len(line) - len(line.lstrip())]
            lines[index] = f"{indent}adult_censored: '有码'"
            changed = True
    return "\n".join(lines) if changed else text


def load_organizer_config(raw: str | dict | None) -> dict:
    config = deepcopy(DEFAULT_ORGANIZER_CONFIG)
    if isinstance(raw, str) and raw.strip():
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            raw = None
    if not isinstance(raw, dict):
        return config
    for section in ("directories", "rename", "category", "wash", "ai"):
        value = raw.get(section)
        if isinstance(value, dict):
            for key, item in value.items():
                if key in config[section]:
                    config[section][key] = item
    for key, legacy_templates in LEGACY_DEFAULT_RENAME_TEMPLATES.items():
        current_template = str(config["rename"].get(key) or "")
        normalized_current = re.sub(r"\s+", "", current_template)
        if any(
            normalized_current == re.sub(r"\s+", "", template)
            for template in legacy_templates
        ):
            config["rename"][key] = DEFAULT_ORGANIZER_CONFIG["rename"][key]
    raw_category = raw.get("category")
    if isinstance(raw_category, dict) and "yaml" not in raw_category and raw_category.get("rules"):
        config["category"]["yaml"] = ""
    raw_wash = raw.get("wash")
    if (
        isinstance(raw_wash, dict)
        and "yaml" not in raw_wash
        and any(key in raw_wash for key in ("mode", "prefer_resolution", "tie_size"))
    ):
        config["wash"]["yaml"] = _legacy_wash_to_yaml(raw_wash)
    category_yaml = str(config["category"].get("yaml") or "")
    if category_yaml.strip():
        if (
            _explicit_default_category_paths(category_yaml).strip()
            == _explicit_default_category_paths(LEGACY_DEFAULT_CATEGORY_YAML).strip()
        ):
            category_yaml = DEFAULT_CATEGORY_YAML
        category_yaml = _migrate_legacy_adult_censored_rules(category_yaml)
        category_yaml = _explicit_default_category_paths(category_yaml)
        config["category"]["yaml"] = category_yaml
    if category_yaml.strip() and not re.search(r"(?m)^adult\s*:", category_yaml):
        config["category"]["yaml"] = (
            category_yaml.rstrip() + "\n\n" + DEFAULT_ADULT_CATEGORY_YAML
        )
    wash_yaml = str(config["wash"].get("yaml") or "")
    normalized_wash = wash_yaml.replace("\r\n", "\n").strip()
    if any(
        normalized_wash == legacy.replace("\r\n", "\n").strip()
        for legacy in LEGACY_DEFAULT_WASH_YAMLS
    ):
        wash_yaml = DEFAULT_WASH_YAML
        normalized_wash = wash_yaml.strip()
        config["wash"]["yaml"] = wash_yaml
    if (
        wash_yaml.strip()
        and not re.search(r"(?m)^\s*media_type:\s*adult\s*$", wash_yaml)
        and not re.search(
            r"(?m)^(?:mode|prefer|media_type|category|old_version_target|scope|priority_level)\s*:",
            wash_yaml,
        )
    ):
        config["wash"]["yaml"] = DEFAULT_ADULT_WASH_YAML + "\n" + wash_yaml
    raw_ai = raw.get("ai")
    if isinstance(raw_ai, dict):
        ai_section = config["ai"]
        if "mode" not in raw_ai:
            enabled_raw = raw_ai.get("enabled")
            enabled = (
                enabled_raw
                if isinstance(enabled_raw, bool)
                else str(enabled_raw or "").strip().lower() in {"1", "true", "yes", "on"}
            )
            ai_section["mode"] = "assist" if enabled else "off"
        if ai_section.get("mode") not in {"off", "assist", "force"}:
            ai_section["mode"] = "off"
        legacy_url = str(raw_ai.get("api_url") or "").strip()
        if not legacy_url or legacy_url.rstrip("/") == "https://api.openai.com/v1":
            ai_section["api_url"] = DEFAULT_ORGANIZER_CONFIG["ai"]["api_url"]
        if not str(raw_ai.get("model") or "").strip():
            ai_section["model"] = DEFAULT_ORGANIZER_CONFIG["ai"]["model"]
    if not isinstance(config["directories"].get("source_dirs"), list):
        config["directories"]["source_dirs"] = []
    return config


def _as_bool(value: object, label: str) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value or "").strip().lower()
    if text in {"1", "true", "yes", "on"}:
        return True
    if text in {"0", "false", "no", "off", ""}:
        return False
    raise ValueError(f"{label}选项有误")


def _clean_text(value: object, max_length: int, label: str) -> str:
    text = str(value or "").strip()
    if len(text) > max_length:
        raise ValueError(f"{label}过长")
    return text


def _clean_template(value: object, label: str, *, allow_slash: bool) -> str:
    template = _clean_text(value, 300, label)
    if not template:
        raise ValueError(f"请填写{label}")
    if template.startswith("/") or "\\" in template:
        raise ValueError(f"{label}需使用相对路径")
    parts = template.split("/")
    if any(part in {".", ".."} or not part.strip() for part in parts):
        raise ValueError(f"{label}路径无效")
    if not allow_slash and len(parts) > 1:
        raise ValueError(f"{label}只填写文件名")
    return template


def _safe_category(value: str) -> str:
    category = value.strip().strip("/")
    if not category:
        raise ValueError("请填写分类名称")
    parts = category.split("/")
    if "\\" in category or any(part in {"", ".", ".."} for part in parts):
        raise ValueError(f"分类名称无效：{value}")
    return "/".join(part.strip() for part in parts)


def parse_category_rules(text: object) -> list[dict]:
    rules: list[dict] = []
    for index, raw_line in enumerate(str(text or "").splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [part.strip() for part in line.split("|")]
        category = _safe_category(parts[0])
        rule: dict[str, Any] = {
            "category": category,
            "type": "",
            "genres": [],
            "languages": [],
            "countries": [],
        }
        for condition in parts[1:]:
            if not condition:
                continue
            if "=" not in condition:
                raise ValueError(f"二级分类第 {index} 行条件格式有误")
            key, value = condition.split("=", 1)
            key = key.strip().lower()
            values = [item.strip() for item in value.split(",") if item.strip()]
            if key in {"type", "media_type"}:
                if len(values) != 1 or values[0] not in {"movie", "tv"}:
                    raise ValueError(f"二级分类第 {index} 行 type 需为 movie 或 tv")
                rule["type"] = values[0]
            elif key in {"genre", "genres"}:
                rule["genres"] = [item.lower() for item in values]
            elif key in {"lang", "language"}:
                rule["languages"] = [item.lower() for item in values]
            elif key in {"country", "origin_country"}:
                rule["countries"] = [item.upper() for item in values]
            else:
                raise ValueError(f"二级分类第 {index} 行使用了未知条件：{key}")
        rules.append(rule)
    return rules


def _yaml_tokens(value: object) -> list[str]:
    if isinstance(value, (list, tuple)):
        raw_values = [str(item) for item in value]
    else:
        raw_values = str(value if value is not None else "").split(",")
    tokens: list[str] = []
    for raw in raw_values:
        for token in str(raw).split(","):
            token = token.strip()
            if token:
                tokens.append(token)
    return tokens


def _yaml_condition_tokens(key: str, value: object) -> list[str]:
    tokens = _yaml_tokens(value)
    if key == "genre_ids":
        for token in tokens:
            if not token.lstrip("!").strip().isdigit():
                raise ValueError(f"genre_ids 需填写 TMDB 类型数字 ID：{token}")
    if key in {"release_year", "year"}:
        for token in tokens:
            for part in token.lstrip("!").split("-"):
                if part and not part.isdigit():
                    raise ValueError(f"release_year 格式有误：{token}")
    return tokens


def _yaml_category_path(media_type: str, raw_name: object) -> str:
    prefix = {"movie": "电影", "tv": "电视剧", "adult": "小姐姐"}.get(
        media_type, "电影"
    )
    other_prefixes = ["电影", "电视剧", "小姐姐", "movie", "tv", "adult"]
    name = _safe_category(str(raw_name)).lstrip("/")
    for candidate in other_prefixes:
        if name == candidate:
            return prefix
        if name.startswith(candidate + "/"):
            name = name[len(candidate) + 1 :]
            break
    return name if name == prefix else f"{prefix}/{name}"


def parse_category_yaml(text: object) -> list[dict]:
    source = str(text or "").strip()
    if not source:
        return []
    yaml = _load_yaml_module()
    try:
        data = yaml.safe_load(source)
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"二级分类 YAML 格式有误：{exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("二级分类 YAML 顶层需为 movie / tv / adult 映射")
    unknown_top = [str(key) for key in data if key not in {"movie", "tv", "adult"}]
    if unknown_top:
        raise ValueError("二级分类 YAML 顶层只支持 movie、tv 和 adult")
    rules: list[dict] = []
    for media_type, prefix in (("movie", "电影"), ("tv", "电视剧"), ("adult", "小姐姐")):
        section = data.get(media_type)
        if section is None:
            continue
        if not isinstance(section, dict):
            raise ValueError(f"{media_type} 分类需为 YAML 映射")
        for raw_name, raw_conditions in section.items():
            category = _yaml_category_path(media_type, raw_name)
            if raw_conditions is None:
                conditions: dict[str, object] = {}
            elif isinstance(raw_conditions, dict):
                conditions = {}
                for raw_key, raw_value in raw_conditions.items():
                    key = str(raw_key).strip()
                    aliases = {
                        "lang": "original_language",
                        "language": "original_language",
                        "year": "release_year",
                        "genre": "genres",
                        "country": "origin_country",
                        "countries": "origin_country",
                        "code": "code_prefix",
                        "keywords": "title_keywords",
                        "censored": "adult_censored",
                        "meta_class": "adult_censored",
                        "actors": "actress",
                        "performer": "actress",
                        "performers": "actress",
                        "maker": "studio",
                        "label": "studio",
                        "provider": "meta_provider",
                        "tag": "tags",
                        "meta_tags": "tags",
                    }
                    key = aliases.get(key, key)
                    if key not in {
                        "genre_ids",
                        "original_language",
                        "origin_country",
                        "production_countries",
                        "release_year",
                        "genres",
                        "code_prefix",
                        "title_keywords",
                        "adult_censored",
                        "actress",
                        "studio",
                        "series",
                        "tags",
                        "meta_provider",
                        "meta_id",
                    }:
                        raise ValueError(f"二级分类 YAML 不支持条件：{raw_key}")
                    _yaml_condition_tokens(key, raw_value)
                    conditions[key] = raw_value
            else:
                raise ValueError(f"分类「{raw_name}」的条件需为 YAML 映射")
            rules.append(
                {
                    "media_type": media_type,
                    "category": category,
                    "conditions": conditions,
                }
            )
    return rules


def _yaml_value_matches(
    item_values: set[str], spec: object, *, numeric: bool = False
) -> bool:
    raw_spec = str(spec).strip() if isinstance(spec, str) else None
    if raw_spec and raw_spec.startswith("!"):
        tokens = ["!" + token for token in _yaml_tokens(raw_spec[1:])]
    else:
        tokens = _yaml_condition_tokens("genre_ids" if numeric else "text", spec)
    includes: set[str] = set()
    excludes: set[str] = set()
    for token in tokens:
        target = excludes if token.startswith("!") else includes
        value = token[1:] if token.startswith("!") else token
        target.add(value.lower() if not numeric else str(int(value)))
    normalized = {str(value).lower() for value in item_values}
    if includes and not normalized.intersection(includes):
        return False
    if excludes and normalized.intersection(excludes):
        return False
    return True


def _yaml_year_matches(year: object, spec: object) -> bool:
    try:
        item_year = int(year)
    except (TypeError, ValueError):
        return False
    includes: list[tuple[int, int]] = []
    excludes: list[tuple[int, int]] = []
    raw_spec = str(spec).strip() if isinstance(spec, str) else None
    if raw_spec and raw_spec.startswith("!"):
        tokens = ["!" + token for token in _yaml_tokens(raw_spec[1:])]
    else:
        tokens = _yaml_tokens(spec)
    for token in tokens:
        target = excludes if token.startswith("!") else includes
        value = token[1:] if token.startswith("!") else token
        bounds = value.split("-", 1)
        try:
            start = int(bounds[0])
            end = int(bounds[1]) if len(bounds) > 1 and bounds[1] else start
        except ValueError:
            continue
        target.append((min(start, end), max(start, end)))
    if includes and not any(start <= item_year <= end for start, end in includes):
        return False
    if excludes and any(start <= item_year <= end for start, end in excludes):
        return False
    return True


def _yaml_keyword_matches(text: str, spec: object) -> bool:
    raw_spec = str(spec).strip() if isinstance(spec, str) else None
    if raw_spec and raw_spec.startswith("!"):
        tokens = ["!" + token for token in _yaml_tokens(raw_spec[1:])]
    else:
        tokens = _yaml_tokens(spec)
    includes: list[str] = []
    excludes: list[str] = []
    for token in tokens:
        target = excludes if token.startswith("!") else includes
        target.append((token[1:] if token.startswith("!") else token).lower())
    haystack = str(text or "").lower()
    if includes and not any(token in haystack for token in includes):
        return False
    if excludes and any(token in haystack for token in excludes):
        return False
    return True


def _select_category_yaml(item: dict, rules: list[dict]) -> str:
    media_type = item.get("media_type") or "movie"
    genre_ids = {
        str(value) for value in item.get("genre_ids") or [] if str(value).isdigit()
    }
    genres = {str(value).lower() for value in item.get("genres") or []}
    language = str(item.get("original_language") or "").strip().lower()
    countries = {
        str(value).upper()
        for value in (item.get("origin_country") or []) + (item.get("production_countries") or [])
        if value
    }
    code = str(item.get("code") or "").upper()
    code_prefixes = {
        part for part in (code.split("-")[0] if code else "", str(item.get("studio") or "").upper())
        if part
    }
    keyword_text = f"{item.get('title') or ''} {item.get('original_name') or ''}"
    for rule in rules:
        if rule.get("media_type") != media_type:
            continue
        matched = True
        for key, spec in (rule.get("conditions") or {}).items():
            if key == "genre_ids":
                ok = _yaml_value_matches(genre_ids, spec, numeric=True)
            elif key == "original_language":
                ok = _yaml_value_matches({language}, spec)
            elif key in {"origin_country", "production_countries"}:
                ok = _yaml_value_matches(countries, spec)
            elif key in {"release_year", "year"}:
                ok = _yaml_year_matches(item.get("year"), spec)
            elif key in {"genres", "genre"}:
                ok = _yaml_value_matches(genres, spec)
            elif key in {"code_prefix", "code"}:
                ok = _yaml_value_matches(code_prefixes, spec)
            elif key in {"title_keywords", "keywords"}:
                ok = _yaml_keyword_matches(keyword_text, spec)
            elif key == "adult_censored":
                ok = _yaml_value_matches(
                    {str(item.get("adult_censored") or "").lower()},
                    spec,
                )
            elif key == "actress":
                performers = item.get("performers")
                if isinstance(performers, list):
                    actress_text = " ".join(str(value) for value in performers)
                else:
                    actress_text = str(item.get("actress") or "")
                ok = _yaml_keyword_matches(actress_text, spec)
            elif key == "studio":
                ok = _yaml_keyword_matches(str(item.get("studio") or ""), spec)
            elif key == "series":
                ok = _yaml_keyword_matches(str(item.get("series") or ""), spec)
            elif key == "tags":
                tag_values = item.get("tags") or item.get("genres") or []
                if not isinstance(tag_values, list):
                    tag_values = [tag_values]
                ok = _yaml_value_matches(
                    {str(value) for value in tag_values if str(value).strip()},
                    spec,
                )
            elif key == "meta_provider":
                ok = _yaml_value_matches(
                    {str(item.get("meta_provider") or "").lower()},
                    spec,
                )
            elif key == "meta_id":
                ok = _yaml_value_matches(
                    {str(item.get("meta_id") or "").lower()},
                    spec,
                )
            else:
                ok = False
            if not ok:
                matched = False
                break
        if matched:
            return rule["category"]
    return {"movie": "电影/未分类", "tv": "电视剧/未分类", "adult": "小姐姐/未分类"}.get(
        media_type, "电影/未分类"
    )


WASH_PRIORITY_META_FIELDS = {
    "adult_censored",
    "series",
    "genres",
    "tags",
    "meta_provider",
    "meta_id",
    "performers",
}


def _parse_wash_priority_levels(name: str, raw: object) -> list[dict[str, str]]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError(f"洗版策略「{name}」的 priority_level 需为 YAML 列表")
    levels: list[dict[str, str]] = []
    for index, item in enumerate(raw, start=1):
        if not isinstance(item, dict) or not item:
            raise ValueError(
                f"洗版策略「{name}」的第 {index} 条 priority_level 需为非空映射"
            )
        rule: dict[str, str] = {}
        for field, condition in item.items():
            key = str(field).strip()
            if key not in RENAME_VARIABLE_NAMES and key not in WASH_PRIORITY_META_FIELDS:
                raise ValueError(
                    f"洗版策略「{name}」的 priority_level 变量名有误：{key}"
                )
            if isinstance(condition, (list, tuple)):
                condition_text = ",".join(
                    str(value).strip() for value in condition if str(value).strip()
                )
            else:
                condition_text = str(condition if condition is not None else "").strip()
            if not condition_text:
                raise ValueError(
                    f"洗版策略「{name}」的 priority_level 字段需填写非空条件：{key}"
                )
            rule[key] = condition_text
        levels.append(rule)
    return levels


def _legacy_wash_strategy(wash: dict) -> dict:
    return {
        "name": "默认洗版",
        "mode": str(wash.get("mode") or "better"),
        "media_type": "",
        "categories": [],
        "prefer_resolution": str(wash.get("prefer_resolution") or "max"),
        "prefer_dv": "prefer",
        "tie_size": str(wash.get("tie_size") or "any"),
        "loser_dir": "existing",
        "scope": "all",
        "priority_level": [],
    }


def parse_wash_yaml(text: object) -> list[dict]:
    source = str(text or "").strip()
    if not source:
        return []
    yaml = _load_yaml_module()
    try:
        data = yaml.safe_load(source)
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"洗版 YAML 格式有误：{exc}") from exc
    if data is None:
        return []
    strategy_keys = {
        "mode",
        "prefer",
        "media_type",
        "category",
        "old_version_target",
        "priority_level",
        "scope",
    }
    raw: list[tuple[str, object]] = []
    if isinstance(data, list):
        for index, item in enumerate(data, start=1):
            if isinstance(item, dict):
                raw.append((str(item.get("name") or f"策略 {index}"), item))
    elif isinstance(data, dict):
        if strategy_keys.intersection(data):
            raw.append(("默认洗版", data))
        else:
            raw = [(str(name), body) for name, body in data.items()]
    else:
        raise ValueError("洗版 YAML 需为策略映射或策略列表")
    strategies: list[dict] = []
    for name, raw_body in raw:
        if not isinstance(raw_body, dict):
            raise ValueError(f"洗版策略「{name}」需为 YAML 映射")
        priority_levels = _parse_wash_priority_levels(
            name, raw_body.get("priority_level")
        )
        scope = str(raw_body.get("scope") or "all").strip().lower()
        if scope not in {"all", "group"}:
            raise ValueError(f"洗版策略「{name}」的 scope 只支持 all 或 group")
        mode_value = str(raw_body.get("mode") or "replace").strip().lower()
        mode_map = {
            "better": "better",
            "replace": "better",
            "always": "always",
            "coexist": "coexist",
            "skip": "skip",
            "max_size": "max_size",
            "min_size": "min_size",
        }
        if mode_value not in mode_map:
            raise ValueError(f"洗版策略「{name}」的 mode 有误：{mode_value}")
        mapped_mode = (
            "replace"
            if mode_value == "replace" and priority_levels
            else ("better" if mode_value == "replace" else mode_map[mode_value])
        )
        media_type = str(raw_body.get("media_type") or "").strip().lower()
        if media_type in {"all", "全部"}:
            media_type = ""
        if media_type not in {"", "movie", "tv", "adult"}:
            raise ValueError(f"洗版策略「{name}」的 media_type 需为 movie、tv 或 adult")
        category_raw = raw_body.get("category") or ""
        if isinstance(category_raw, (list, tuple)):
            categories = [str(item).strip() for item in category_raw if str(item).strip()]
        else:
            categories = [item.strip() for item in str(category_raw).split(",") if item.strip()]
        prefer = raw_body.get("prefer") or {}
        if not isinstance(prefer, dict):
            raise ValueError(f"洗版策略「{name}」的 prefer 需为 YAML 映射")
        max_pix = str(prefer.get("max_pix") or "max").strip().lower()
        if max_pix in {"1080p", "1080"}:
            prefer_resolution = "1080p"
        elif max_pix in {"", "max", "4k", "2160", "2160p"}:
            prefer_resolution = "max"
        else:
            raise ValueError(f"洗版策略「{name}」的 prefer.max_pix 有误")
        prefer_dv = str(prefer.get("dv") or "prefer").strip().lower()
        if prefer_dv not in {"prefer", "any", "avoid"}:
            raise ValueError(f"洗版策略「{name}」的 prefer.dv 有误")
        tie_size = str(prefer.get("size") or "any").strip().lower()
        if tie_size not in {"small", "large", "any", ""}:
            raise ValueError(f"洗版策略「{name}」的 prefer.size 有误")
        loser_dir = str(raw_body.get("old_version_target") or "existing").strip().lower()
        if loser_dir not in {"existing", "redundant"}:
            raise ValueError(
                f"洗版策略「{name}」的 old_version_target 只支持 existing 或 redundant"
            )
        strategies.append(
            {
                "name": name,
                "mode": mapped_mode,
                "media_type": media_type,
                "categories": categories,
                "prefer_resolution": prefer_resolution,
                "prefer_dv": prefer_dv,
                "tie_size": tie_size or "any",
                "loser_dir": loser_dir,
                "scope": scope,
                "priority_level": priority_levels,
            }
        )
    if not strategies:
        raise ValueError("洗版 YAML 至少需要一条策略")
    return strategies


_YAML_FIELD_LABELS = {
    "genre_ids": "类型",
    "original_language": "语言",
    "origin_country": "国家",
    "production_countries": "制片国家",
    "release_year": "年份",
    "genres": "类型名称",
    "code_prefix": "番号前缀",
    "title_keywords": "标题关键词",
    "adult_censored": "有码/无码识别",
    "title": "片名",
    "year": "年份",
    "resource_pix": "分辨率",
    "resource_type": "片源类型",
    "resource_effect": "画质效果",
    "video_encode": "视频编码",
    "audio_encode": "音频编码",
    "resource_source": "片源",
    "resource_team": "制作组",
    "resource_version": "版本",
    "resource_tags": "资源标签",
    "video_profile": "视频规格",
    "fps": "帧率",
    "size": "文件大小",
    "tmdb_id": "TMDB 编号",
    "category": "分类",
    "first_letter": "首字母",
    "studio": "番号前缀",
    "code": "番号",
    "actress": "女优",
    "performers": "女优",
    "series": "系列",
    "tags": "标签",
    "meta_provider": "MetaTube 来源",
    "meta_id": "MetaTube 编号",
    "number": "番号数字",
    "resolution": "分辨率",
    "source": "片源",
    "codec": "编码",
    "group": "发布组",
    "season": "季号",
    "episode": "集号",
    "season_episode": "季集",
}

_YAML_GENRE_LABELS = {
    "12": "冒险",
    "14": "奇幻",
    "16": "动画",
    "18": "剧情",
    "27": "恐怖",
    "28": "动作",
    "35": "喜剧",
    "36": "历史",
    "37": "西部",
    "53": "惊悚",
    "80": "犯罪",
    "99": "纪录片",
    "878": "科幻",
    "9648": "悬疑",
    "10749": "爱情",
    "10751": "家庭",
    "10752": "战争",
    "10759": "动作冒险",
    "10762": "儿童",
    "10763": "新闻",
    "10764": "综艺",
    "10765": "科幻奇幻",
    "10766": "肥皂剧",
    "10767": "脱口秀",
    "10768": "战争与政治",
    "10770": "电视电影",
}

_YAML_LANGUAGE_LABELS = {
    "zh": "中文（普通话）",
    "cn": "粤语",
    "bo": "藏语",
    "za": "壮语",
    "en": "英语",
    "ja": "日语",
    "ko": "韩语",
    "fr": "法语",
    "de": "德语",
    "es": "西班牙语",
    "it": "意大利语",
    "ru": "俄语",
    "pt": "葡萄牙语",
}

_YAML_COUNTRY_LABELS = {
    "CN": "中国大陆",
    "HK": "中国香港",
    "TW": "中国台湾",
    "US": "美国",
    "GB": "英国",
    "JP": "日本",
    "KR": "韩国",
    "FR": "法国",
    "DE": "德国",
    "CA": "加拿大",
    "AU": "澳大利亚",
    "NZ": "新西兰",
    "IE": "爱尔兰",
    "ES": "西班牙",
    "IT": "意大利",
    "PT": "葡萄牙",
    "NL": "荷兰",
    "BE": "比利时",
    "CH": "瑞士",
    "AT": "奥地利",
    "SE": "瑞典",
    "NO": "挪威",
    "DK": "丹麦",
    "FI": "芬兰",
    "IS": "冰岛",
    "PL": "波兰",
    "CZ": "捷克",
    "HU": "匈牙利",
    "RO": "罗马尼亚",
    "GR": "希腊",
    "BR": "巴西",
    "MX": "墨西哥",
    "RU": "俄罗斯",
    "IN": "印度",
    "TH": "泰国",
}


def _yaml_token_label(field: str, token: str) -> str:
    excluded = token.startswith("!")
    value = token.lstrip("!").strip()
    if field == "genre_ids":
        label = _YAML_GENRE_LABELS.get(value, value)
        text = f"{label}({value})" if label != value else value
    elif field == "original_language":
        label = _YAML_LANGUAGE_LABELS.get(value.lower(), value)
        text = f"{label}({value})" if label != value else value
    elif field in {"origin_country", "production_countries"}:
        label = _YAML_COUNTRY_LABELS.get(value.upper(), value)
        text = f"{label}({value})" if label != value else value
    else:
        text = value
    return ("排除 " if excluded else "") + text


def _yaml_outline_tokens(field: str, value: object) -> str:
    return "、".join(
        _yaml_token_label(field, token) for token in _yaml_tokens(value)
    )


def analyze_organizer_yaml(kind: str, text: object) -> dict:
    """Validate organizer YAML and return a human-readable outline."""

    normalized_kind = str(kind or "").strip().lower()
    label = "二级分类" if normalized_kind == "category" else "洗版策略"
    source = str(text or "").strip()
    issues: list[dict[str, str]] = []
    sections: list[dict] = []
    summary = ""
    if normalized_kind not in {"category", "wash"}:
        return {
            "ok": False,
            "issues": [{"level": "error", "message": "未知的 YAML 类型"}],
            "summary": "",
            "sections": [],
        }
    if not source:
        return {
            "ok": False,
            "issues": [
                {"level": "error", "message": f"{label} YAML 不能为空"}
            ],
            "summary": f"共 0 条{'规则' if normalized_kind == 'category' else '策略'}",
            "sections": [],
        }
    try:
        if normalized_kind == "category":
            rules = parse_category_yaml(source)
        else:
            rules = parse_wash_yaml(source)
    except ValueError as exc:
        return {
            "ok": False,
            "issues": [{"level": "error", "message": str(exc)}],
            "summary": f"共 0 条{'规则' if normalized_kind == 'category' else '策略'}",
            "sections": [],
        }

    if normalized_kind == "category":
        if not rules:
            issues.append(
                {"level": "warning", "message": "当前没有配置任何二级分类规则"}
            )
        seen_paths: dict[tuple[str, str], int] = {}
        for index, rule in enumerate(rules, start=1):
            key = (str(rule.get("media_type") or ""), str(rule.get("category") or ""))
            if key in seen_paths:
                issues.append(
                    {
                        "level": "warning",
                        "message": f"第 {index} 条与第 {seen_paths[key]} 条分类路径重复：{rule.get('category')}，前面的规则会优先命中",
                    }
                )
            else:
                seen_paths[key] = index
        media_order = ("movie", "tv", "adult")
        media_labels = {"movie": "电影", "tv": "剧集", "adult": "小姐姐"}
        for media_type in media_order:
            type_rules = [rule for rule in rules if rule.get("media_type") == media_type]
            if not type_rules:
                continue
            items = []
            for index, rule in enumerate(type_rules, start=1):
                conditions = rule.get("conditions") or {}
                tags = []
                for field, value in conditions.items():
                    tokens = _yaml_outline_tokens(str(field), value)
                    if not tokens:
                        continue
                    tags.append(
                        f"{_YAML_FIELD_LABELS.get(str(field), str(field))}：{tokens}"
                    )
                if not tags:
                    tags = ["无条件（兜底分类）"]
                items.append(
                    {
                        "index": index,
                        "title": str(rule.get("category") or ""),
                        "tags": tags,
                        "details": [],
                    }
                )
            sections.append(
                {
                    "key": media_type,
                    "title": media_labels.get(media_type, media_type),
                    "subtitle": f"{len(type_rules)} 条规则，从上往下匹配",
                    "items": items,
                }
            )
        summary = f"共 {len(rules)} 条规则"
    else:
        if not rules:
            issues.append({"level": "warning", "message": "当前没有配置任何洗版策略"})
        if not any(
            not str(rule.get("media_type") or "").strip()
            and not (rule.get("categories") or [])
            for rule in rules
        ):
            issues.append(
                {
                    "level": "warning",
                    "message": "未发现不限定媒体类型和分类的兜底策略；未命中条件的文件将不执行洗版",
                }
            )
        try:
            yaml = _load_yaml_module()
            raw_data = yaml.safe_load(source)
            raw_entries: list[tuple[str, object]] = []
            if isinstance(raw_data, list):
                raw_entries = [
                    (str(item.get("name") or f"策略 {index}"), item)
                    for index, item in enumerate(raw_data, start=1)
                    if isinstance(item, dict)
                ]
            elif isinstance(raw_data, dict):
                strategy_keys = {
                    "mode",
                    "prefer",
                    "media_type",
                    "category",
                    "old_version_target",
                    "priority_level",
                    "scope",
                }
                if strategy_keys.intersection(raw_data):
                    raw_entries = [("默认洗版", raw_data)]
                else:
                    raw_entries = [(str(name), body) for name, body in raw_data.items()]
            allowed_keys = {
                "name",
                "mode",
                "prefer",
                "media_type",
                "category",
                "old_version_target",
                "priority_level",
                "scope",
            }
            for name, body in raw_entries:
                if not isinstance(body, dict):
                    continue
                unknown = sorted(str(key) for key in body if str(key) not in allowed_keys)
                if unknown:
                    issues.append(
                        {
                            "level": "warning",
                            "message": f"策略「{name}」包含未识别字段：{', '.join(unknown)}，这些字段不会生效",
                        }
                    )
                prefer = body.get("prefer")
                if isinstance(prefer, dict):
                    unknown_prefer = sorted(
                        str(key)
                        for key in prefer
                        if str(key) not in {"max_pix", "dv", "size"}
                    )
                    if unknown_prefer:
                        issues.append(
                            {
                                "level": "warning",
                                "message": f"策略「{name}」的 prefer 包含未识别字段：{', '.join(unknown_prefer)}，这些字段不会生效",
                            }
                        )
        except Exception:  # noqa: BLE001
            pass
        mode_labels = {
            "replace": "按优先级替换",
            "better": "按画质评分洗版",
            "always": "总是替换",
            "coexist": "多版本共存",
            "skip": "跳过洗版",
            "max_size": "保留最大体积",
            "min_size": "保留最小体积",
        }
        media_labels = {"": "全部", "movie": "电影", "tv": "剧集", "adult": "小姐姐"}
        scope_labels = {"all": "全部版本一起比较", "group": "按分辨率分组比较"}
        target_labels = {"existing": "存在目录", "redundant": "冗余目录"}
        prefer_resolution_labels = {"max": "最高分辨率优先", "1080p": "最高 1080p"}
        prefer_dv_labels = {"prefer": "优先杜比视界", "any": "不限制", "avoid": "避开杜比视界"}
        prefer_size_labels = {"small": "体积小优先", "large": "体积大优先", "any": "不限制"}
        items = []
        for index, strategy in enumerate(rules, start=1):
            mode = str(strategy.get("mode") or "")
            tags = [
                f"模式：{mode_labels.get(mode, mode or '按画质评分洗版')}",
                f"适用：{media_labels.get(str(strategy.get('media_type') or ''), str(strategy.get('media_type') or '全部'))}",
            ]
            categories = strategy.get("categories") or []
            if categories:
                tags.append(f"指定分类：{'、'.join(str(item) for item in categories)}")
            scope = str(strategy.get("scope") or "all")
            tags.append(f"范围：{scope_labels.get(scope, scope)}")
            loser = str(strategy.get("loser_dir") or "existing")
            tags.append(f"落选版本：{target_labels.get(loser, loser)}")
            details = []
            levels = strategy.get("priority_level") or []
            for level_index, level_rule in enumerate(levels, start=1):
                conditions = [
                    f"{_YAML_FIELD_LABELS.get(str(field), str(field))}：{_yaml_outline_tokens(str(field), condition)}"
                    for field, condition in level_rule.items()
                ]
                details.append(f"优先级 {level_index}：{' 且 '.join(conditions)}")
            if levels:
                details.append("同一优先级中多个字段需同时满足；同一字段多个值任选其一；值前 ! 表示排除")
            elif mode == "better":
                details.append("未设置 priority_level，使用内置清晰度、片源、编码和体积评分")
            prefer_parts = [
                f"分辨率：{prefer_resolution_labels.get(str(strategy.get('prefer_resolution') or 'max'), str(strategy.get('prefer_resolution') or ''))}",
                f"杜比视界：{prefer_dv_labels.get(str(strategy.get('prefer_dv') or 'prefer'), str(strategy.get('prefer_dv') or ''))}",
                f"体积：{prefer_size_labels.get(str(strategy.get('tie_size') or 'any'), str(strategy.get('tie_size') or ''))}",
            ]
            details.append("偏好：" + "，".join(prefer_parts))
            items.append(
                {
                    "index": index,
                    "title": str(strategy.get("name") or f"策略 {index}"),
                    "tags": tags,
                    "details": details,
                }
            )
        sections.append(
            {
                "key": "wash",
                "title": "洗版策略",
                "subtitle": f"{len(rules)} 条策略，从上往下匹配",
                "items": items,
            }
        )
        summary = f"共 {len(rules)} 条策略"
    return {
        "ok": not any(issue.get("level") == "error" for issue in issues),
        "issues": issues,
        "summary": summary,
        "sections": sections,
    }


def _priority_token_matches(actual: object, token: str) -> bool:
    token_value = token.strip().lower()
    if isinstance(actual, (list, tuple, set)):
        actual_value = " ".join(str(value) for value in actual if str(value).strip()).strip().lower()
    else:
        actual_value = str(actual or "").strip().lower()
    if not token_value or not actual_value:
        return False
    aliases = {
        "4k": "2160p",
        "2160": "2160p",
        "1080": "1080p",
        "720": "720p",
        "480": "480p",
        "blu-ray": "bluray",
        "webdl": "web-dl",
    }
    token_value = aliases.get(token_value, token_value)
    actual_value = actual_value.replace("blu-ray", "bluray").replace("webdl", "web-dl")
    return token_value in actual_value


def _priority_condition_matches(actual: object, condition: str) -> bool:
    positives: list[str] = []
    negatives: list[str] = []
    for raw_token in str(condition or "").split(","):
        token = raw_token.strip()
        if not token:
            continue
        if token.startswith("!"):
            negative = token[1:].strip()
            if negative:
                negatives.append(negative)
        else:
            positives.append(token)
    if any(_priority_token_matches(actual, token) for token in negatives):
        return False
    if positives and not any(
        _priority_token_matches(actual, token) for token in positives
    ):
        return False
    return bool(positives or negatives)


def _priority_rule_matches(rule: dict[str, str], values: dict[str, Any]) -> bool:
    return all(
        _priority_condition_matches(values.get(field), condition)
        for field, condition in rule.items()
    )


def _wash_priority_rank(wash: dict, metadata: dict) -> int:
    levels = wash.get("priority_level") or []
    if not levels:
        return 0
    values = _rename_values(metadata)
    raw_en_title = str(metadata.get("en_title") or "").strip()
    if raw_en_title:
        values["en_title"] = raw_en_title
    for key in WASH_PRIORITY_META_FIELDS:
        value = metadata.get(key)
        if value not in (None, "", []):
            values[key] = value
    total = len(levels)
    for index, rule in enumerate(levels):
        if _priority_rule_matches(rule, values):
            return total - index
    return 0


def _wash_group_key(metadata: dict) -> str:
    values = _rename_values(metadata)
    return str(values.get("resolution") or "unknown").strip().lower() or "unknown"


def _wash_candidate_key(filename: str, size: int, wash: dict) -> tuple:
    metadata = parse_media_filename(filename)
    rank = _wash_priority_rank(wash, metadata)
    score, _ = _quality_score(filename, wash)
    mode = wash.get("mode") or "better"
    if wash.get("priority_level"):
        if mode == "min_size":
            return (rank, -int(size), score)
        if mode == "max_size":
            return (rank, int(size), score)
        return (rank, score, int(size))
    if mode == "min_size":
        return (0, -int(size), score)
    if mode == "max_size":
        return (0, int(size), score)
    return (score, int(size), 0)


def _select_wash_strategy(
    strategies: list[dict], metadata: dict, category: str
) -> dict:
    media_type = metadata.get("media_type") or "movie"
    segments = {part.strip() for part in str(category or "").split("/") if part.strip()}
    eligible: list[dict] = []
    for strategy in strategies:
        if strategy.get("media_type") and strategy["media_type"] != media_type:
            continue
        wanted = strategy.get("categories") or []
        if wanted and not any(
            category == item
            or category.startswith(item + "/")
            or item in segments
            for item in wanted
        ):
            continue
        eligible.append(strategy)
    for strategy in eligible:
        if strategy.get("priority_level") and _wash_priority_rank(strategy, metadata) > 0:
            return strategy
    for strategy in eligible:
        if not strategy.get("priority_level"):
            return strategy
    if eligible:
        return eligible[0]
    for strategy in reversed(strategies):
        if not strategy.get("media_type") and not strategy.get("categories"):
            return strategy
    return _legacy_wash_strategy({})


def merge_organizer_config(current: dict | None, payload: object) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("提交的数据格式有误")
    config = load_organizer_config(current)
    if "directories" in payload:
        update = payload["directories"]
        if not isinstance(update, dict):
            raise ValueError("整理目录配置格式有误")
        section = config["directories"]
        if "storage" in update:
            storage = _clean_text(update["storage"], 16, "整理存储位置")
            if storage not in {"p115", "local"}:
                raise ValueError("整理存储位置选项有误")
            section["storage"] = storage
        if "source_dirs" in update:
            raw_dirs = update["source_dirs"]
            if isinstance(raw_dirs, str):
                source_dirs = raw_dirs.splitlines()
            elif isinstance(raw_dirs, list):
                source_dirs = [str(item) for item in raw_dirs]
            else:
                raise ValueError("来源目录格式有误")
            section["source_dirs"] = list(
                dict.fromkeys(item.strip() for item in source_dirs if item.strip())
            )
        for key, label in (
            ("target_dir", "目标媒体目录"),
            ("existing_dir", "存在目录"),
            ("redundant_dir", "冗余目录"),
        ):
            if key in update:
                value = _clean_text(update[key], 500, label)
                if not value:
                    raise ValueError(f"请填写{label}")
                section[key] = value
        if "strm_output_dir" in update:
            section["strm_output_dir"] = str(update["strm_output_dir"] or "").strip()[:500]
        if "extensions" in update:
            raw = str(update["extensions"] or "").strip()
            if not raw:
                raw = DEFAULT_ORGANIZER_CONFIG["directories"]["extensions"]
            extensions = []
            for item in re.split(r"[,\s，]+", raw):
                token = item.strip().lower()
                if not token:
                    continue
                if not token.startswith("."):
                    token = "." + token
                if not re.fullmatch(r"\.[a-z0-9]{1,10}", token):
                    raise ValueError(f"视频扩展名格式有误：{item}")
                extensions.append(token)
            section["extensions"] = ",".join(dict.fromkeys(extensions))
        if "recursive" in update:
            section["recursive"] = _as_bool(update["recursive"], "递归扫描")
        if "min_video_size_mb" in update:
            try:
                min_size = float(update["min_video_size_mb"] or 0)
            except (TypeError, ValueError) as exc:
                raise ValueError("最小视频大小需填写数字，单位为 MB") from exc
            if min_size < 0 or min_size > 1000000:
                raise ValueError("最小视频大小需在 0 到 1000000 MB 之间")
            section["min_video_size_mb"] = (
                int(min_size) if min_size.is_integer() else min_size
            )
        if "strm_enabled" in update:
            section["strm_enabled"] = _as_bool(update["strm_enabled"], "整理后生成 STRM")
    if "rename" in payload:
        update = payload["rename"]
        if not isinstance(update, dict):
            raise ValueError("重命名规则格式有误")
        for key, label in (
            ("movie_folder", "电影文件夹模板"),
            ("movie_file", "电影文件模板"),
            ("tv_folder", "剧集文件夹模板"),
            ("tv_file", "剧集文件模板"),
            ("adult_folder", "小姐姐文件夹模板"),
            ("adult_file", "小姐姐文件模板"),
        ):
            if key in update:
                config["rename"][key] = _clean_template(
                    update[key],
                    label,
                    allow_slash=key.endswith("_folder"),
                )
    if "category" in payload:
        update = payload["category"]
        if not isinstance(update, dict) or (
            "yaml" not in update and "rules" not in update
        ):
            raise ValueError("二级分类配置格式有误")
        if "yaml" in update:
            yaml_text = str(update["yaml"] or "").strip()
            if yaml_text:
                parse_category_yaml(yaml_text)
            config["category"]["yaml"] = yaml_text
            config["category"]["rules"] = ""
        else:
            rules = str(update["rules"] or "").strip()
            if rules:
                parse_category_rules(rules)
            config["category"]["rules"] = rules
            config["category"]["yaml"] = ""
    if "wash" in payload:
        update = payload["wash"]
        if not isinstance(update, dict):
            raise ValueError("洗版策略格式有误")
        section = config["wash"]
        if "yaml" in update:
            yaml_text = str(update["yaml"] or "").strip()
            if yaml_text:
                parse_wash_yaml(yaml_text)
            section["yaml"] = yaml_text
        if "mode" in update:
            mode = _clean_text(update["mode"], 32, "洗版模式")
            if mode not in {"better", "always", "coexist", "skip"}:
                raise ValueError("洗版模式选项有误")
            section["mode"] = mode
        if "prefer_resolution" in update:
            value = _clean_text(update["prefer_resolution"], 32, "分辨率偏好")
            if value not in {"max", "1080p"}:
                raise ValueError("分辨率偏好选项有误")
            section["prefer_resolution"] = value
        if "tie_size" in update:
            value = _clean_text(update["tie_size"], 32, "同画质体积偏好")
            if value not in {"small", "large", "any"}:
                raise ValueError("同画质体积偏好选项有误")
            section["tie_size"] = value
    if "ai" in payload:
        update = payload["ai"]
        if not isinstance(update, dict):
            raise ValueError("AI 配置格式有误")
        section = config["ai"]
        for key, label, limit in (
            ("api_url", "AI API 地址", 500),
            ("api_key", "AI API 密钥", 512),
            ("model", "AI 模型名称", 256),
        ):
            if key in update:
                section[key] = _clean_text(update[key], limit, label)
        if section["api_url"]:
            try:
                section["api_url"] = normalize_http_url(
                    section["api_url"], "AI API 地址"
                )
            except GenerationError as exc:
                raise ValueError(str(exc)) from exc
        else:
            section["api_url"] = DEFAULT_ORGANIZER_CONFIG["ai"]["api_url"]
        if "mode" in update:
            mode = _clean_text(update["mode"], 16, "AI 使用方式")
            if mode not in {"off", "assist", "force"}:
                raise ValueError("AI 使用方式选项有误")
            section["mode"] = mode
        elif "enabled" in update:
            enabled = _as_bool(update["enabled"], "AI 启用状态")
            section["mode"] = "assist" if enabled else "off"
        if _ai_mode(section) in {"assist", "force"} and not section["model"]:
            raise ValueError("使用 AI 辅助或强制识别时请填写模型名称")
    return config


def _render_template(template: str, values: dict[str, Any]) -> str:
    pattern = re.compile(r"\{([^{}]+)\}")
    call_pattern = re.compile(
        r"\.(upper|lower)\(\)|\.replace\(\s*(['\"])(.*?)\2\s*,\s*(['\"])(.*?)\4\s*\)"
    )

    def render_text(text: str) -> tuple[str, bool]:
        missing = False

        def replace(match: re.Match) -> str:
            nonlocal missing
            expression = match.group(1).strip()
            name_match = re.match(
                r"^([a-zA-Z_][a-zA-Z0-9_]*)(?::0(\d)d)?(.*)$", expression
            )
            if not name_match:
                missing = True
                return match.group(0)
            name = name_match.group(1)
            width = name_match.group(2)
            calls = name_match.group(3) or ""
            if name not in values or values.get(name) in (None, ""):
                missing = True
            value = values.get(name, "")
            if value is None:
                value = ""
            consumed = 0
            for call in call_pattern.finditer(calls):
                if call.start() != consumed:
                    break
                consumed = call.end()
                if call.group(1) == "upper":
                    value = str(value).upper()
                elif call.group(1) == "lower":
                    value = str(value).lower()
                else:
                    value = str(value).replace(call.group(3), call.group(5))
            if calls and consumed != len(calls):
                missing = True
                return match.group(0)
            if width and str(value).isdigit():
                return f"{int(value):0{int(width)}d}"
            return str(value)

        return pattern.sub(replace, text), missing

    rendered = str(template or "")
    # <...> 是可选块：块内任一变量为空时，整块省略。逐层处理最内层块。
    while True:
        block_match = re.search(r"<([^<>]*)>", rendered)
        if not block_match:
            break
        block = block_match.group(1)
        rendered_block, missing = render_text(block)
        keep = "{" in block and not missing and "{" not in rendered_block
        rendered = (
            rendered[: block_match.start()]
            + (rendered_block if keep else "")
            + rendered[block_match.end() :]
        )
    rendered, _ = render_text(rendered)
    # [[...]] 用来转义需要在最终文件名中保留的花括号。
    rendered = rendered.replace("[[", "{").replace("]]", "}")
    rendered = re.sub(r"\(\s*\)|\[\s*\]", "", rendered)
    rendered = re.sub(r"-?\(\s*tmdb\s*=\s*\)", "", rendered)
    rendered = re.sub(r"\s*/\s*", "/", rendered)
    rendered = re.sub(r"[ \t]+", " ", rendered)
    while ".." in rendered:
        rendered = rendered.replace("..", ".")
    while "--" in rendered:
        rendered = rendered.replace("--", "-")
    parts = [part.strip().strip(" ._-") for part in rendered.split("/")]
    return "/".join(part for part in parts if part)


def _safe_target(target_root: Path, category: str, folder: str, filename: str) -> Path:
    folder_parts = [part.strip() for part in folder.replace("\\", "/").split("/") if part.strip()]
    if any(part in {".", ".."} for part in folder_parts):
        raise OrganizerError("整理后的目录包含非法路径")
    category_parts = [part for part in category.split("/") if part]
    if any(part in {".", ".."} for part in category_parts):
        raise OrganizerError("二级分类包含非法路径")
    return target_root.joinpath(*category_parts, *folder_parts, filename)


def _quality_info(stem: str) -> dict:
    lowered = stem.lower()
    resolution = ""
    for candidate, normalized in (
        ("2160p", "2160"),
        ("4k", "2160"),
        ("1080p", "1080"),
        ("720p", "720"),
        ("480p", "480"),
    ):
        if candidate in lowered:
            resolution = normalized
            break
    source = ""
    for candidate, normalized in (
        ("remux", "remux"),
        ("blu-ray", "bluray"),
        ("bluray", "bluray"),
        ("web-dl", "web-dl"),
        ("webdl", "web-dl"),
        ("webrip", "webrip"),
        ("hdtv", "hdtv"),
        ("dvdrip", "dvdrip"),
        ("cam", "cam"),
    ):
        if candidate in lowered:
            source = normalized
            break
    codec = ""
    for candidate, normalized in (
        ("x265", "x265"),
        ("h265", "H265"),
        ("hevc", "HEVC"),
        ("x264", "x264"),
        ("h264", "H264"),
        ("avc", "AVC"),
        ("av1", "AV1"),
    ):
        if candidate in lowered:
            codec = normalized
            break
    dv = bool(re.search(r"(?:^|[ ._-])(?:dv|dovi|dolby[ ._-]?vision)(?:[ ._-]|$)", lowered))
    hdr = bool(re.search(r"(?:^|[ ._-])(?:hdr10?|hdr)(?:[ ._-]|$)", lowered))
    audio = ""
    for pattern, label in (
        (r"(?i)truehd(?:[ ._-]?7[ ._-]?1)?", "TrueHD.7.1"),
        (r"(?i)dts[ ._-]?hd(?:[ ._-]?ma)?(?:[ ._-]?7[ ._-]?1)?", "DTS-HD.MA.7.1"),
        (r"(?i)dts(?:[ ._-]?5[ ._-]?1)?", "DTS"),
        (r"(?i)eac3", "EAC3"),
        (r"(?i)ac3", "AC3"),
        (r"(?i)aac", "AAC"),
    ):
        if re.search(pattern, stem):
            audio = label
            break
    fps_match = re.search(r"(?i)(\d{2,3})\s*fps", stem)
    fps = f"{fps_match.group(1)}FPS" if fps_match else ""
    group_match = re.search(r"-([a-z0-9]+)$", stem.strip(), flags=re.I)
    group = ""
    if group_match:
        before_group = stem[: group_match.start()].lower()
        if not before_group.endswith(("web", "blu", "dts", "truehd", "ddp")):
            group = group_match.group(1)
    return {
        "resolution": resolution,
        "source": source,
        "codec": codec,
        "group": group,
        "dv": dv,
        "hdr": hdr,
        "audio": audio,
        "fps": fps,
        "resource_version": "IMAX" if "imax" in lowered else "",
    }


def _clean_title(text: str) -> str:
    cleaned = re.sub(
        r"(?i)\b(?:2160p|1080p|720p|480p|4k|remux|blu-?ray|web-?dl|webrip|hdtv|dvdrip|x264|x265|h264|h265|hevc|avc|av1|hdr10?|dv|dovi|atmos|truehd|dts|aac|remux)\b",
        " ",
        text,
    )
    cleaned = re.sub(r"[\[\]\(\)\{\}]", " ", cleaned)
    cleaned = cleaned.replace(".", " ").replace("_", " ")
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -_.")
    return cleaned or "未识别"


ADULT_CODE_PREFIXES = {
    "ABP", "ABW", "ADN", "AGAV", "ATID", "BF", "CAWD", "DASD", "DASS",
    "DSVR", "EBOD", "EBWH", "FNS", "FSDSS", "GACHINCO", "GANA", "HEYZO",
    "HMN", "HODV", "IPX", "IPZZ", "JUFE", "JUL", "KAWD", "KIN8", "KIWVR",
    "LUXU", "MESUB", "MEYD", "MIAA", "MIAB", "MIDA", "MIDE", "MIUM", "MKMP",
    "MMGH", "MMUS", "NAO", "NDRA", "NSFS", "PACOPACOMAMA", "PRED", "REAL",
    "REBD", "ROE", "ROYD", "RVH", "SAVR", "SIMM", "SIRO", "SIVR", "SNIS",
    "SONE", "SSIS", "SSNI", "STARS", "START", "TOKYOHOT", "TPPN", "VRKM",
    "WAAA", "CARIBBEANCOM", "1PONDO",
    "IDPC", "DVAJ", "GARE", "MIZD", "MKN", "NACR", "NKKD", "NSPS", "PMP",
    "SHKD", "SGA", "URE", "VEC", "VEMA", "YMDD",
}
ADULT_CODE_EXCLUDED = {
    "X264", "X265", "H264", "H265", "HEVC", "AVC", "AV1", "AAC", "AC3",
    "EAC3", "DTS", "DDP", "DDP5", "HD", "FHD", "UHD", "HDR", "HDR10", "DV",
    "DOVI", "REMUX", "BLURAY", "WEBRIP", "WEBDL", "HDTV", "DVDRIP", "10BIT",
    "8BIT", "60FPS", "30FPS", "AAC2", "TRUEHD", "ATMOS", "IMAX",
}


def _normalize_adult_code(code: str) -> str:
    raw = re.sub(r"[^A-Z0-9]+", "-", str(code or "").upper()).strip("-")
    parts = raw.split("-")
    if len(parts) >= 2 and parts[-1].isdigit():
        parts[-1] = str(int(parts[-1]))
    return "-".join(parts)


def _find_adult_code(stem: str) -> tuple[str, str, str, int, int] | None:
    fc2 = re.search(
        r"(?i)(?:^|[^a-z0-9])fc2[-_ ]?(?:ppv)?[-_ ]?(\d{5,8})(?![a-z0-9])",
        stem,
    )
    if fc2:
        number = fc2.group(1)
        return f"FC2-PPV-{number}", "FC2", number, fc2.start(), fc2.end()
    for match in re.finditer(
        r"(?i)(?:^|[^a-z0-9])([a-z0-9]{2,10})-(\d{2,6})(?:[a-z]{0,4})?(?![a-z0-9])",
        stem,
    ):
        raw_prefix, number = match.group(1), match.group(2)
        prefix = raw_prefix.upper()
        if prefix in ADULT_CODE_EXCLUDED or not re.search(r"[A-Z]", prefix):
            continue
        if not (
            raw_prefix.isupper()
            or prefix in ADULT_CODE_PREFIXES
            or number.startswith("0")
        ):
            continue
        return f"{prefix}-{number}", prefix, number, match.start(), match.end()
    return None


def _parse_adult_filename(filename: str) -> dict | None:
    original_name = Path(filename).name
    stem = Path(original_name).stem
    found = _find_adult_code(stem)
    if not found:
        return None
    code, studio, number, start, end = found
    rest = stem[:start] + " " + stem[end:]
    rest = re.sub(
        r"(?i)(?:www\.\S+|[\w-]+\.(?:com|net|org|tv|cc|me|xyz|la|info))@?",
        " ",
        rest,
    )
    rest = re.sub(
        r"(?i)(?:中文字幕|中英字幕|中字|字幕|高清|超清|无码|無碼|uncensored|无修正|无水印|leaked)",
        " ",
        rest,
    )
    rest = re.sub(
        r"(?i)(?:^|[\s._-])(?:2160p|1080p|720p|480p|4k|remux|blu-?ray|web-?dl|webrip|hdtv|dvdrip|x264|x265|h264|h265|hevc|avc|av1|hdr(?:10)?|dv|dovi|atmos|truehd|dts|aac|ac3|eac3|ddp?|10bit|8bit|60fps|30fps)(?=$|[\s._-])",
        " ",
        rest,
    )
    rest = re.sub(r"[\[\]【】()（）{}<>《》]", " ", rest)
    rest = re.sub(r"[._]+", " ", rest)
    title = re.sub(r"\s+", " ", rest).strip(" -_.")
    if len(title) < 2:
        title = code
    year_match = re.search(r"(?<!\d)((?:19|20)\d{2})(?!\d)", title)
    year = int(year_match.group(1)) if year_match else None
    info = _quality_info(stem)
    censored_text = f"{title} {rest}".lower()
    is_uncensored = any(
        marker in censored_text
        for marker in ("无码", "無碼", "uncensored", "无修正", "無修正")
    ) or code.startswith("FC2-")
    return {
        "title": title[:200],
        "year": year,
        "media_type": "adult",
        "season": None,
        "episode": None,
        "code": code,
        "studio": studio,
        "number": number,
        "adult_censored": "无码" if is_uncensored else "有码",
        "resolution": info["resolution"],
        "source": info["source"],
        "codec": info["codec"],
        "group": info["group"],
        "dv": info["dv"],
        "hdr": info["hdr"],
        "audio": info["audio"],
        "fps": info["fps"],
        "resource_version": info["resource_version"],
        "original_name": stem,
        "ext": Path(original_name).suffix,
        "genres": [],
        "original_language": "",
        "origin_country": [],
        "tmdb_id": "",
    }


def parse_media_filename(filename: str) -> dict:
    original_name = Path(filename).name
    stem = Path(original_name).stem
    lowered = stem
    tv_match: re.Match | None = None
    season = 1
    episode: int | None = None
    for pattern, kind in (
        (r"(?i)(?:^|[ ._-])S(\d{1,2})[ ._-]?E(\d{1,3})(?:[ ._-]|$)", "se"),
        (r"(?i)(?:^|[ ._-])(\d{1,2})x(\d{1,3})(?:[ ._-]|$)", "x"),
        (r"第\s*(\d{1,2})\s*季.*?第\s*(\d{1,3})\s*集", "cn"),
        (r"(?i)(?:^|[ ._-])EP?(\d{1,3})(?:[ ._-]|$)", "ep"),
    ):
        tv_match = re.search(pattern, stem)
        if tv_match:
            if kind == "ep":
                season = 1
                episode = int(tv_match.group(1))
            else:
                season = int(tv_match.group(1))
                episode = int(tv_match.group(2))
            break
    if not tv_match:
        adult = _parse_adult_filename(original_name)
        if adult:
            return adult
    media_type = "tv" if tv_match else "movie"
    if tv_match:
        prefix = stem[: tv_match.start()]
    else:
        prefix = stem
    year_matches = list(
        re.finditer(r"(?<!\d)((?:19|20)\d{2})(?!\d)", prefix)
    )
    year: int | None = None
    title_text = prefix
    if year_matches:
        last = year_matches[-1]
        year = int(last.group(1))
        title_text = prefix[: last.start()]
    elif not tv_match:
        quality_at = re.search(
            r"(?i)(?:[ ._-])(2160p|1080p|720p|480p|4k|remux|blu-?ray|web-?dl|webrip|hdtv|dvdrip)",
            prefix,
        )
        if quality_at:
            title_text = prefix[: quality_at.start()]
    title = _clean_title(title_text)
    info = _quality_info(stem)
    return {
        "title": title,
        "year": year,
        "media_type": media_type,
        "season": season if media_type == "tv" else None,
        "episode": episode,
        "resolution": info["resolution"],
        "source": info["source"],
        "codec": info["codec"],
        "group": info["group"],
        "dv": info["dv"],
        "hdr": info["hdr"],
        "audio": info["audio"],
        "fps": info["fps"],
        "resource_version": info["resource_version"],
        "original_name": stem,
        "ext": Path(original_name).suffix,
        "genres": [],
        "original_language": "",
        "origin_country": [],
        "tmdb_id": "",
    }


def _first_letter(title: object) -> str:
    text = str(title or "").strip()
    if not text:
        return ""
    try:
        from pypinyin import lazy_pinyin

        for part in lazy_pinyin(text):
            for char in str(part):
                if char.isascii() and char.isalpha():
                    return char.upper()
    except Exception:  # noqa: BLE001 - fall back to a plain ASCII initial
        pass
    for char in text:
        if char.isascii() and char.isalpha():
            return char.upper()
    return "#"


def _rename_values(metadata: dict) -> dict[str, Any]:
    resolution = str(metadata.get("resolution") or "")
    source_key = str(metadata.get("source") or "")
    source_display = {
        "bluray": "BluRay",
        "web-dl": "WEB-DL",
        "webrip": "WEBRip",
        "remux": "REMUX",
        "hdtv": "HDTV",
        "dvdrip": "DVDRip",
        "cam": "CAM",
    }.get(source_key, source_key)
    effect = " ".join(
        item
        for item in (
            "DV" if metadata.get("dv") else "",
            "HDR" if metadata.get("hdr") else "",
        )
        if item
    )
    season = metadata.get("season")
    episode = metadata.get("episode")
    season_episode = ""
    if str(season or "").isdigit() and str(episode or "").isdigit():
        season_episode = f"S{int(season):02d}E{int(episode):02d}"
    title_value = metadata.get("title") or ""
    if (
        metadata.get("media_type") == "adult"
        and _normalize_adult_code(str(title_value))
        == _normalize_adult_code(str(metadata.get("code") or ""))
    ):
        title_value = ""
    en_title_value = str(metadata.get("en_title") or "")
    if re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", en_title_value.casefold()) == re.sub(
        r"[^0-9a-z\u4e00-\u9fff]+", "", str(title_value).casefold()
    ):
        en_title_value = ""
    return {
        "title": title_value,
        "first_letter": _first_letter(title_value),
        "year": metadata.get("year") or "",
        "season": season or "",
        "episode": episode or "",
        "season_num": season or "",
        "season_episode": season_episode,
        "resolution": resolution,
        "resource_pix": f"{resolution}p" if resolution.isdigit() else resolution,
        "source": source_key,
        "resource_type": source_display,
        "codec": metadata.get("codec") or "",
        "video_encode": metadata.get("codec") or "",
        "audio_encode": metadata.get("audio") or "",
        "group": metadata.get("group") or "",
        "resource_source": metadata.get("group") or "",
        "resource_team": metadata.get("group") or "",
        "resource_effect": effect,
        "resource_version": metadata.get("resource_version") or "",
        "fps": metadata.get("fps") or "",
        "tmdb_id": metadata.get("tmdb_id") or "",
        "code": metadata.get("code") or "",
        "studio": metadata.get("studio") or "",
        "number": metadata.get("number") or "",
        "actress": metadata.get("actress") or "",
        "original_name": metadata.get("original_name") or "",
        "ext": metadata.get("ext") or "",
        "en_title": en_title_value,
    }


def _request_json(
    request: urllib.request.Request,
    *,
    proxy: str = "",
    label: str = "",
    timeout: float = 20,
) -> dict:
    try:
        return notifications._request_json(
            request, proxy=proxy, label=label, timeout=timeout
        )
    except notifications.NotificationError as exc:
        raise OrganizerError(str(exc)) from exc


def _adult_code_compact(code: object) -> str:
    return re.sub(r"[^A-Z0-9]+", "", _normalize_adult_code(str(code or "")))


def _metatube_lookup(metadata: dict, settings: dict, proxy: str) -> dict:
    """Optional MetaTube server enrichment by normalized JAV code; failures keep filename metadata."""
    code = str(metadata.get("code") or "").strip()
    server = str(settings.get("metatube_server") or "").strip().rstrip("/")
    if not code or not server:
        return {}
    if server.lower().endswith("/v1"):
        server = server[:-3].rstrip("/")
    token = str(settings.get("metatube_token") or "").strip()
    headers = {"Accept": "application/json", "User-Agent": "Strmbank"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    search_request = urllib.request.Request(
        f"{server}/v1/movies/search?{urllib.parse.urlencode({'q': code, 'fallback': 'true'})}",
        headers=headers,
    )
    try:
        payload = _request_json(
            search_request, proxy=proxy, label="MetaTube 搜索", timeout=15
        )
    except Exception:  # noqa: BLE001 - optional metadata, filename result is retained
        return {}
    items = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(items, list):
        return {}
    target = _adult_code_compact(code)
    target_keys = {target}
    normalized_code = _normalize_adult_code(code)
    code_parts = normalized_code.split("-")
    if len(code_parts) >= 2:
        tail_match = re.match(r"(\d+)([A-Z]*)$", "".join(code_parts[1:]))
        if tail_match:
            number_value = str(int(tail_match.group(1)))
            target_keys.add(code_parts[0] + number_value + tail_match.group(2))
            target_keys.add(code_parts[0] + number_value)
    chosen = None
    for item in items:
        if not isinstance(item, dict):
            continue
        number = _adult_code_compact(str(item.get("number") or ""))
        number_keys = {number}
        number_match = re.match(r"([A-Z]+)(\d+)([A-Z]*)$", number)
        if number_match:
            number_value = str(int(number_match.group(2)))
            number_keys.add(number_match.group(1) + number_value + number_match.group(3))
            number_keys.add(number_match.group(1) + number_value)
        if number_keys.intersection(target_keys):
            chosen = item
            break
        if chosen is None and target and (
            any(key in number for key in target_keys)
            or (number and any(number in key for key in target_keys))
            or target in _adult_code_compact(str(item.get("title") or ""))
        ):
            chosen = item
    if not chosen:
        return {}
    detail = chosen
    provider = str(chosen.get("provider") or "").strip()
    movie_id = str(chosen.get("id") or "").strip()
    if provider and movie_id:
        detail_request = urllib.request.Request(
            f"{server}/v1/movies/{urllib.parse.quote(provider, safe='')}/{urllib.parse.quote(movie_id, safe='')}",
            headers=headers,
        )
        try:
            detail_payload = _request_json(
                detail_request, proxy=proxy, label="MetaTube 详情", timeout=15
            )
            if isinstance(detail_payload, dict) and isinstance(detail_payload.get("data"), dict):
                detail = detail_payload["data"]
        except Exception:  # noqa: BLE001 - search result is still useful
            detail = chosen
    result: dict[str, Any] = {}
    title = str(detail.get("title") or chosen.get("title") or "").strip()
    if title:
        result["title"] = title
    date_text = str(detail.get("release_date") or chosen.get("release_date") or "").strip()
    year_match = re.match(r"(\d{4})", date_text)
    if year_match:
        result["year"] = int(year_match.group(1))
        result["release_date"] = date_text
    actors = detail.get("actors") or chosen.get("actors") or []
    if isinstance(actors, list):
        performers = [str(item).strip() for item in actors if str(item).strip()]
        if performers:
            result["performers"] = performers
            result["actress"] = " ".join(performers)
    maker = str(detail.get("maker") or "").strip()
    label = str(detail.get("label") or "").strip()
    if maker or label:
        result["studio"] = maker or label
    genres = detail.get("genres") or chosen.get("genres") or []
    raw_tags = detail.get("tags") or chosen.get("tags") or []
    all_tags: list[str] = []
    for source_values in (genres, raw_tags):
        if isinstance(source_values, list):
            for item in source_values:
                text_value = str(item).strip()
                if text_value and text_value not in all_tags:
                    all_tags.append(text_value)
    if all_tags:
        result["genres"] = all_tags
        result["tags"] = all_tags
    series = str(detail.get("series") or "").strip()
    if series:
        result["series"] = series
    censored_text = " ".join(
        [title, series, maker, label, *all_tags]
    ).lower()
    result["adult_censored"] = (
        "无码"
        if any(
            marker in censored_text
            for marker in ("无码", "無碼", "uncensored", "无修正", "無修正")
        )
        else "有码"
    )
    for cover_key in ("cover_url", "big_cover_url", "poster_url", "thumb_url", "big_thumb_url", "cover", "thumb", "image"):
        cover_value = detail.get(cover_key) or chosen.get(cover_key)
        if isinstance(cover_value, str) and cover_value.strip():
            cover_text = cover_value.strip()
            if cover_text.startswith("//"):
                cover_text = "https:" + cover_text
            elif cover_text.startswith("/"):
                cover_text = server + cover_text
            result["poster_url"] = cover_text
            break
    if provider:
        result["meta_provider"] = provider
    if movie_id:
        result["meta_id"] = movie_id
    return result


def search_metatube(query: str, settings: dict, proxy: str = "") -> list[dict]:
    """Search MetaTube by code, performer, studio or free-text keyword."""
    text = str(query or "").strip()
    if not text:
        return []
    server = str(settings.get("metatube_server") or "").strip().rstrip("/")
    if not server:
        raise OrganizerError("请先在核心设置中配置 MetaTube 服务地址")
    if server.lower().endswith("/v1"):
        server = server[:-3].rstrip("/")
    token = str(settings.get("metatube_token") or "").strip()
    headers = {"Accept": "application/json", "User-Agent": "Strmbank"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(
        f"{server}/v1/movies/search?{urllib.parse.urlencode({'q': text, 'fallback': 'true'})}",
        headers=headers,
    )
    payload = _request_json(
        request,
        proxy=proxy,
        label="MetaTube 搜索",
        timeout=20,
    )
    raw_items = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(raw_items, list):
        return []
    raw_items = [item for item in raw_items if isinstance(item, dict)][:36]

    def enrich(item: dict) -> dict:
        provider = str(item.get("provider") or "").strip()
        movie_id = str(item.get("id") or "").strip()
        if not provider or not movie_id:
            return item
        try:
            detail_request = urllib.request.Request(
                f"{server}/v1/movies/{urllib.parse.quote(provider, safe='')}/{urllib.parse.quote(movie_id, safe='')}",
                headers=headers,
            )
            detail_payload = _request_json(
                detail_request,
                proxy=proxy,
                label="MetaTube 详情",
                timeout=12,
            )
            detail = detail_payload.get("data") if isinstance(detail_payload, dict) else None
            if isinstance(detail, dict):
                merged = dict(item)
                merged.update({key: value for key, value in detail.items() if value not in (None, "", [])})
                return merged
        except Exception:  # noqa: BLE001 - search result remains usable without detail
            pass
        return item

    with ThreadPoolExecutor(max_workers=6) as pool:
        enriched_items = list(pool.map(enrich, raw_items))
    results: list[dict] = []
    seen: set[str] = set()
    for item in enriched_items:
        if not isinstance(item, dict):
            continue
        code = _normalize_adult_code(
            str(item.get("number") or item.get("code") or "")
        )
        title = str(item.get("title") or "").strip()
        if not code:
            continue
        key = code.upper()
        if key in seen:
            continue
        seen.add(key)
        actors = item.get("actors") or []
        if not isinstance(actors, list):
            actors = []
        performers = [str(actor).strip() for actor in actors if str(actor).strip()]
        studio = str(item.get("maker") or item.get("label") or "").strip()
        cover = ""
        for cover_key in ("cover_url", "big_cover_url", "thumb_url", "big_thumb_url", "poster_url", "cover", "thumb", "image", "img"):
            value = item.get(cover_key)
            if isinstance(value, str) and value.strip():
                cover = value.strip()
                if cover.startswith("//"):
                    cover = "https:" + cover
                elif cover.startswith("/"):
                    cover = server + cover
                break
        release_date = str(item.get("release_date") or "").strip()
        raw_genres = item.get("genres") or item.get("tags") or []
        genres = (
            [str(value).strip() for value in raw_genres if str(value).strip()]
            if isinstance(raw_genres, list)
            else []
        )
        censored_text = " ".join([title, str(item.get("series") or ""), *genres]).lower()
        adult_censored = "无码" if any(
            marker in censored_text
            for marker in ("无码", "無碼", "uncensored", "无修正", "無修正")
        ) else "有码"
        results.append(
            {
                "code": code,
                "title": title or code,
                "actress": " ".join(performers),
                "studio": studio,
                "release_date": release_date,
                "year": release_date[:4] if release_date[:4].isdigit() else "",
                "poster_url": cover,
                "series": str(item.get("series") or "").strip(),
                "provider": str(item.get("provider") or "").strip(),
                "genres": genres,
                "adult_censored": adult_censored,
                "actresses": performers,
                "score": item.get("score") or 0,
                "director": str(item.get("director") or "").strip(),
            }
        )
    return results


def test_metatube(server: str, token: str = "", proxy: str = "") -> dict:
    base = str(server or "").strip().rstrip("/")
    if not base:
        raise OrganizerError("请填写 MetaTube 服务地址")
    if base.lower().endswith("/v1"):
        base = base[:-3].rstrip("/")
    headers = {"Accept": "application/json", "User-Agent": "Strmbank"}
    token = str(token or "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    effective_proxy = _proxy_for_url(base, proxy)
    identity_verified = False
    version = ""
    probe_errors: list[str] = []
    # Different MetaTube versions expose their identity at /, /healthz or /v1/providers.
    for probe_url in (f"{base}/", f"{base}/healthz", f"{base}/v1/providers"):
        try:
            probe = _request_json(
                urllib.request.Request(probe_url, headers=headers),
                proxy=effective_proxy,
                label="MetaTube 服务",
                timeout=8,
            )
        except Exception as exc:  # noqa: BLE001
            probe_errors.append(_p115_error(exc))
            continue
        if not isinstance(probe, dict):
            probe_errors.append("服务返回内容格式有误")
            continue
        data = probe.get("data")
        if isinstance(data, dict) and str(data.get("app") or "").lower() == "metatube":
            identity_verified = True
            version = str(data.get("version") or "")
            break
        if probe_url.endswith("/healthz") and (probe.get("status") or probe.get("ok")):
            identity_verified = True
            break
        if probe_url.endswith("/v1/providers"):
            identity_verified = True
            break
    try:
        _request_json(
            urllib.request.Request(
                f"{base}/v1/movies/search?{urllib.parse.urlencode({'q': 'SSIS-123', 'fallback': 'true'})}",
                headers=headers,
            ),
            proxy=effective_proxy,
            label="MetaTube 搜索",
            timeout=10,
        )
    except OrganizerError as exc:
        message = str(exc)
        if "HTTP 401" in message or "HTTP 403" in message:
            raise OrganizerError("MetaTube Token 认证失败，请检查 Token") from exc
        if "HTTP 404" not in message:
            raise OrganizerError(f"MetaTube 搜索接口测试失败：{message}") from exc
        if not identity_verified:
            detail = probe_errors[-1] if probe_errors else "搜索接口返回 404"
            raise OrganizerError(
                f"MetaTube 搜索接口返回 404，请检查服务地址是否正确（{detail}）"
            ) from exc
    message = "MetaTube 连接成功"
    if version:
        message += f"（{version}）"
    return {"ok": True, "message": message}


def _tmdb_request(
    path: str,
    params: dict[str, Any],
    settings: dict,
    proxy: str,
) -> dict:
    api_key = str(settings.get("tmdb_api_key") or "").strip()
    if not api_key:
        raise OrganizerError("未配置 TMDB API Key")
    base = str(settings.get("tmdb_base_url") or "https://api.themoviedb.org").rstrip("/")
    if not base.endswith("/3"):
        base += "/3"
    query = dict(params)
    headers = {"Accept": "application/json", "User-Agent": "Strmbank"}
    if api_key.startswith("eyJ"):
        headers["Authorization"] = f"Bearer {api_key}"
    else:
        query["api_key"] = api_key
    request = urllib.request.Request(
        f"{base}{path}?{urllib.parse.urlencode(query)}",
        headers=headers,
        method="GET",
    )
    return _request_json(request, proxy=proxy, label="TMDB")


def _tmdb_genres(
    media_type: str, settings: dict, proxy: str, cache: dict
) -> dict[int, str]:
    if media_type in cache:
        return cache[media_type]
    try:
        data = _tmdb_request(
            f"/genre/{media_type}/list",
            {"language": settings.get("tmdb_language") or "zh-CN"},
            settings,
            proxy,
        )
        mapping = {
            int(item.get("id")): str(item.get("name") or "")
            for item in data.get("genres") or []
            if isinstance(item, dict) and item.get("id") is not None
        }
    except OrganizerError:
        mapping = {}
    cache[media_type] = mapping
    return mapping


def _normalize_title_key(value: object) -> str:
    return re.sub(
        r"[^0-9a-z\u4e00-\u9fff]+",
        "",
        str(value or "").casefold(),
    )


def _tmdb_result_score(
    query: str,
    parsed_year: object,
    result: dict,
    media_type: str,
) -> float | None:
    query_key = _normalize_title_key(query)
    if not query_key:
        return None
    titles = (
        result.get("title"),
        result.get("original_title"),
    ) if media_type == "movie" else (
        result.get("name"),
        result.get("original_name"),
    )
    title_score = 0.0
    for title in titles:
        title_key = _normalize_title_key(title)
        if not title_key:
            continue
        if title_key == query_key:
            title_score = max(title_score, 100.0)
        elif title_key in query_key or query_key in title_key:
            title_score = max(title_score, 65.0)
    if title_score <= 0:
        return None
    score = title_score
    date_key = "release_date" if media_type == "movie" else "first_air_date"
    result_year_text = str(result.get(date_key) or "")
    result_year = (
        int(result_year_text[:4])
        if result_year_text[:4].isdigit()
        else 0
    )
    try:
        wanted_year = int(parsed_year) if parsed_year else 0
    except (TypeError, ValueError):
        wanted_year = 0
    if wanted_year and result_year:
        difference = abs(result_year - wanted_year)
        if difference == 0:
            score += 50.0
        elif difference <= 1:
            score += 20.0
        else:
            score -= min(60.0, difference * 10.0)
    if re.search(r"[\u4e00-\u9fff]", str(query or "")) and str(
        result.get("original_language") or ""
    ).lower() in {"zh", "cn", "bo"}:
        score += 15.0
    try:
        score += min(5.0, float(result.get("popularity") or 0) / 20.0)
    except (TypeError, ValueError):
        pass
    return score


def _tmdb_lookup(
    parsed: dict,
    settings: dict,
    proxy: str,
    genre_cache: dict,
) -> dict | None:
    if not str(settings.get("tmdb_api_key") or "").strip():
        return None
    query = str(parsed.get("title") or "").strip()
    if not query or query == "未识别":
        return None
    media_type = parsed.get("media_type") if parsed.get("media_type") in {"movie", "tv"} else "movie"
    endpoint = "/search/tv" if media_type == "tv" else "/search/movie"
    language = settings.get("tmdb_language") or "zh-CN"
    attempts = []
    if parsed.get("year"):
        attempts.append(parsed["year"])
    attempts.append(None)

    def search_language(search_language: str) -> list[tuple[dict, str]]:
        found: list[tuple[dict, str]] = []
        seen_ids: set[str] = set()
        for year in attempts:
            params: dict[str, Any] = {
                "query": query,
                "language": search_language,
                "include_adult": "false",
            }
            if year:
                params["first_air_date_year" if media_type == "tv" else "year"] = year
            try:
                data = _tmdb_request(endpoint, params, settings, proxy)
            except OrganizerError:
                return []
            results = data.get("results") or []
            if not isinstance(results, list):
                continue
            for candidate in results:
                if not isinstance(candidate, dict):
                    continue
                candidate_id = str(candidate.get("id") or "")
                if candidate_id and candidate_id in seen_ids:
                    continue
                if candidate_id:
                    seen_ids.add(candidate_id)
                found.append((candidate, search_language))
        return found

    def score_items(items: list[tuple[dict, str]]) -> list[tuple[float, dict, str]]:
        scored_items: list[tuple[float, dict, str]] = []
        for candidate, search_language in items:
            score = _tmdb_result_score(
                query, parsed.get("year"), candidate, media_type
            )
            if score is not None:
                scored_items.append((score, candidate, search_language))
        return scored_items

    primary_items = search_language(language)
    scored = score_items(primary_items)
    strong_primary = any(score >= 140.0 for score, _, _ in scored)
    if not strong_primary and language.lower() != "en-us":
        alias_items = search_language("en-US")
        scored.extend(score_items(alias_items))
    if not scored:
        return None
    scored.sort(key=lambda item: item[0], reverse=True)
    _, result, chosen_language = scored[0]
    if chosen_language.lower() != language.lower() and result.get("id"):
        try:
            detail = _tmdb_request(
                f"/{media_type}/{result['id']}",
                {"language": language},
                settings,
                proxy,
            )
            if isinstance(detail, dict):
                result = detail
        except OrganizerError:
            pass
    genres_map = _tmdb_genres(media_type, settings, proxy, genre_cache)
    result_genres = result.get("genres")
    if isinstance(result_genres, list) and result_genres:
        genres = [
            str(item.get("name") or "")
            for item in result_genres
            if isinstance(item, dict) and str(item.get("name") or "")
        ]
        genre_ids = [
            int(item.get("id"))
            for item in result_genres
            if isinstance(item, dict) and str(item.get("id") or "").isdigit()
        ]
    else:
        genre_ids = [
            int(genre_id)
            for genre_id in result.get("genre_ids") or []
            if str(genre_id).isdigit()
        ]
        genres = [genres_map.get(genre_id, "") for genre_id in genre_ids]
    year_value = (
        result.get("release_date")
        if media_type == "movie"
        else result.get("first_air_date")
    )
    year_text = str(year_value or "")
    year = int(year_text[:4]) if year_text[:4].isdigit() else parsed.get("year")
    return {
        "title": result.get("title" if media_type == "movie" else "name")
        or result.get("original_title" if media_type == "movie" else "original_name")
        or parsed.get("title"),
        "year": year,
        "media_type": media_type,
        "genres": [genre for genre in genres if genre],
        "genre_ids": genre_ids,
        "original_language": str(result.get("original_language") or "").lower(),
        "origin_country": [
            str(country).upper()
            for country in result.get("origin_country") or []
            if country
        ],
        "production_countries": [
            str(
                item.get("iso_3166_1")
                if isinstance(item, dict)
                else item
            ).upper()
            for item in result.get("production_countries") or []
            if item
        ],
        "en_title": str(
            result.get("original_title" if media_type == "movie" else "original_name")
            or ""
        ),
        "tmdb_id": str(result.get("id") or ""),
    }


def _ai_endpoint(api_url: str) -> str:
    base = str(api_url or "").strip().rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    return base + "/chat/completions"


def _proxy_for_url(url: str, proxy: str) -> str:
    if not proxy:
        return ""
    try:
        host = urllib.parse.urlsplit(url).hostname or ""
        if host in {"localhost", "host.docker.internal"}:
            return ""
        address = ipaddress.ip_address(host)
        if address.is_private or address.is_loopback or address.is_link_local:
            return ""
    except ValueError:
        pass
    return proxy


def test_ai(config: dict, proxy: str = "") -> dict:
    if not isinstance(config, dict):
        raise OrganizerError("AI 配置格式有误")
    api_url = str(config.get("api_url") or "").strip()
    model = str(config.get("model") or "").strip()
    if not api_url or not model:
        raise OrganizerError("请填写 AI API 地址和模型名称")
    headers = {"Accept": "application/json", "Content-Type": "application/json", "User-Agent": "Strmbank"}
    key = str(config.get("api_key") or "").strip()
    if key:
        headers["Authorization"] = f"Bearer {key}"
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": "请只回复 OK"}],
        "temperature": 0,
        "max_tokens": 16,
    }
    try:
        request = urllib.request.Request(
            _ai_endpoint(api_url),
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        data = _request_json(
            request,
            proxy=_proxy_for_url(api_url, proxy),
            label="AI 接口",
            timeout=30,
        )
    except OrganizerError:
        raise
    if not isinstance(data.get("choices"), list):
        raise OrganizerError("AI 接口返回内容格式有误")
    return {"ok": True, "message": "AI 接口连接成功"}


def _ai_identify(parsed: dict, config: dict, proxy: str = "") -> dict | None:
    if _ai_mode(config) not in {"assist", "force"}:
        return None
    api_url = str(config.get("api_url") or "").strip()
    model = str(config.get("model") or "").strip()
    if not api_url or not model:
        return None
    headers = {"Accept": "application/json", "Content-Type": "application/json", "User-Agent": "Strmbank"}
    key = str(config.get("api_key") or "").strip()
    if key:
        headers["Authorization"] = f"Bearer {key}"
    prompt = (
        "你是影视文件整理助手。根据文件名识别影视作品，只返回一个 JSON 对象，不要 Markdown：\n"
        '{"title":"片名","year":2008,"media_type":"movie","season":null,"episode":null,'
        '"genres":["类型"],"original_language":"zh"}\n'
        "规则：media_type 只能是 movie 或 tv；电视剧填写 season 和 episode，电影填 null；"
        "genres 使用中文类型名，例如 动画、科幻、动作；年份和类型不确定时填 null 或空数组。\n"
        f"文件名：{parsed.get('original_name', '')}"
    )
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.1,
        "max_tokens": 500,
    }
    try:
        request = urllib.request.Request(
            _ai_endpoint(api_url),
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        data = _request_json(
            request,
            proxy=_proxy_for_url(api_url, proxy),
            label="AI 接口",
            timeout=35,
        )
        content = data["choices"][0]["message"]["content"]
    except Exception as exc:  # noqa: BLE001
        logger.warning("AI 识别请求失败：%s", _p115_error(exc))
        return None
    text = str(content or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I | re.S).strip()
    match = re.search(r"\{.*\}", text, flags=re.S)
    if not match:
        logger.warning("AI 识别返回内容中没有 JSON：%s", text[:200])
        return None
    try:
        result = json.loads(match.group(0))
    except json.JSONDecodeError:
        logger.warning("AI 识别返回的 JSON 解析失败：%s", text[:200])
        return None
    if not isinstance(result, dict) or not str(result.get("title") or "").strip():
        logger.warning("AI 识别返回的 JSON 缺少片名：%s", text[:200])
        return None
    if result.get("media_type") not in {"movie", "tv"}:
        result["media_type"] = parsed.get("media_type") or "movie"
    return result


def _ai_mode(config: dict) -> str:
    mode = str(config.get("mode") or "").strip().lower()
    if mode in {"off", "assist", "force"}:
        return mode
    return "assist" if config.get("enabled") else "off"


def _merge_ai_metadata(
    metadata: dict, ai_meta: dict, *, fill_only: bool = False
) -> None:
    for key in ("title", "year", "media_type", "season", "episode"):
        value = ai_meta.get(key)
        if value in (None, ""):
            continue
        if fill_only and metadata.get(key) not in (None, ""):
            continue
        metadata[key] = value
    genres = [str(value) for value in ai_meta.get("genres") or [] if value]
    if genres and (not fill_only or not metadata.get("genres")):
        metadata["genres"] = genres
    language = str(ai_meta.get("original_language") or "").lower()
    if language and (not fill_only or not metadata.get("original_language")):
        metadata["original_language"] = language


def _needs_ai(parsed: dict) -> bool:
    return (
        parsed.get("title") == "未识别"
        or not parsed.get("year")
        or (parsed.get("media_type") == "tv" and not parsed.get("episode"))
    )


def _select_category(item: dict, rules: list[dict]) -> str:
    genres = {str(value).lower() for value in item.get("genres") or []}
    language = str(item.get("original_language") or "").lower()
    countries = {str(value).upper() for value in item.get("origin_country") or []}
    media_type = item.get("media_type") or "movie"
    for rule in rules:
        if rule.get("type") and rule["type"] != media_type:
            continue
        if rule.get("genres") and not genres.intersection(rule["genres"]):
            continue
        if rule.get("languages") and language not in rule["languages"]:
            continue
        if rule.get("countries") and not countries.intersection(rule["countries"]):
            continue
        return rule["category"]
    return "电影/未分类" if media_type == "movie" else "电视剧/未分类"


def _quality_score(filename: str, wash: dict) -> tuple[int, bool]:
    info = _quality_info(Path(filename).stem)
    resolution = info["resolution"]
    if wash.get("prefer_resolution") == "1080p":
        res_rank = {"2160": 1, "1080": 5, "720": 4, "480": 2}.get(resolution, 0)
    else:
        res_rank = {"2160": 5, "1080": 4, "720": 3, "480": 2}.get(resolution, 0)
    source_rank = {
        "remux": 5,
        "bluray": 4,
        "web-dl": 3,
        "webrip": 2,
        "hdtv": 1,
        "dvdrip": 1,
        "cam": 0,
    }.get(info["source"], 0)
    dv_bonus = 1 if info["dv"] else 0
    prefer_dv = wash.get("prefer_dv") or "prefer"
    if prefer_dv == "any":
        dv_bonus = 0
    elif prefer_dv == "avoid":
        dv_bonus = -1 if info["dv"] else 0
    return res_rank * 100 + source_rank * 10 + dv_bonus, info["dv"]


def _decide_wash(
    new_score: int,
    old_score: int,
    new_size: int,
    old_size: int,
    wash: dict,
    *,
    new_rank: int | None = None,
    old_rank: int | None = None,
) -> str:
    mode = wash.get("mode") or "better"
    if mode == "always":
        return "replace"
    if mode == "skip":
        return "skip"
    if mode == "coexist":
        return "coexist"
    if wash.get("priority_level") or mode in {"max_size", "min_size"}:
        new_priority = int(new_rank or 0)
        old_priority = int(old_rank or 0)
        if new_priority > old_priority:
            return "replace"
        if new_priority < old_priority:
            return "skip"
        if mode == "max_size":
            return "replace" if new_size > old_size else "skip"
        if mode == "min_size":
            return "replace" if new_size < old_size else "skip"
        if new_score > old_score:
            return "replace"
        if new_score < old_score:
            return "skip"
        preference = wash.get("tie_size") or "any"
        if preference == "small":
            return "replace" if new_size < old_size else "skip"
        if preference == "large":
            return "replace" if new_size > old_size else "skip"
        return "skip"
    if new_score > old_score:
        return "replace"
    if new_score < old_score:
        return "skip"
    preference = wash.get("tie_size") or "any"
    if preference == "small":
        return "replace" if new_size < old_size else "skip"
    if preference == "large":
        return "replace" if new_size > old_size else "skip"
    return "skip"


def _media_identity(item: dict) -> tuple:
    media_type = str(item.get("media_type") or "movie")
    title = re.sub(r"\s+", " ", str(item.get("title") or "").strip().lower())
    if media_type == "adult":
        code = _normalize_adult_code(str(item.get("code") or ""))
        if code:
            return ("adult", code)
        return ("adult", title, str(item.get("year") or ""))
    if media_type == "tv":
        return (
            "tv",
            title,
            int(item.get("season") or 1),
            int(item.get("episode") or 0),
        )
    return ("movie", title, str(item.get("year") or ""))


def _unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    for index in range(2, 10000):
        candidate = path.with_name(f"{path.stem} [{index}]{path.suffix}")
        if not candidate.exists():
            return candidate
    raise OrganizerError("目标名称冲突过多")


def _file_sha1(path: Path) -> str:
    digest = hashlib.sha1()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _relative_target(path: Path, root: Path) -> Path:
    try:
        return path.relative_to(root)
    except ValueError:
        return Path(path.name)


def _is_under(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except (ValueError, OSError):
        return False


def _sidecars_for(video: Path, files: list[Path]) -> list[Path]:
    stem = video.stem.lower()
    result: list[Path] = []
    for candidate in files:
        if candidate == video or candidate.suffix.lower() not in SIDECAR_EXTENSIONS:
            continue
        name = candidate.name.lower()
        if name == stem + candidate.suffix.lower() or name.startswith(stem + "."):
            result.append(candidate)
    return result


def _move_media(source: Path, target: Path, sidecars: list[Path]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    final_target = _unique_path(target) if target.exists() else target
    shutil.move(str(source), str(final_target))
    for sidecar in sidecars:
        suffix = sidecar.name[len(source.stem) :]
        sidecar_target = final_target.with_name(final_target.stem + suffix)
        sidecar_target = _unique_path(sidecar_target)
        sidecar_target.parent.mkdir(parents=True, exist_ok=True)
        if sidecar.exists():
            shutil.move(str(sidecar), str(sidecar_target))


def _move_loser(
    source: Path,
    loser_root: Path,
    target_root: Path,
    intended: Path,
    sidecars: list[Path],
) -> Path:
    relative = _relative_target(intended, target_root)
    destination = _unique_path(loser_root / relative)
    _move_media(source, destination, sidecars)
    return destination


def run_organizer(
    config: dict,
    *,
    settings: dict,
    dry_run: bool = True,
    proxy: str = "",
) -> dict:
    started_at = datetime.now(timezone.utc).isoformat()
    dirs = config.get("directories") or {}
    source_dirs = [Path(str(item)) for item in dirs.get("source_dirs") or [] if str(item).strip()]
    if not source_dirs:
        raise OrganizerError("请先在「整理目录」中填写等待整理目录")
    target_root = Path(str(dirs.get("target_dir") or ""))
    existing_root = Path(str(dirs.get("existing_dir") or ""))
    redundant_root = Path(str(dirs.get("redundant_dir") or ""))
    strm_enabled = bool(dirs.get("strm_enabled", True))
    strm_root = Path(str(dirs.get("strm_output_dir") or ""))
    if not str(dirs.get("target_dir") or "").strip():
        raise OrganizerError("请填写目标媒体目录")
    if not str(dirs.get("existing_dir") or "").strip():
        raise OrganizerError("请填写存在目录")
    if not str(dirs.get("redundant_dir") or "").strip():
        raise OrganizerError("请填写冗余目录")
    if strm_enabled and not str(dirs.get("strm_output_dir") or "").strip():
        raise OrganizerError("请填写 STRM 输出目录")
    resolved_target = target_root.resolve()
    if existing_root.resolve() in {resolved_target, redundant_root.resolve()}:
        raise OrganizerError("存在目录与其他目录需分开")
    extensions = {
        token.strip().lower()
        for token in str(dirs.get("extensions") or "").split(",")
        if token.strip()
    }
    if not extensions:
        raise OrganizerError("请填写视频扩展名")
    try:
        min_video_size_mb = max(
            0.0, float(dirs.get("min_video_size_mb") or 0)
        )
    except (TypeError, ValueError):
        min_video_size_mb = 0.0
    min_video_bytes = int(min_video_size_mb * 1024 * 1024)
    missing = [str(source) for source in source_dirs if not source.is_dir()]
    if missing:
        raise OrganizerError("来源目录不存在：" + "、".join(missing))
    skip_roots = {resolved_target, existing_root.resolve(), redundant_root.resolve()}
    video_files: list[Path] = []
    for source_root in source_dirs:
        if bool(dirs.get("recursive", True)):
            walker = os.walk(source_root, topdown=True, followlinks=False)
        else:
            walker = [(str(source_root), [], [item.name for item in source_root.iterdir() if item.is_file()])]
        for current, dirnames, filenames in walker:
            current_path = Path(current)
            dirnames[:] = [
                name
                for name in dirnames
                if not name.startswith(".")
                and not any(_is_under(current_path / name, root) for root in skip_roots)
            ]
            for name in filenames:
                path = current_path / name
                if (
                    path.suffix.lower() in extensions
                    and not name.startswith(".")
                    and not name.lower().endswith((".part", ".tmp", ".!qb"))
                    and not any(_is_under(path, root) for root in skip_roots)
                ):
                    video_files.append(path)
    video_files.sort(key=lambda item: str(item).lower())
    logger.info(
        "本地整理开始：扫描到 %s 个视频，目标=%s，存在目录=%s，冗余目录=%s",
        len(video_files),
        target_root,
        existing_root,
        redundant_root,
    )
    category_config = config.get("category") or {}
    category_yaml_text = str(category_config.get("yaml") or "").strip()
    category_yaml_rules = (
        parse_category_yaml(category_yaml_text) if category_yaml_text else []
    )
    rules = (
        parse_category_rules(category_config.get("rules") or "")
        if not category_yaml_rules
        else []
    )
    rename = config.get("rename") or {}
    wash_config = config.get("wash") or {}
    wash_yaml_text = str(wash_config.get("yaml") or "").strip()
    wash_strategies = (
        parse_wash_yaml(wash_yaml_text)
        if wash_yaml_text
        else [_legacy_wash_strategy(wash_config)]
    )
    if not any(strategy.get("media_type") == "adult" for strategy in wash_strategies):
        wash_strategies = parse_wash_yaml(DEFAULT_ADULT_WASH_YAML) + wash_strategies
    adult_category_rules = [
        rule for rule in category_yaml_rules if rule.get("media_type") == "adult"
    ] or parse_category_yaml(DEFAULT_ADULT_CATEGORY_YAML)
    ai_config = config.get("ai") or {}
    tmdb_enabled = bool(str(settings.get("tmdb_api_key") or "").strip())
    genre_cache: dict[str, dict[int, str]] = {}
    metatube_enabled = bool(
        settings.get("metatube_enabled")
        and str(settings.get("metatube_server") or "").strip()
    )
    metatube_cache: dict[str, dict] = {}
    planned: dict[str, dict] = {}
    planned_versions: dict[tuple, list[dict]] = {}
    items: list[dict] = []
    counts = {
        "scanned": len(video_files),
        "moved": 0,
        "replaced": 0,
        "kept_existing": 0,
        "coexisting": 0,
        "unrecognized": 0,
        "existing_sha1": 0,
        "failed": 0,
        "strm_created": 0,
        "strm_updated": 0,
        "strm_failed": 0,
    }
    if not dry_run:
        target_root.mkdir(parents=True, exist_ok=True)
        existing_root.mkdir(parents=True, exist_ok=True)
        redundant_root.mkdir(parents=True, exist_ok=True)
        if strm_enabled:
            strm_root.mkdir(parents=True, exist_ok=True)

    def add_item(
        source: Path,
        target: Path | None,
        action: str,
        item: dict,
        message: str = "",
    ) -> None:
        if len(items) >= 200:
            return
        items.append(
            {
                "source": str(source),
                "target": str(target) if target else "",
                "action": action,
                "title": item.get("title") or "",
                "year": item.get("year"),
                "media_type": item.get("media_type") or "",
                "season": item.get("season"),
                "episode": item.get("episode"),
                "category": item.get("category") or "",
                "resolution": item.get("resolution") or "",
                "source_type": item.get("source_type") or "",
                "tmdb_id": item.get("tmdb_id") or "",
                "message": message,
            }
        )

    def write_strm_for_target(target: Path) -> str:
        if dry_run or not strm_enabled:
            return ""
        try:
            relative = _relative_target(target, target_root)
            strm_path = strm_root / relative.with_suffix(".strm")
            content = target.resolve().as_posix() + "\n"
            existed = strm_path.exists()
            if existed:
                try:
                    if strm_path.read_text(encoding="utf-8") == content:
                        return str(strm_path)
                except OSError:
                    pass
            strm_path.parent.mkdir(parents=True, exist_ok=True)
            strm_path.write_text(content, encoding="utf-8")
            if existed:
                counts["strm_updated"] += 1
            else:
                counts["strm_created"] += 1
            return str(strm_path)
        except Exception:  # noqa: BLE001
            counts["strm_failed"] += 1
            return ""

    known_sha1: set[str] = set()
    if target_root.exists():
        for existing_path in target_root.rglob("*"):
            if (
                existing_path.is_file()
                and existing_path.suffix.lower() in extensions
            ):
                try:
                    known_sha1.add(_file_sha1(existing_path))
                except OSError:
                    continue

    for video in video_files:
        try:
            video_sha1 = _file_sha1(video) if known_sha1 else ""
            if video_sha1 and video_sha1 in known_sha1:
                counts["existing_sha1"] += 1
                sidecars = _sidecars_for(
                    video, [p for p in video.parent.iterdir() if p.is_file()]
                )
                destination = _unique_path(existing_root / video.name)
                if not dry_run:
                    _move_media(video, destination, sidecars)
                add_item(
                    video,
                    destination,
                    "existing",
                    {"title": video.stem, "original_name": video.name},
                    "SHA1 已存在于媒体库",
                )
                continue
            parsed = parse_media_filename(video.name)
            metadata = dict(parsed)
            source_type = "filename"
            is_adult = metadata.get("media_type") == "adult"
            if min_video_bytes > 0:
                try:
                    local_size = video.stat().st_size
                except OSError:
                    local_size = 0
                if 0 < local_size < min_video_bytes:
                    counts["unrecognized"] += 1
                    destination = _unique_path(redundant_root / video.name)
                    if not dry_run:
                        _move_media(
                            video,
                            destination,
                            _sidecars_for(
                                video,
                                [p for p in video.parent.iterdir() if p.is_file()],
                            ),
                        )
                    add_item(
                        video,
                        destination,
                        "unrecognized",
                        {},
                        f"视频大小低于最小视频大小限制（{min_video_size_mb:g} MB）",
                    )
                    continue
            ai_mode = _ai_mode(ai_config)
            if not is_adult and ai_mode == "force":
                ai_meta = _ai_identify(parsed, ai_config, proxy)
                if ai_meta:
                    _merge_ai_metadata(metadata, ai_meta)
                    source_type = "ai_force"
            tmdb_meta = None
            if not is_adult and source_type == "filename" and tmdb_enabled:
                tmdb_meta = _tmdb_lookup(parsed, settings, proxy, genre_cache)
                if tmdb_meta:
                    metadata.update(tmdb_meta)
                    source_type = "tmdb"
            if not is_adult and ai_mode == "assist" and (
                not tmdb_meta or _needs_ai(parsed)
            ):
                ai_meta = _ai_identify(parsed, ai_config, proxy)
                if ai_meta:
                    if tmdb_meta:
                        _merge_ai_metadata(metadata, ai_meta, fill_only=True)
                        source_type = "tmdb+ai"
                    else:
                        _merge_ai_metadata(metadata, ai_meta)
                        source_type = "ai"
                        if tmdb_enabled:
                            retry = _tmdb_lookup(metadata, settings, proxy, genre_cache)
                            if retry:
                                metadata.update(retry)
                                tmdb_meta = retry
                                source_type = "tmdb"
            if (
                not is_adult
                and tmdb_enabled
                and not tmdb_meta
                and ai_mode != "force"
            ):
                counts["unrecognized"] += 1
                destination = _unique_path(redundant_root / video.name)
                if not dry_run:
                    _move_media(
                        video,
                        destination,
                        _sidecars_for(video, [p for p in video.parent.iterdir() if p.is_file()]),
                    )
                add_item(video, destination, "unrecognized", metadata, "TMDB 未识别到影片")
                continue
            if is_adult:
                source_type = "filename_code"
            api_meta = {}
            if is_adult and metatube_enabled:
                api_cache_key = _normalize_adult_code(str(metadata.get("code") or ""))
                if api_cache_key not in metatube_cache:
                    metatube_cache[api_cache_key] = _metatube_lookup(
                        metadata, settings, proxy
                    )
                api_meta = metatube_cache.get(api_cache_key) or {}
                if api_meta:
                    metadata.update(api_meta)
                    source_type = "adult_api"
                else:
                    counts["unrecognized"] += 1
                    destination = _unique_path(redundant_root / video.name)
                    if not dry_run:
                        _move_media(
                            video,
                            destination,
                            _sidecars_for(
                                video,
                                [p for p in video.parent.iterdir() if p.is_file()],
                            ),
                        )
                    add_item(
                        video,
                        destination,
                        "unrecognized",
                        metadata,
                        "MetaTube 未匹配到该番号",
                    )
                    continue
            metadata["source_type"] = source_type
            if is_adult:
                category = _select_category_yaml(metadata, adult_category_rules)
            elif category_yaml_rules:
                category = _select_category_yaml(metadata, category_yaml_rules)
            else:
                category = _select_category(metadata, rules)
            metadata["category"] = category
            wash = _select_wash_strategy(wash_strategies, metadata, category)
            title = str(metadata.get("title") or "").strip()
            if not title or title == "未识别" or (
                metadata.get("media_type") == "tv" and not metadata.get("episode")
            ):
                counts["unrecognized"] += 1
                destination = _unique_path(redundant_root / video.name)
                if not dry_run:
                    _move_media(
                        video,
                        destination,
                        _sidecars_for(video, [p for p in video.parent.iterdir() if p.is_file()]),
                    )
                add_item(video, destination, "unrecognized", metadata, "未能识别片名或集号")
                continue
            values = _rename_values(metadata)
            if not values["ext"]:
                values["ext"] = video.suffix
            rename_prefix = (
                "adult"
                if metadata.get("media_type") == "adult"
                else ("tv" if metadata.get("media_type") == "tv" else "movie")
            )
            folder_template = rename.get(f"{rename_prefix}_folder") or ""
            file_template = rename.get(f"{rename_prefix}_file") or ""
            folder = _render_template(folder_template, values)
            filename_stem = _render_template(file_template, values)
            extension = video.suffix
            filename = filename_stem if filename_stem.lower().endswith(extension.lower()) else filename_stem + extension
            target = _safe_target(target_root, category, folder, filename)
            sidecars = _sidecars_for(video, [p for p in video.parent.iterdir() if p.is_file()])
            new_score, _ = _quality_score(video.name, wash)
            new_rank = _wash_priority_rank(wash, metadata)
            new_group = _wash_group_key(metadata)
            new_size = video.stat().st_size
            identity = _media_identity(metadata)
            loser_root = (
                redundant_root if wash.get("loser_dir") == "redundant" else existing_root
            )
            candidates: list[dict] = []
            if target.parent.is_dir():
                for candidate in target.parent.iterdir():
                    if (
                        not candidate.is_file()
                        or candidate.suffix.lower() not in extensions
                        or candidate == video
                    ):
                        continue
                    try:
                        if _media_identity(parse_media_filename(candidate.name)) == identity:
                            candidates.append(
                                {
                                    "path": str(candidate),
                                    "name": candidate.name,
                                    "size": candidate.stat().st_size,
                                }
                            )
                    except OSError:
                        continue
            if dry_run:
                existing_names = {candidate.get("name") for candidate in candidates}
                for planned_info in planned_versions.get(identity, []):
                    if planned_info.get("name") not in existing_names:
                        candidates.append(planned_info)
            if wash.get("scope") == "group":
                candidates = [
                    candidate
                    for candidate in candidates
                    if _wash_group_key(
                        parse_media_filename(str(candidate.get("name") or ""))
                    )
                    == new_group
                ]
            old_info: dict | None = None
            if candidates:
                scored = []
                for candidate in candidates:
                    scored.append(
                        (
                            _wash_candidate_key(
                                str(candidate.get("name") or ""),
                                int(candidate.get("size") or 0),
                                wash,
                            ),
                            candidate,
                        )
                    )
                old_info = max(scored, key=lambda value: value[0])[1]
            elif target.exists() or (dry_run and str(target) in planned):
                target_group = (
                    _wash_group_key(parse_media_filename(target.name))
                    if target.exists()
                    else new_group
                )
                if wash.get("scope") != "group" or target_group == new_group:
                    if target.exists():
                        old_info = {
                            "path": str(target),
                            "name": target.name,
                            "size": target.stat().st_size if target.is_file() else 0,
                        }
                    else:
                        old_info = planned[str(target)]
                else:
                    old_info = None
            if old_info is not None:
                old_name = str(old_info.get("name") or target.name)
                old_size = int(old_info.get("size") or 0)
                old_score, _ = _quality_score(old_name, wash)
                old_rank = _wash_priority_rank(
                    wash, parse_media_filename(old_name)
                )
                old_path = (
                    Path(str(old_info["path"])) if old_info.get("path") else None
                )
                decision = _decide_wash(
                    new_score,
                    old_score,
                    new_size,
                    old_size,
                    wash,
                    new_rank=new_rank,
                    old_rank=old_rank,
                )
                if decision == "skip":
                    counts["kept_existing"] += 1
                    if dry_run:
                        action = "would_skip"
                    else:
                        action = "skip"
                        destination = _move_loser(video, loser_root, target_root, target, sidecars)
                        target = destination
                        if old_path and old_path.exists():
                            write_strm_for_target(old_path)
                    add_item(video, target, action, metadata, "保留画质更合适的现有版本")
                    continue
                if decision == "coexist":
                    counts["coexisting"] += 1
                    if dry_run:
                        candidate = _unique_path(target)
                        while str(candidate) in planned:
                            candidate = candidate.with_name(f"{candidate.stem} [2]{candidate.suffix}")
                        target = candidate
                        action = "would_coexist"
                    else:
                        action = "coexist"
                        target = _unique_path(target)
                    planned[str(target)] = {"name": target.name, "size": new_size}
                    planned_versions.setdefault(identity, []).append(
                        {"name": target.name, "size": new_size}
                    )
                    if not dry_run:
                        _move_media(video, target, sidecars)
                        write_strm_for_target(target)
                    add_item(video, target, action, metadata, "保留两份")
                    continue
                counts["replaced"] += 1
                if dry_run:
                    action = "would_replace"
                    planned[str(target)] = {"name": target.name, "size": new_size}
                    planned_versions.setdefault(identity, []).append(
                        {"name": target.name, "size": new_size}
                    )
                else:
                    action = "replace"
                    old_sidecars = (
                        _sidecars_for(
                            old_path,
                            [p for p in old_path.parent.iterdir() if p.is_file()],
                        )
                        if old_path and old_path.exists()
                        else []
                    )
                    if old_path and old_path.exists():
                        _move_loser(old_path, loser_root, target_root, target, old_sidecars)
                    _move_media(video, target, sidecars)
                    write_strm_for_target(target)
                    planned_versions.setdefault(identity, []).append(
                        {"name": target.name, "size": new_size}
                    )
                add_item(video, target, action, metadata, "用画质更好的新版替换旧版")
                continue
            if target.exists() or str(target) in planned:
                if dry_run:
                    candidate = _unique_path(target)
                    while str(candidate) in planned:
                        candidate = candidate.with_name(
                            f"{candidate.stem} [2]{candidate.suffix}"
                        )
                    target = candidate
                else:
                    target = _unique_path(target)
            counts["moved"] += 1
            action = "would_move" if dry_run else "move"
            planned[str(target)] = {"name": target.name, "size": new_size}
            planned_versions.setdefault(identity, []).append(
                {"name": target.name, "size": new_size}
            )
            if not dry_run:
                _move_media(video, target, sidecars)
                write_strm_for_target(target)
            add_item(video, target, action, metadata, "")
        except Exception as exc:  # noqa: BLE001
            counts["failed"] += 1
            logger_message = str(exc).strip() or exc.__class__.__name__
            add_item(video, None, "error", {}, logger_message)
    finished_at = datetime.now(timezone.utc).isoformat()
    logger.info("本地整理结束：%s", counts)
    return {
        "dry_run": bool(dry_run),
        "started_at": started_at,
        "finished_at": finished_at,
        **counts,
        "items": items,
    }


def _cloud_relative_path(root_path: str, attr_path: object, name: str) -> str:
    raw = str(attr_path or "").strip().replace("\\", "/")
    root = normalize_source_path(root_path)
    if not raw:
        return name
    full = "/" + raw.lstrip("/")
    if root == "/":
        return full.lstrip("/") or name
    if full == root:
        return name
    if full.startswith(root + "/"):
        return full[len(root) + 1 :]
    return raw.lstrip("/") or name


def _cloud_under(path: str, root: str) -> bool:
    normalized_path = normalize_source_path(path)
    normalized_root = normalize_source_path(root)
    if normalized_root == "/":
        return True
    prefix = normalized_root.rstrip("/") + "/"
    return normalized_path == normalized_root or normalized_path.startswith(prefix)


def _cloud_sidecars(
    video: dict, entries: list[dict]
) -> list[dict]:
    directory = posixpath.dirname(video.get("rel_path") or "")
    stem = PurePosixPath(video.get("name") or "").stem.lower()
    result: list[dict] = []
    for candidate in entries:
        if candidate is video or candidate.get("id") == video.get("id"):
            continue
        if posixpath.dirname(candidate.get("rel_path") or "") != directory:
            continue
        suffix = PurePosixPath(candidate.get("name") or "").suffix.lower()
        if suffix not in SIDECAR_EXTENSIONS:
            continue
        name = str(candidate.get("name") or "").lower()
        if name == stem + suffix or name.startswith(stem + "."):
            result.append(candidate)
    return result


def _cloud_junk(entry: dict) -> bool:
    name = str(entry.get("name") or "")
    lowered = name.lower()
    suffix = PurePosixPath(name).suffix.lower()
    if suffix in CLOUD_JUNK_EXTENSIONS:
        return True
    compact = re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", lowered)
    for keyword in CLOUD_JUNK_KEYWORDS:
        normalized_keyword = re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", keyword.lower())
        if keyword in lowered or (normalized_keyword and normalized_keyword in compact):
            return True
    return False


def _cloud_small_video(entry: dict, min_video_bytes: int) -> bool:
    if min_video_bytes <= 0:
        return False
    suffix = PurePosixPath(str(entry.get("name") or "")).suffix.lower()
    if suffix not in CLOUD_VIDEO_EXTENSIONS:
        return False
    try:
        size = int(entry.get("size") or 0)
    except (TypeError, ValueError):
        return False
    return 0 < size < min_video_bytes


class P115OrganizerBackend:
    """Small wrapper around p115client for the organizer's file operations."""

    def __init__(self, client, iter_files, get_id) -> None:
        self.client = client
        self.iter_files = iter_files
        self.get_id = get_id

    def _cid(self, path: str, *, create: bool = False) -> int:
        normalized = normalize_source_path(path)
        if normalized == "/":
            return 0
        try:
            cid = int(
                _p115_get_id(
                    self.get_id, self.client, normalized, ensure_file=False
                )
            )
            if cid > 0:
                return cid
        except Exception:
            cid = 0
        if not create:
            raise OrganizerError(f"115 目录不存在或无权访问：{normalized}")
        current_path = ""
        current_cid = 0
        for part in [item for item in normalized.split("/") if item]:
            current_path += "/" + part
            try:
                cid = int(
                    _p115_get_id(
                        self.get_id,
                        self.client,
                        current_path,
                        ensure_file=False,
                    )
                )
            except Exception:
                cid = 0
            if cid > 0:
                current_cid = cid
                continue
            try:
                self.client.fs_mkdir(part, pid=current_cid)
            except Exception as exc:  # noqa: BLE001
                try:
                    cid = int(
                        _p115_get_id(
                            self.get_id,
                            self.client,
                            current_path,
                            ensure_file=False,
                            refresh=True,
                        )
                    )
                except Exception:
                    cid = 0
                if cid <= 0:
                    raise OrganizerError(
                        f"创建 115 目录失败：{current_path}（{_p115_error(exc)}）"
                    ) from exc
            if cid <= 0:
                try:
                    cid = int(
                        _p115_get_id(
                            self.get_id,
                            self.client,
                            current_path,
                            ensure_file=False,
                            refresh=True,
                        )
                    )
                except Exception as exc:  # noqa: BLE001
                    raise OrganizerError(
                        f"创建 115 目录失败：{current_path}（{_p115_error(exc)}）"
                    ) from exc
            if cid <= 0:
                raise OrganizerError(f"创建 115 目录后未取得目录标识：{current_path}")
            current_cid = cid
        return current_cid

    def list_files(self, root_path: str) -> list[dict]:
        root = normalize_source_path(root_path)
        cid = self._cid(root)
        entries: list[dict] = []
        iterator = None
        try:
            iterator = self.iter_files(
                self.client,
                cid,
                type=99,
                with_path=True,
                max_workers=3,
                cooldown=0.2,
            )
            for attr in iterator:
                if not isinstance(attr, dict) or attr.get("is_dir"):
                    continue
                name = str(attr.get("name") or "").strip()
                raw_id = attr.get("id")
                if raw_id is None:
                    raw_id = attr.get("file_id")
                if not name or raw_id in (None, ""):
                    continue
                try:
                    size = int(attr.get("size") or 0)
                except (TypeError, ValueError):
                    size = 0
                rel_path = _cloud_relative_path(root, attr.get("path"), name)
                entries.append(
                    {
                        "id": str(raw_id),
                        "name": name,
                        "rel_path": rel_path,
                        "path": (
                            "/" + rel_path
                            if root == "/"
                            else root.rstrip("/") + "/" + rel_path
                        ),
                        "size": size,
                        "pickcode": str(
                            attr.get("pickcode") or attr.get("pick_code") or ""
                        ),
                        "sha1": str(attr.get("sha1") or attr.get("sha") or ""),
                    }
                )
        except OrganizerError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise OrganizerError(
                f"115 目录读取失败：{root}（{_p115_error(exc)}）"
            ) from exc
        finally:
            if iterator is not None:
                try:
                    iterator.close()
                except Exception:  # noqa: BLE001
                    pass
        entries.sort(key=lambda item: item["rel_path"].lower())
        return entries

    def move_file(self, entry: dict, target_dir: str, new_name: str | None = None) -> None:
        cid = self._cid(target_dir, create=True)
        try:
            if new_name and new_name != entry.get("name"):
                self.client.fs_rename((entry["id"], new_name))
                entry["name"] = new_name
            self.client.fs_move(entry["id"], pid=cid)
        except Exception as exc:  # noqa: BLE001
            raise OrganizerError(
                f"115 文件移动失败：{entry.get('name') or entry.get('id')}（{_p115_error(exc)}）"
            ) from exc


    def list_tree(self, root_path: str) -> list[dict]:
        from .cloud import list_p115_tree_with_client

        try:
            return list_p115_tree_with_client(self.client, root_path)
        except Exception as exc:  # noqa: BLE001
            raise OrganizerError(
                f"115 残留目录读取失败：{root_path}（{_p115_error(exc)}）"
            ) from exc


def _create_p115_organizer_backend(cookies: str) -> P115OrganizerBackend:
    cookies = str(cookies or "").strip()
    if not cookies:
        raise OrganizerError("请先在左侧「账号登陆」中登录 115 账号")
    try:
        from . import prepare_p115client

        prepare_p115client()
        from p115client import P115Client
        from p115client.tool import get_id, iter_files

        client = P115Client(cookies)
    except Exception as exc:  # noqa: BLE001
        raise OrganizerError(f"115 客户端初始化失败：{_p115_error(exc)}") from exc
    return P115OrganizerBackend(client, iter_files, get_id)


def _cloud_target_relative(category: str, folder: str, filename: str) -> str:
    pieces: list[str] = []
    for raw in (category, folder.replace("\\", "/")):
        for part in str(raw or "").split("/"):
            part = part.strip()
            if not part:
                continue
            if part in {".", ".."}:
                raise OrganizerError("整理后的目录包含非法路径")
            pieces.append(part)
    pieces.append(filename)
    return "/".join(pieces)


ORGANIZER_DIRECTORY_BASE = "/影视整理"
ORGANIZER_DIRECTORY_NAMES = ("等待整理", "存在目录", "冗余目录")


def ensure_p115_organizer_directories(cookies: str) -> dict:
    cookies = str(cookies or "").strip()
    if not cookies:
        raise OrganizerError("请先在左侧「账号登陆」中登录 115 账号")
    try:
        from .cloud import _new_p115_client

        client = _new_p115_client(cookies)
    except Exception as exc:  # noqa: BLE001
        raise OrganizerError(str(exc)) from exc
    base = ORGANIZER_DIRECTORY_BASE
    base_name = base.strip("/")
    logger.info("准备 115 整理目录：%s", base)
    base_created = False
    base_reused = False
    try:
        root_children = _list_p115_child_dirs(client, 0, "/")
    except Exception as exc:  # noqa: BLE001
        raise OrganizerError(f"读取 115 根目录失败：{_p115_error(exc)}") from exc
    base_entry = next((item for item in root_children if item.get("name") == base_name), None)
    if not base_entry or not base_entry.get("cid"):
        mkdir_ok = False
        mkdir_error: Exception | None = None
        try:
            client.fs_mkdir(base_name, pid=0)
            mkdir_ok = True
        except Exception as exc:  # noqa: BLE001
            mkdir_error = exc
        for attempt in range(3):
            try:
                root_children = _list_p115_child_dirs(client, 0, "/")
                base_entry = next((item for item in root_children if item.get("name") == base_name), None)
            except Exception as exc:  # noqa: BLE001
                if attempt == 2:
                    raise OrganizerError(f"创建后读取 115 根目录失败：{_p115_error(exc)}") from exc
                base_entry = None
            if base_entry and base_entry.get("cid"):
                break
            if attempt < 2:
                time.sleep(0.15)
        if not base_entry or not base_entry.get("cid"):
            detail = _p115_error(mkdir_error) if mkdir_error else "目录未出现在目录列表中"
            raise OrganizerError(f"创建 115 目录失败：{base}（{detail}）")
        base_created = mkdir_ok
        base_reused = not mkdir_ok
    else:
        base_reused = True
    logger.info(
        "115 整理根目录%s：%s（cid=%s）",
        "新建" if base_created else "复用",
        base,
        base_entry.get("cid"),
    )
    try:
        base_cid = int(base_entry["cid"])
        base_children = _list_p115_child_dirs(client, base_cid, base)
    except Exception as exc:  # noqa: BLE001
        raise OrganizerError(f"读取 115 目录失败：{base}（{_p115_error(exc)}）") from exc
    existing_names = {str(item.get("name") or "") for item in base_children}
    pending = [name for name in ORGANIZER_DIRECTORY_NAMES if name not in existing_names]
    logger.info(
        "115 整理子目录检查：已存在=%s，待创建=%s",
        [name for name in ORGANIZER_DIRECTORY_NAMES if name in existing_names],
        pending,
    )
    mkdir_ok_names: set[str] = set()
    mkdir_errors: dict[str, str] = {}
    for name in pending:
        try:
            client.fs_mkdir(name, pid=base_cid)
            mkdir_ok_names.add(name)
            logger.info("已创建 115 目录：%s/%s", base, name)
        except Exception as exc:  # noqa: BLE001
            mkdir_errors[name] = _p115_error(exc)
            logger.warning("创建 115 目录返回异常：%s/%s（%s）", base, name, mkdir_errors[name])
    if pending:
        after_children = None
        for attempt in range(3):
            try:
                after_children = _list_p115_child_dirs(client, base_cid, base)
                names_after = {str(item.get("name") or "") for item in after_children}
                if all(name in names_after for name in pending):
                    break
            except Exception as exc:  # noqa: BLE001
                if attempt == 2:
                    raise OrganizerError(f"创建后核对 115 目录失败：{base}（{_p115_error(exc)}）") from exc
                after_children = None
            if attempt < 2:
                time.sleep(0.15)
        names_after = {
            str(item.get("name") or "") for item in (after_children or [])
        }
        missing = [name for name in pending if name not in names_after]
        if missing:
            name = missing[0]
            detail = mkdir_errors.get(name) or "目录未出现在目录列表中"
            raise OrganizerError(f"创建 115 目录失败：{base}/{name}（{detail}）")
    created: list[str] = [base] if base_created else []
    reused: list[str] = [base] if base_reused else []
    for name in ORGANIZER_DIRECTORY_NAMES:
        path = f"{base}/{name}"
        if name in mkdir_ok_names:
            created.append(path)
        else:
            reused.append(path)
    paths = [f"{base}/{name}" for name in ORGANIZER_DIRECTORY_NAMES]
    logger.info("115 整理目录准备完成：新建=%s，复用=%s", created, reused)
    return {
        "base": base,
        "source_dirs": [paths[0]],
        "existing_dir": paths[1],
        "redundant_dir": paths[2],
        "directories": paths,
        "created": created,
        "reused": reused,
    }


def run_p115_organizer(
    config: dict,
    *,
    settings: dict,
    cookies: str,
    library_root: str,
    dry_run: bool = True,
    proxy: str = "",
    backend: P115OrganizerBackend | None = None,
    synced_output_rels: set[str] | None = None,
) -> dict:
    """Organize files in 115 cloud directories and place duplicates into existing_dir."""
    started_at = datetime.now(timezone.utc).isoformat()
    dirs = config.get("directories") or {}
    source_dirs = [
        normalize_source_path(str(item))
        for item in dirs.get("source_dirs") or []
        if str(item).strip()
    ]
    if not source_dirs:
        raise OrganizerError("请先在「整理目录」中填写等待整理目录")
    library = normalize_source_path(str(library_root or ""))
    if not str(library_root or "").strip():
        raise OrganizerError("请先在「媒体同步」中配置全量同步的媒体库来源目录")
    existing_raw = str(dirs.get("existing_dir") or "").strip()
    redundant_raw = str(dirs.get("redundant_dir") or "").strip()
    if not existing_raw or not redundant_raw:
        raise OrganizerError("请填写存在目录和冗余目录")
    existing_root = normalize_source_path(existing_raw)
    redundant_root = normalize_source_path(redundant_raw)
    if existing_root in {library, redundant_root} or redundant_root == library:
        raise OrganizerError("存在目录、冗余目录与全量同步媒体库需分开")
    extensions = {
        token.strip().lower()
        for token in str(dirs.get("extensions") or "").split(",")
        if token.strip()
    }
    if not extensions:
        raise OrganizerError("请填写视频扩展名")
    try:
        min_video_size_mb = max(
            0.0, float(dirs.get("min_video_size_mb") or 0)
        )
    except (TypeError, ValueError):
        min_video_size_mb = 0.0
    min_video_bytes = int(min_video_size_mb * 1024 * 1024)
    backend = backend or _create_p115_organizer_backend(cookies)
    logger.info(
        "115 整理开始：来源=%s，媒体库=%s，存在目录=%s，冗余目录=%s",
        source_dirs,
        library,
        existing_root,
        redundant_root,
    )

    try:
        library_entries = [
            entry
            for entry in backend.list_files(library)
            if not _cloud_under(entry.get("path") or "", existing_root)
            and not _cloud_under(entry.get("path") or "", redundant_root)
        ]
    except OrganizerError:
        raise
    try:
        existing_entries = backend.list_files(existing_root)
    except OrganizerError:
        existing_entries = []
    try:
        redundant_entries = backend.list_files(redundant_root)
    except OrganizerError:
        redundant_entries = []

    library_by_rel = {entry["rel_path"]: entry for entry in library_entries}
    library_by_identity: dict[tuple, list[dict]] = {}
    for entry in library_entries:
        if PurePosixPath(entry["name"]).suffix.lower() not in extensions:
            continue
        identity = _media_identity(parse_media_filename(entry["name"]))
        library_by_identity.setdefault(identity, []).append(entry)
    existing_used = {entry["rel_path"] for entry in existing_entries}
    redundant_used = {entry["rel_path"] for entry in redundant_entries}
    # 只信任当前媒体库里真实存在的文件：同步记录可能是历史遗留
    # （文件已被移走/删除），不能作为“已存在”的依据，否则会把等待整理的文件
    # 误判为 SHA1 重复而移入存在目录，媒体库里反而一直是空的。
    known_sha1: set[str] = set()
    for entry in library_entries:
        value = str(entry.get("sha1") or entry.get("sha") or "").strip().lower()
        if value:
            known_sha1.add(value)
    synced_tv_identities: set[tuple] = set()
    actual_tv_identities = {
        identity
        for identity in library_by_identity
        if identity and identity[0] == "tv"
    }
    for rel in synced_output_rels or set():
        name = PurePosixPath(str(rel)).name
        if PurePosixPath(name).suffix.lower() not in extensions:
            continue
        synced_parsed = parse_media_filename(name)
        if synced_parsed.get("media_type") == "tv":
            identity = _media_identity(synced_parsed)
            if identity in actual_tv_identities:
                synced_tv_identities.add(identity)
    category_config = config.get("category") or {}
    category_yaml_text = str(category_config.get("yaml") or "").strip()
    category_yaml_rules = (
        parse_category_yaml(category_yaml_text) if category_yaml_text else []
    )
    rules = (
        parse_category_rules(category_config.get("rules") or "")
        if not category_yaml_rules
        else []
    )
    rename = config.get("rename") or {}
    wash_config = config.get("wash") or {}
    wash_yaml_text = str(wash_config.get("yaml") or "").strip()
    wash_strategies = (
        parse_wash_yaml(wash_yaml_text)
        if wash_yaml_text
        else [_legacy_wash_strategy(wash_config)]
    )
    if not any(strategy.get("media_type") == "adult" for strategy in wash_strategies):
        wash_strategies = parse_wash_yaml(DEFAULT_ADULT_WASH_YAML) + wash_strategies
    adult_category_rules = [
        rule for rule in category_yaml_rules if rule.get("media_type") == "adult"
    ] or parse_category_yaml(DEFAULT_ADULT_CATEGORY_YAML)
    ai_config = config.get("ai") or {}
    tmdb_enabled = bool(str(settings.get("tmdb_api_key") or "").strip())
    genre_cache: dict[str, dict[int, str]] = {}
    metatube_enabled = bool(
        settings.get("metatube_enabled")
        and str(settings.get("metatube_server") or "").strip()
    )
    metatube_cache: dict[str, dict] = {}
    counts = {
        "scanned": 0,
        "moved": 0,
        "replaced": 0,
        "kept_existing": 0,
        "coexisting": 0,
        "unrecognized": 0,
        "existing_sha1": 0,
        "existing_synced": 0,
        "redundant_leftovers": 0,
        "failed": 0,
    }
    items: list[dict] = []

    def add_item(
        entry: dict,
        target_path: str,
        action: str,
        metadata: dict,
        message: str = "",
    ) -> None:
        if len(items) >= 200:
            return
        items.append(
            {
                "source": entry.get("path") or entry.get("rel_path") or entry.get("name") or "",
                "target": target_path,
                "action": action,
                "title": metadata.get("title") or entry.get("name") or "",
                "year": metadata.get("year"),
                "media_type": metadata.get("media_type") or "",
                "season": metadata.get("season"),
                "episode": metadata.get("episode"),
                "category": metadata.get("category") or "",
                "resolution": metadata.get("resolution") or "",
                "source_type": metadata.get("source_type") or "",
                "tmdb_id": metadata.get("tmdb_id") or "",
                "message": message,
            }
        )

    def unique_rel(rel_path: str, used: set[str]) -> str:
        if rel_path not in used:
            return rel_path
        directory = posixpath.dirname(rel_path)
        filename = posixpath.basename(rel_path)
        stem, suffix = posixpath.splitext(filename)
        for index in range(2, 10000):
            candidate_name = f"{stem} [{index}]{suffix}"
            candidate = posixpath.join(directory, candidate_name) if directory else candidate_name
            if candidate not in used:
                return candidate
        raise OrganizerError("目标名称冲突过多")

    def move_group(
        entry: dict,
        sidecars: list[dict],
        destination_root: str,
        relative: str,
    ) -> str:
        destination_path = (
            relative if destination_root == "/" else destination_root.rstrip("/") + "/" + relative
        )
        directory = normalize_source_path(posixpath.dirname(destination_path) or "/")
        name = posixpath.basename(destination_path)
        if not dry_run:
            old_name = str(entry.get("name") or name)
            old_stem = PurePosixPath(old_name).stem
            backend.move_file(entry, directory, name)
            new_stem = PurePosixPath(name).stem
            for sidecar in sidecars:
                sc_name = str(sidecar.get("name") or "")
                suffix_part = sc_name[len(old_stem) :] if sc_name.lower().startswith(old_stem.lower()) else PurePosixPath(sc_name).suffix
                backend.move_file(sidecar, directory, new_stem + suffix_part)
        entry["name"] = name
        entry["rel_path"] = relative
        entry["path"] = destination_path
        return destination_path

    def remove_library_entry(
        entry: dict, rel_path: str | None = None, name: str | None = None
    ) -> None:
        library_by_rel.pop(
            rel_path if rel_path is not None else (entry.get("rel_path") or ""), None
        )
        identity = _media_identity(
            parse_media_filename(str(name if name is not None else entry.get("name") or ""))
        )
        group = library_by_identity.get(identity)
        if group:
            group[:] = [item for item in group if item is not entry]

    def move_to_loser(
        entry: dict,
        sidecars: list[dict],
        relative: str,
        *,
        old: bool,
        loser_root: str,
    ) -> str:
        used = redundant_used if loser_root == redundant_root else existing_used
        if old:
            old_rel = entry.get("rel_path") or relative
            old_name = entry.get("name") or ""
            loser_rel = unique_rel(old_rel, used)
            dest = move_group(entry, sidecars, loser_root, loser_rel)
            used.add(loser_rel)
            remove_library_entry(entry, old_rel, old_name)
            return dest
        loser_rel = unique_rel(relative, used)
        dest = move_group(entry, sidecars, loser_root, loser_rel)
        used.add(loser_rel)
        return dest

    for root in source_dirs:
        try:
            waiting_entries = backend.list_files(root)
        except OrganizerError as exc:
            raise OrganizerError(f"等待整理目录读取失败：{root}（{exc}）") from exc
        video_entries = [
            entry
            for entry in waiting_entries
            if PurePosixPath(entry["name"]).suffix.lower() in extensions
        ]
        sidecar_ids: set[str] = set()
        for entry in video_entries:
            sidecars = _cloud_sidecars(entry, waiting_entries)
            sidecar_ids.update(str(item["id"]) for item in sidecars)
        for entry in waiting_entries:
            if str(entry["id"]) in sidecar_ids:
                continue
            suffix = PurePosixPath(entry["name"]).suffix.lower()
            if suffix not in extensions:
                if _cloud_junk(entry):
                    counts["unrecognized"] += 1
                    rel = unique_rel(entry["rel_path"], redundant_used)
                    dest = move_group(entry, [], redundant_root, rel)
                    redundant_used.add(rel)
                    add_item(entry, dest, "unrecognized", {}, "广告或垃圾文件")
                continue
            counts["scanned"] += 1
            sidecars = _cloud_sidecars(entry, waiting_entries)
            parsed = parse_media_filename(entry["name"])
            metadata = dict(parsed)
            is_adult = metadata.get("media_type") == "adult"
            if _cloud_small_video(entry, min_video_bytes):
                counts["unrecognized"] += 1
                rel = unique_rel(entry["rel_path"], redundant_used)
                dest = move_group(entry, sidecars, redundant_root, rel)
                redundant_used.add(rel)
                add_item(
                    entry,
                    dest,
                    "unrecognized",
                    {},
                    f"视频大小低于最小视频大小限制（{min_video_size_mb:g} MB）",
                )
                continue
            try:
                entry_sha1 = str(entry.get("sha1") or "").strip().lower()
                if entry_sha1 and entry_sha1 in known_sha1:
                    counts["existing_sha1"] += 1
                    rel = unique_rel(entry["rel_path"], existing_used)
                    dest = move_group(entry, sidecars, existing_root, rel)
                    existing_used.add(rel)
                    add_item(
                        entry,
                        dest,
                        "existing",
                        {"title": entry.get("name") or "", "original_name": entry.get("name") or ""},
                        "SHA1 已存在于媒体库现有文件",
                    )
                    continue
                source_type = "filename"
                ai_mode = _ai_mode(ai_config)
                if not is_adult and ai_mode == "force":
                    ai_meta = _ai_identify(parsed, ai_config, proxy)
                    if ai_meta:
                        _merge_ai_metadata(metadata, ai_meta)
                        source_type = "ai_force"
                tmdb_meta = None
                if not is_adult and source_type == "filename" and tmdb_enabled:
                    tmdb_meta = _tmdb_lookup(parsed, settings, proxy, genre_cache)
                    if tmdb_meta:
                        metadata.update(tmdb_meta)
                        source_type = "tmdb"
                if not is_adult and ai_mode == "assist" and (
                    not tmdb_meta or _needs_ai(parsed)
                ):
                    ai_meta = _ai_identify(parsed, ai_config, proxy)
                    if ai_meta:
                        if tmdb_meta:
                            _merge_ai_metadata(metadata, ai_meta, fill_only=True)
                            source_type = "tmdb+ai"
                        else:
                            _merge_ai_metadata(metadata, ai_meta)
                            source_type = "ai"
                            if tmdb_enabled:
                                retry = _tmdb_lookup(
                                    metadata, settings, proxy, genre_cache
                                )
                                if retry:
                                    metadata.update(retry)
                                    tmdb_meta = retry
                                    source_type = "tmdb"
                if (
                    not is_adult
                    and tmdb_enabled
                    and not tmdb_meta
                    and ai_mode != "force"
                ):
                    counts["unrecognized"] += 1
                    rel = unique_rel(entry["rel_path"], redundant_used)
                    dest = move_group(entry, sidecars, redundant_root, rel)
                    redundant_used.add(rel)
                    add_item(entry, dest, "unrecognized", metadata, "TMDB 未识别到影片")
                    continue
                if is_adult:
                    source_type = "filename_code"
                api_meta = {}
                if is_adult and metatube_enabled:
                    api_cache_key = _normalize_adult_code(str(metadata.get("code") or ""))
                    if api_cache_key not in metatube_cache:
                        metatube_cache[api_cache_key] = _metatube_lookup(
                            metadata, settings, proxy
                        )
                    api_meta = metatube_cache.get(api_cache_key) or {}
                    if api_meta:
                        metadata.update(api_meta)
                        source_type = "adult_api"
                    else:
                        counts["unrecognized"] += 1
                        rel = unique_rel(entry["rel_path"], redundant_used)
                        dest = move_group(entry, sidecars, redundant_root, rel)
                        redundant_used.add(rel)
                        add_item(
                            entry,
                            dest,
                            "unrecognized",
                            metadata,
                            "MetaTube 未匹配到该番号",
                        )
                        continue
                metadata["source_type"] = source_type
                if (
                    not is_adult
                    and metadata.get("media_type") == "tv"
                    and _media_identity(metadata) in synced_tv_identities
                ):
                    counts["existing_synced"] += 1
                    rel = unique_rel(entry["rel_path"], existing_used)
                    dest = move_group(entry, sidecars, existing_root, rel)
                    existing_used.add(rel)
                    add_item(
                        entry,
                        dest,
                        "existing",
                        metadata,
                        "同步记录中已存在当前剧集",
                    )
                    continue
                if is_adult:
                    category = _select_category_yaml(metadata, adult_category_rules)
                elif category_yaml_rules:
                    category = _select_category_yaml(metadata, category_yaml_rules)
                else:
                    category = _select_category(metadata, rules)
                metadata["category"] = category
                wash = _select_wash_strategy(wash_strategies, metadata, category)
                loser_root = (
                    redundant_root
                    if wash.get("loser_dir") == "redundant"
                    else existing_root
                )
                title = str(metadata.get("title") or "").strip()
                if not title or title == "未识别" or (
                    metadata.get("media_type") == "tv" and not metadata.get("episode")
                ):
                    counts["unrecognized"] += 1
                    rel = unique_rel(entry["rel_path"], redundant_used)
                    dest = move_group(entry, sidecars, redundant_root, rel)
                    redundant_used.add(rel)
                    add_item(entry, dest, "unrecognized", metadata, "未能识别片名或集号")
                    continue
                values = _rename_values(metadata)
                if not values["ext"]:
                    values["ext"] = PurePosixPath(entry["name"]).suffix
                rename_prefix = (
                    "adult"
                    if metadata.get("media_type") == "adult"
                    else ("tv" if metadata.get("media_type") == "tv" else "movie")
                )
                folder_template = rename.get(f"{rename_prefix}_folder") or ""
                file_template = rename.get(f"{rename_prefix}_file") or ""
                folder = _render_template(folder_template, values)
                filename_stem = _render_template(file_template, values)
                extension = PurePosixPath(entry["name"]).suffix
                filename = (
                    filename_stem
                    if filename_stem.lower().endswith(extension.lower())
                    else filename_stem + extension
                )
                target_rel = _cloud_target_relative(category, folder, filename)
                identity = _media_identity(metadata)
                old_candidates = list(library_by_identity.get(identity, []))
                if not old_candidates and target_rel in library_by_rel:
                    old_candidates = [library_by_rel[target_rel]]
                new_rank = _wash_priority_rank(wash, metadata)
                new_group = _wash_group_key(metadata)
                if wash.get("scope") == "group":
                    old_candidates = [
                        candidate
                        for candidate in old_candidates
                        if _wash_group_key(
                            parse_media_filename(str(candidate.get("name") or ""))
                        )
                        == new_group
                    ]
                new_score, _ = _quality_score(entry["name"], wash)
                new_size = int(entry.get("size") or 0)
                old_entry: dict | None = None
                if old_candidates:
                    scored = []
                    for candidate in old_candidates:
                        scored.append(
                            (
                                _wash_candidate_key(
                                    str(candidate.get("name") or ""),
                                    int(candidate.get("size") or 0),
                                    wash,
                                ),
                                candidate,
                            )
                        )
                    old_entry = max(scored, key=lambda value: value[0])[1]
                if old_entry is not None:
                    old_name = str(old_entry.get("name") or "")
                    old_score, _ = _quality_score(old_name, wash)
                    old_size = int(old_entry.get("size") or 0)
                    old_rank = _wash_priority_rank(
                        wash, parse_media_filename(old_name)
                    )
                    decision = _decide_wash(
                        new_score,
                        old_score,
                        new_size,
                        old_size,
                        wash,
                        new_rank=new_rank,
                        old_rank=old_rank,
                    )
                    old_sidecars = _cloud_sidecars(old_entry, library_entries)
                    if decision == "replace":
                        counts["replaced"] += 1
                        # The old version moves to the selected loser dir, the new one enters the library.
                        move_to_loser(
                            old_entry,
                            old_sidecars,
                            old_entry.get("rel_path") or "",
                            old=True,
                            loser_root=loser_root,
                        )
                        library_entries = [item for item in library_entries if item is not old_entry]
                        library_rel = unique_rel(target_rel, set(library_by_rel))
                        dest = move_group(entry, sidecars, library, library_rel)
                        library_by_rel[library_rel] = entry
                        library_by_identity.setdefault(identity, []).append(entry)
                        add_item(entry, dest, "replace", metadata, "新版替换旧版，旧版已移入落选目录")
                    elif decision == "coexist":
                        counts["coexisting"] += 1
                        library_rel = unique_rel(target_rel, set(library_by_rel))
                        dest = move_group(entry, sidecars, library, library_rel)
                        library_by_rel[library_rel] = entry
                        library_by_identity.setdefault(identity, []).append(entry)
                        add_item(entry, dest, "coexist", metadata, "保留多版本共存")
                    else:
                        counts["kept_existing"] += 1
                        dest = move_to_loser(
                            entry,
                            sidecars,
                            target_rel,
                            old=False,
                            loser_root=loser_root,
                        )
                        add_item(entry, dest, "skip", metadata, "媒体库已有更合适的版本，本次版本移入落选目录")
                    continue
                counts["moved"] += 1
                library_rel = unique_rel(target_rel, set(library_by_rel))
                dest = move_group(entry, sidecars, library, library_rel)
                library_by_rel[library_rel] = entry
                library_by_identity.setdefault(identity, []).append(entry)
                add_item(entry, dest, "move", metadata, "")
            except Exception as exc:  # noqa: BLE001
                counts["failed"] += 1
                add_item(
                    entry,
                    "",
                    "error",
                    {},
                    str(exc).strip() or exc.__class__.__name__,
                )
    if not dry_run:
        list_tree = getattr(backend, "list_tree", None) or backend.list_files
        for root in source_dirs:
            try:
                leftovers = list_tree(root)
            except Exception as exc:  # noqa: BLE001
                logger.warning("读取整理后残留目录失败：%s（%s）", root, exc)
                continue
            top_level = [
                entry
                for entry in leftovers
                if str(entry.get("rel_path") or "").strip().strip("/")
                and "/" not in str(entry.get("rel_path") or "").strip().strip("/")
            ]
            for entry in sorted(top_level, key=lambda item: str(item.get("rel_path") or "").lower()):
                try:
                    rel = unique_rel(str(entry.get("rel_path") or ""), redundant_used)
                    dest = move_group(entry, [], redundant_root, rel)
                    redundant_used.add(rel)
                    counts["redundant_leftovers"] += 1
                    add_item(
                        entry,
                        dest,
                        "unrecognized",
                        {},
                        "整理后残留文件夹或文件移入冗余目录",
                    )
                except Exception as exc:  # noqa: BLE001
                    counts["failed"] += 1
                    add_item(
                        entry,
                        "",
                        "error",
                        {},
                        str(exc).strip() or exc.__class__.__name__,
                    )
    finished_at = datetime.now(timezone.utc).isoformat()
    logger.info("115 整理结束：%s", counts)
    return {
        "storage": "p115",
        "dry_run": bool(dry_run),
        "started_at": started_at,
        "finished_at": finished_at,
        **counts,
        "items": items,
    }
